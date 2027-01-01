package org.openkitty.custody.adapter.out.git;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;
import org.eclipse.jgit.dircache.DirCache;
import org.eclipse.jgit.dircache.DirCacheEditor;
import org.eclipse.jgit.dircache.DirCacheEntry;
import org.eclipse.jgit.errors.CorruptObjectException;
import org.eclipse.jgit.errors.LockFailedException;
import org.eclipse.jgit.lib.CommitBuilder;
import org.eclipse.jgit.lib.Constants;
import org.eclipse.jgit.lib.FileMode;
import org.eclipse.jgit.lib.ObjectChecker;
import org.eclipse.jgit.lib.ObjectId;
import org.eclipse.jgit.lib.ObjectInserter;
import org.eclipse.jgit.lib.ObjectReader;
import org.eclipse.jgit.lib.PersonIdent;
import org.eclipse.jgit.lib.Ref;
import org.eclipse.jgit.lib.RefUpdate;
import org.eclipse.jgit.lib.Repository;
import org.eclipse.jgit.revwalk.RevCommit;
import org.eclipse.jgit.revwalk.RevWalk;
import org.eclipse.jgit.util.FS;
import org.eclipse.jgit.util.Paths;
import org.openkitty.custody.adapter.out.git.JGitMaterialStore.Checkout;
import org.openkitty.custody.application.port.out.MaterialStore.MaterialMissing;
import org.openkitty.custody.application.port.out.MaterialWriter;
import org.openkitty.custody.domain.Eligibility;

/**
 * Writes one commit to a local branch of the repository, with JGit: objects, the index lock of every working place that
 * has the branch checked out, the new index into that lock file, the branch by compare-and-swap, the working files (the
 * gate's part), and last the lock file over the index. It runs no {@code git} program and no hook, signs nothing, and
 * pushes nothing. It is constructed only for a service started with writes.
 *
 * <p>The moved branch is the one point of truth. Before it nothing a reader can see has changed: objects no ref reaches
 * are not material. After it the revision exists, whatever becomes of an index. The index lock is held until the working
 * files are written, so that no {@code git commit -a} there finds the new index beside an old file, which it would record as
 * a change. A process that dies after the move leaves the branch at the new commit, working files that were or were not
 * written, an index that still holds the old content, and an {@code index.lock} that has to be removed by hand (LAUNCH.md,
 * "After a crash").
 *
 * <p>The tree is rewritten entry by entry along the written paths only. Every other entry of every tree on the way is
 * copied as the bytes it was, so a mode or a name this class would not write itself survives unchanged.
 */
public final class JGitMaterialWriter implements MaterialWriter {

  /** The most bytes of one tree object that are read to rewrite it. */
  private static final int MAX_TREE_BYTES = 16 * 1024 * 1024;

  private static final String INDEX = "index";

  private final JGitMaterialStore store;
  private final Repository repository;
  /** What Git itself refuses as a name on some platform ({@code .git} and its other spellings, device names, a trailing dot). */
  private final ObjectChecker names = new ObjectChecker().setSafeForWindows(true).setSafeForMacOS(true);

  public JGitMaterialWriter(JGitMaterialStore store) {
    this.store = Objects.requireNonNull(store, "store");
    this.repository = store.repository();
  }

  @Override
  public Written record(Write write, Gate gate) {
    if (write.paths().isEmpty()) {
      throw new IllegalArgumentException("a write names at least one path");
    }
    ObjectId expected = ObjectId.fromString(write.expectedTip());
    try {
      // (1) The branch, read now. A name that stands for another branch is refused: what protects a branch is its name.
      Ref ref = repository.getRefDatabase().exactRef(write.ref());
      if (ref == null || ref.isSymbolic() || ref.getObjectId() == null || !write.ref().startsWith(Constants.R_HEADS)) {
        throw new Refused(Why.NOT_A_BRANCH, null);
      }
      if (!ref.getObjectId().equals(expected)) {
        throw new Refused(Why.TIP_MOVED, ref.getObjectId().name());
      }

      // (2) The objects. Until a ref reaches them they are not material, so a refusal below leaves nothing to undo.
      Map<String, ObjectId> blobs = new LinkedHashMap<>();
      Map<String, Path> publishedFrom = new HashMap<>();
      Map<String, Optional<RawEntry>> previous = new HashMap<>();
      PersonIdent who = new PersonIdent(write.authorName(), write.authorEmail(), Instant.now(), ZoneOffset.UTC);
      ObjectId commitId;
      try (ObjectInserter inserter = repository.newObjectInserter();
          ObjectReader reader = inserter.newReader();
          RevWalk walk = new RevWalk(reader)) {
        RevCommit tip = walk.parseCommit(expected);
        try {
          Node root = new Node();
          for (PathWrite path : write.paths()) {
            ObjectId blob = inserter.insert(Constants.OBJ_BLOB, path.bytes());
            if (blobs.put(path.path(), blob) != null) {
              throw new IllegalArgumentException("a path is written once");
            }
            path.publishedFrom().ifPresent(place -> publishedFrom.put(path.path(), place));
            root.put(path.path().split("/", -1), blob);
          }
          ObjectId tree = rewrite(reader, inserter, tip.getTree(), root, "", previous);
          if (tree.equals(tip.getTree())) {
            throw new IllegalArgumentException("the write changes nothing");
          }
          CommitBuilder commit = new CommitBuilder();
          commit.setTreeId(tree);
          commit.setParentId(expected);
          commit.setAuthor(who);
          commit.setCommitter(who);
          commit.setEncoding(StandardCharsets.UTF_8);
          commit.setMessage(write.message());
          commitId = inserter.insert(commit);
          inserter.flush();
        } catch (IOException notTaken) {
          // What is read on the way is told as missing material by the reading itself; this is the store taking no object.
          throw new Refused(Why.STORE_BUSY, null);
        }
      }

      // (3) The index of every working place that has this branch checked out, locked before the branch moves.
      List<Held> held = new ArrayList<>();
      try {
        for (Checkout checkout : quiet(write.ref(), List.of())) {
          if (onTheBranch(checkout, write.ref())) {
            held.add(hold(checkout, blobs, previous, publishedFrom));
          }
        }
        // The last say of the custody rules, with what each index would hold: a refusal here leaves everything as it was.
        List<Place> planned = new ArrayList<>();
        for (Held place : held) {
          planned.add(new Place(place.checkout.place().root(), place.planned()));
        }
        gate.beforeMove(planned);
        for (Held place : held) {
          place.stage();
        }
        // Once more, now that all of that took its time: a working place that came to the branch meanwhile is not held.
        List<Path> onIt = quiet(write.ref(), held).stream().filter(checkout -> onTheBranch(checkout, write.ref())).map(Checkout::adminDirectory).toList();
        if (!onIt.equals(held.stream().map(place -> place.checkout.adminDirectory()).toList())) {
          throw new Refused(Why.PLACE_BUSY, null);
        }

        // (4) The branch, by compare-and-swap. The name itself is written, never a branch it might have come to stand for.
        RefUpdate update = repository.getRefDatabase().newUpdate(write.ref(), true);
        update.setExpectedOldObjectId(expected);
        update.setNewObjectId(commitId);
        update.setRefLogIdent(who);
        update.setRefLogMessage("commit: " + firstLine(write.message()), false);
        RefUpdate.Result moved;
        try {
          moved = update.update();
        } catch (IOException notLocked) {
          moved = RefUpdate.Result.IO_FAILURE; // a ref directory that cannot be written, for one
        }
        if (moved != RefUpdate.Result.FAST_FORWARD) {
          Ref now = repository.getRefDatabase().exactRef(write.ref());
          if (now != null && commitId.equals(now.getObjectId())) {
            // Told as a failure and done all the same (the reflog, say): the branch is at the new commit, so the revision exists.
            return written(commitId, who, held, planned, gate);
          }
          if (now != null && expected.equals(now.getObjectId())) {
            // Nobody moved it: it could not be locked or written. That is no conflict, and reading again would show nothing new.
            throw new Refused(Why.STORE_BUSY, null);
          }
          throw new Refused(Why.TIP_MOVED, now == null || now.getObjectId() == null ? null : now.getObjectId().name());
        }

        // (5) The revision exists. From here nothing is thrown: what cannot be brought along is told.
        return written(commitId, who, held, planned, gate);
      } finally {
        held.forEach(Held::release);
      }
    } catch (IOException e) {
      throw new MaterialMissing("the repository cannot be written", e);
    }
  }

  private static Written written(ObjectId commitId, PersonIdent who, List<Held> held, List<Place> planned, Gate gate) {
    try {
      gate.moved(planned);
    } catch (Throwable broken) {
      // the revision exists; the gate answers for its own part
    }
    List<Place> places = new ArrayList<>();
    for (Held place : held) {
      places.add(new Place(place.checkout.place().root(), place.bring()));
    }
    return new Written(commitId.name(), who.getWhenAsInstant().getEpochSecond(), places);
  }

  private static boolean onTheBranch(Checkout checkout, String ref) {
    return checkout.place().branch().filter(ref::equals).isPresent();
  }

  /**
   * The working places of the repository, or the refusal when one of them is being changed in a way that moving the branch
   * would cut across. Whoever switches a working place to the branch reads the branch first, holds that place's index lock
   * while writing the files, and says which branch it is on last: so a held lock in any place refuses, whatever is checked
   * out there now. {@code held} are the places whose lock this write holds itself.
   */
  private List<Checkout> quiet(String ref, List<Held> held) {
    List<Checkout> checkouts = store.checkouts();
    for (Checkout checkout : checkouts) {
      boolean ours = held.stream().anyMatch(place -> place.locked && place.checkout.adminDirectory().equals(checkout.adminDirectory()));
      if ((!ours && Files.exists(checkout.adminDirectory().resolve(INDEX + ".lock"), LinkOption.NOFOLLOW_LINKS))
          || inProgress(checkout.adminDirectory(), ref, onTheBranch(checkout, ref))) {
        throw new Refused(Why.PLACE_BUSY, null);
      }
    }
    return checkouts;
  }

  /** What Git leaves in a working place's own directory while an operation that will move its branch, or write its index, is under way. */
  private static final List<String> IN_PROGRESS = List.of("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG");

  /** A rebase detaches HEAD and keeps the name of the branch it will move when it ends. */
  private static final List<String> REBASED_BRANCH = List.of("rebase-merge/head-name", "rebase-apply/head-name");

  /**
   * Whether an operation is under way that would be cut across by moving the branch: in a working place that has it checked
   * out, a merge, a cherry-pick, a revert or a bisect; in any working place, a rebase of this branch. What cannot be read
   * counts as under way.
   */
  private static boolean inProgress(Path adminDirectory, String ref, boolean onTheBranch) {
    if (onTheBranch && IN_PROGRESS.stream().anyMatch(name -> Files.exists(adminDirectory.resolve(name), LinkOption.NOFOLLOW_LINKS))) {
      return true;
    }
    for (String name : REBASED_BRANCH) {
      Path file = adminDirectory.resolve(name);
      if (Files.exists(file, LinkOption.NOFOLLOW_LINKS)) {
        try {
          if (Files.size(file) > 4096 || Files.readString(file, StandardCharsets.UTF_8).trim().equals(ref)) {
            return true;
          }
        } catch (IOException | RuntimeException unreadable) {
          return true;
        }
      }
    }
    return false;
  }

  private static String firstLine(String message) {
    int end = message.indexOf('\n');
    return end < 0 ? message : message.substring(0, end);
  }

  // ------------------------------------------------------------------------------------------------------------------
  // The tree
  // ------------------------------------------------------------------------------------------------------------------

  /** The written paths as a tree of names: a node is a directory, or a file with its blob. */
  private static final class Node {
    final Map<String, Node> children = new LinkedHashMap<>();
    ObjectId blob;

    void put(String[] segments, ObjectId id) {
      Node node = this;
      for (String segment : segments) {
        if (segment.isEmpty() || node.blob != null) {
          throw new IllegalArgumentException("a written path is a file below directories");
        }
        node = node.children.computeIfAbsent(segment, name -> new Node());
      }
      if (!node.children.isEmpty() || node.blob != null) {
        throw new IllegalArgumentException("a written path is a file below directories");
      }
      node.blob = id;
    }
  }

  /** One entry of a tree object: the bytes of its mode and name as they were read, and the object it names. */
  private record RawEntry(byte[] modeAndName, int mode, byte[] name, ObjectId id) {

    static RawEntry fresh(FileMode mode, byte[] name, ObjectId id) {
      ByteArrayOutputStream head = new ByteArrayOutputStream();
      head.writeBytes(Integer.toOctalString(mode.getBits()).getBytes(StandardCharsets.US_ASCII));
      head.write(' ');
      head.writeBytes(name);
      return new RawEntry(head.toByteArray(), mode.getBits(), name, id);
    }

    RawEntry naming(ObjectId other) {
      return new RawEntry(modeAndName, mode, name, other);
    }

    boolean isTree() {
      return (mode & FileMode.TYPE_MASK) == FileMode.TYPE_TREE;
    }

    boolean isRegularFile() {
      return (mode & FileMode.TYPE_MASK) == FileMode.TYPE_FILE;
    }
  }

  private static List<RawEntry> entries(ObjectReader reader, ObjectId treeId) throws IOException {
    byte[] raw;
    try {
      raw = reader.open(treeId, Constants.OBJ_TREE).getCachedBytes(MAX_TREE_BYTES);
    } catch (IOException | RuntimeException unreadable) {
      throw new MaterialMissing("a tree on the way cannot be read", unreadable);
    }
    List<RawEntry> entries = new ArrayList<>();
    int at = 0;
    while (at < raw.length) {
      int space = at;
      int mode = 0;
      while (space < raw.length && raw[space] != ' ') {
        if (raw[space] < '0' || raw[space] > '7' || space - at > 7) {
          throw new MaterialMissing("a tree on the way is malformed", null);
        }
        mode = (mode << 3) + (raw[space] - '0');
        space++;
      }
      int nul = space + 1;
      while (nul < raw.length && raw[nul] != 0) {
        nul++;
      }
      if (space == at || space >= raw.length || nul == space + 1 || nul + 1 + Constants.OBJECT_ID_LENGTH > raw.length) {
        throw new MaterialMissing("a tree on the way is malformed", null);
      }
      entries.add(new RawEntry(Arrays.copyOfRange(raw, at, nul), mode, Arrays.copyOfRange(raw, space + 1, nul), ObjectId.fromRaw(raw, nul + 1)));
      at = nul + 1 + Constants.OBJECT_ID_LENGTH;
    }
    return entries;
  }

  /**
   * The tree with the node's files set, written to the inserter. {@code treeId} is null for a directory that does not exist
   * yet. Every existing segment on the way must be a tree, and an existing entry at a written path a regular file.
   */
  private ObjectId rewrite(ObjectReader reader, ObjectInserter inserter, ObjectId treeId, Node node, String prefix, Map<String, Optional<RawEntry>> previous)
      throws IOException {
    List<RawEntry> entries = treeId == null ? new ArrayList<>() : entries(reader, treeId);
    for (Map.Entry<String, Node> child : node.children.entrySet()) {
      byte[] name = child.getKey().getBytes(StandardCharsets.UTF_8);
      String path = prefix + child.getKey();
      int found = -1;
      for (int i = 0; i < entries.size(); i++) {
        if (Arrays.equals(entries.get(i).name(), name)) {
          if (found >= 0) {
            throw new MaterialMissing("a tree on the way names an entry twice", null);
          }
          found = i;
        }
      }
      RawEntry existing = found < 0 ? null : entries.get(found);
      Node below = child.getValue();
      RawEntry written;
      if (below.blob != null) {
        if (existing != null && !existing.isRegularFile()) {
          throw new Refused(Why.NOT_A_FILE, null);
        }
        previous.put(path, Optional.ofNullable(existing));
        written = existing == null ? RawEntry.fresh(FileMode.REGULAR_FILE, safe(name, child.getKey(), entries), below.blob) : existing.naming(below.blob);
      } else {
        if (existing != null && !existing.isTree()) {
          throw new Refused(Why.NOT_A_FILE, null);
        }
        ObjectId subtree = rewrite(reader, inserter, existing == null ? null : existing.id(), below, path + "/", previous);
        written = existing == null ? RawEntry.fresh(FileMode.TREE, safe(name, child.getKey(), entries), subtree) : existing.naming(subtree);
      }
      if (existing != null) {
        entries.set(found, written);
      } else {
        entries.add(position(entries, written), written);
      }
    }
    ByteArrayOutputStream tree = new ByteArrayOutputStream();
    for (RawEntry entry : entries) {
      tree.writeBytes(entry.modeAndName());
      tree.write(0);
      byte[] id = new byte[Constants.OBJECT_ID_LENGTH];
      entry.id().copyRawTo(id, 0);
      tree.writeBytes(id);
    }
    return inserter.insert(Constants.OBJ_TREE, tree.toByteArray());
  }

  /** Where a new entry goes in Git's order of a tree, before the first entry that sorts after it; the others stay where they are. */
  private static int position(List<RawEntry> entries, RawEntry added) {
    for (int i = 0; i < entries.size(); i++) {
      RawEntry other = entries.get(i);
      if (Paths.compare(added.name(), 0, added.name().length, added.mode(), other.name(), 0, other.name().length, other.mode()) < 0) {
        return i;
      }
    }
    return entries.size();
  }

  /** The longest name, in bytes, that the file systems a checkout lands on take. */
  private static final int MAX_NAME_BYTES = 255;

  /**
   * A new entry's name, or the refusal of one that would break or confuse a checkout: a name Git refuses on some platform,
   * one longer than a file system takes, or one that a file system that folds case or normalises Unicode would take for an
   * entry the tree already has (the other entries of this directory, those this write adds included).
   */
  private byte[] safe(byte[] name, String text, List<RawEntry> siblings) {
    try {
      names.checkPathSegment(name, 0, name.length);
    } catch (CorruptObjectException unsafe) {
      throw new Refused(Why.NAME_UNSAFE, null);
    }
    if (name.length > MAX_NAME_BYTES) {
      throw new Refused(Why.NAME_UNSAFE, null);
    }
    String folded = Eligibility.folded(text);
    for (RawEntry sibling : siblings) {
      if (Eligibility.folded(new String(sibling.name(), StandardCharsets.UTF_8)).equals(folded)) {
        throw new Refused(Why.NAME_UNSAFE, null);
      }
    }
    return name;
  }

  // ------------------------------------------------------------------------------------------------------------------
  // The index of a working place
  // ------------------------------------------------------------------------------------------------------------------

  /** What to do with a written path in one index, decided when the index was locked. */
  private enum Plan {
    /** The entry is as the previous commit had it: it takes the new blob. */
    SET(Staged.NEW_CONTENT),
    SET_NOT_CHECKED_OUT(Staged.NEW_CONTENT_NOT_CHECKED_OUT),
    /** The path is new and the index has nothing there: an entry is added. */
    ADD(Staged.NEW_CONTENT),
    /** The file was published from this very place: whatever older thing is staged for it makes way, as for {@code git commit -- <path>}. */
    REPLACE(Staged.NEW_CONTENT),
    /** The entry already holds the new blob. */
    HOLDS(Staged.NEW_CONTENT),
    HOLDS_NOT_CHECKED_OUT(Staged.NEW_CONTENT_NOT_CHECKED_OUT),
    /** Something else is staged, a deletion included: it is someone's work and stays. */
    LEAVE(Staged.OTHER_LEFT);

    final Staged result;

    Plan(Staged result) {
      this.result = result;
    }

    boolean writes() {
      return this == SET || this == SET_NOT_CHECKED_OUT || this == REPLACE || this == ADD;
    }
  }

  /** The locked index of one working place, or the fact that it has none. */
  private final class Held {
    final Checkout checkout;
    final DirCache index;
    final Map<String, Plan> plans = new LinkedHashMap<>();
    final Map<String, ObjectId> blobs;
    final Map<String, FileMode> modes = new HashMap<>();
    private boolean locked;

    Held(Checkout checkout, DirCache index, Map<String, ObjectId> blobs) {
      this.checkout = checkout;
      this.index = index;
      this.blobs = blobs;
      this.locked = index != null;
    }

    /** What the index would hold for each written path, were the branch moved now. */
    Map<String, Staged> planned() {
      Map<String, Staged> result = new LinkedHashMap<>();
      if (index == null) {
        blobs.keySet().forEach(path -> result.put(path, Staged.NO_INDEX));
      } else {
        plans.forEach((path, plan) -> result.put(path, plan.result));
      }
      return result;
    }

    private boolean writes() {
      return index != null && plans.values().stream().anyMatch(Plan::writes);
    }

    /** Before the branch moves: writes the index as it will be into the lock file, when a path needs it. */
    void stage() {
      if (!writes()) {
        return;
      }
      if (plans.containsValue(Plan.REPLACE)) {
        // Taken out and added anew: an entry keeps its marks (intent-to-add, which is no content), and a new one has none.
        DirCacheEditor out = index.editor();
        plans.forEach(
            (path, plan) -> {
              if (plan == Plan.REPLACE) {
                out.add(new DirCacheEditor.DeletePath(path));
              }
            });
        out.finish();
      }
      DirCacheEditor editor = index.editor();
      plans.forEach(
          (path, plan) -> {
            if (plan.writes()) {
              ObjectId blob = blobs.get(path);
              editor.add(
                  new DirCacheEditor.PathEdit(path) {
                    @Override
                    public void apply(DirCacheEntry entry) {
                      if (plan == Plan.ADD || plan == Plan.REPLACE) {
                        entry.setFileMode(modes.getOrDefault(path, FileMode.REGULAR_FILE));
                      }
                      entry.setObjectId(blob);
                      // No cached facts of the file: Git reads the file again before it calls the path clean.
                      entry.setLength(0);
                      entry.setLastModified(Instant.EPOCH);
                      entry.setCreationTime(0);
                    }
                  });
            }
          });
      editor.finish();
      try {
        index.write();
      } catch (IOException | RuntimeException notTaken) {
        throw new Refused(Why.STORE_BUSY, null); // a full disk, for one
      }
    }

    /** After the branch moved and the working files were written: the lock file becomes the index. Never throws. */
    Map<String, Staged> bring() {
      Map<String, Staged> result = new LinkedHashMap<>();
      if (index == null) {
        blobs.keySet().forEach(path -> result.put(path, Staged.NO_INDEX));
        return result;
      }
      boolean written = true;
      if (writes()) {
        try {
          // JGit renames by deleting the target when the first rename fails. Without the lock file, which someone took for a
          // leftover and removed, that would delete the index and put nothing in its place.
          written = Files.exists(checkout.adminDirectory().resolve(INDEX + ".lock"), LinkOption.NOFOLLOW_LINKS) && index.commit();
          locked = false; // committed, released by the failed commit, or gone
        } catch (Throwable failed) { // the revision exists: whatever fails here is told, never thrown
          written = false;
        }
      }
      for (Map.Entry<String, Plan> plan : plans.entrySet()) {
        result.put(plan.getKey(), plan.getValue().writes() && !written ? Staged.NOT_WRITTEN : plan.getValue().result);
      }
      return result;
    }

    void release() {
      if (locked) {
        locked = false;
        try {
          index.unlock();
        } catch (RuntimeException alreadyGone) {
          // nothing to give back
        }
      }
    }
  }

  /**
   * Locks the index of a working place and decides what each written path needs there. Refused, with the lock released,
   * when another process holds the lock, when JGit cannot read the index (a sparse or split index, a damaged one), or when
   * a written path is in a merge conflict there.
   */
  private Held hold(Checkout checkout, Map<String, ObjectId> blobs, Map<String, Optional<RawEntry>> previous, Map<String, Path> publishedFrom) {
    Path file = checkout.adminDirectory().resolve(INDEX);
    if (!Files.exists(file)) {
      return new Held(checkout, null, blobs);
    }
    DirCache index;
    try {
      index = DirCache.lock(file.toFile(), FS.DETECTED);
    } catch (LockFailedException busy) {
      throw new Refused(Why.PLACE_BUSY, null);
    } catch (IOException | RuntimeException unreadable) {
      throw new Refused(Why.INDEX_UNREADABLE, null);
    }
    Held held = new Held(checkout, index, blobs);
    try {
      for (Map.Entry<String, ObjectId> written : blobs.entrySet()) {
        String path = written.getKey();
        Optional<RawEntry> was = previous.get(path);
        Plan plan = plan(index, path, written.getValue(), was.map(RawEntry::id));
        if (plan == Plan.LEAVE && checkout.place().root().equals(publishedFrom.get(path))) {
          plan = Plan.REPLACE;
          was.ifPresent(entry -> held.modes.put(path, FileMode.fromBits(entry.mode())));
        }
        held.plans.put(path, plan);
      }
      return held;
    } catch (RuntimeException refused) {
      held.release();
      throw refused;
    }
  }

  private static Plan plan(DirCache index, String path, ObjectId blob, Optional<ObjectId> previous) {
    int at = index.findEntry(path);
    if (at < 0) {
      return previous.isEmpty() && free(index, path) ? Plan.ADD : Plan.LEAVE; // a staged deletion is left staged
    }
    DirCacheEntry entry = index.getEntry(at);
    boolean more = at + 1 < index.getEntryCount() && index.getEntry(at + 1).getPathString().equals(path);
    if (entry.getStage() != DirCacheEntry.STAGE_0 || more) {
      throw new Refused(Why.PLACE_BUSY, null); // a merge is under way on this path
    }
    if (entry.isIntentToAdd()) {
      return Plan.LEAVE; // announced, with no content: it is not the empty file its object id says
    }
    boolean file = (entry.getRawMode() & FileMode.TYPE_MASK) == FileMode.TYPE_FILE;
    boolean checkedOut = !entry.isSkipWorkTree();
    if (file && entry.getObjectId().equals(blob)) {
      return checkedOut ? Plan.HOLDS : Plan.HOLDS_NOT_CHECKED_OUT;
    }
    if (file && previous.filter(entry.getObjectId()::equals).isPresent()) {
      return checkedOut ? Plan.SET : Plan.SET_NOT_CHECKED_OUT;
    }
    return Plan.LEAVE;
  }

  /** Whether an entry can be added at the path: nothing staged is a file where a directory is needed, or the other way round. */
  private static boolean free(DirCache index, String path) {
    for (int slash = path.indexOf('/'); slash > 0; slash = path.indexOf('/', slash + 1)) {
      if (index.findEntry(path.substring(0, slash)) >= 0) {
        return false;
      }
    }
    return index.getEntriesWithin(path).length == 0;
  }
}
