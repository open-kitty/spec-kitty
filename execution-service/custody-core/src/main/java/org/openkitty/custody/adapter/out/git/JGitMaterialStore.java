package org.openkitty.custody.adapter.out.git;

import org.openkitty.custody.application.port.out.MaterialStore;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Deque;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.stream.Stream;
import java.nio.file.FileVisitResult;
import java.nio.file.SimpleFileVisitor;
import java.nio.file.attribute.BasicFileAttributes;
import java.util.TreeSet;
import java.util.stream.Collectors;
import java.util.stream.StreamSupport;
import org.eclipse.jgit.errors.IncorrectObjectTypeException;
import org.eclipse.jgit.errors.MissingObjectException;
import org.eclipse.jgit.lib.Config;
import org.eclipse.jgit.lib.Constants;
import org.eclipse.jgit.lib.FileMode;
import org.eclipse.jgit.lib.ObjectId;
import org.eclipse.jgit.lib.ObjectLoader;
import org.eclipse.jgit.lib.ObjectReader;
import org.eclipse.jgit.lib.PersonIdent;
import org.eclipse.jgit.lib.Ref;
import org.eclipse.jgit.lib.Repository;
import org.eclipse.jgit.revwalk.RevCommit;
import org.eclipse.jgit.revwalk.RevWalk;
import org.eclipse.jgit.revwalk.filter.RevFilter;
import org.eclipse.jgit.storage.file.FileBasedConfig;
import org.eclipse.jgit.storage.file.FileRepositoryBuilder;
import org.eclipse.jgit.treewalk.TreeWalk;
import org.eclipse.jgit.treewalk.filter.AndTreeFilter;
import org.eclipse.jgit.treewalk.filter.PathFilter;
import org.eclipse.jgit.treewalk.filter.TreeFilter;
import org.eclipse.jgit.util.FS;
import org.eclipse.jgit.util.SystemReader;
import org.openkitty.custody.application.Lru;
import org.openkitty.custody.domain.RefTip;

/**
 * Git as the material store, read with JGit from the repository's common git directory. It needs no checkout and no
 * {@code git} binary, works on a bare repository, and writes nothing: no file, no ref, no lock, no object. The one class
 * that writes is {@link JGitMaterialWriter}, which exists only in a service started with writes.
 */
public final class JGitMaterialStore implements MaterialStore {

  private static final String HEADS = "refs/heads/";
  private static final String REMOTES = "refs/remotes/";
  /** The most entries, and characters of their paths, one listing of a tree holds: a small crafted tree can name millions. */
  private static final int MAX_ENTRIES = 50_000;
  private static final int MAX_PATH_CHARACTERS = 8_000_000;

  private final Repository repository;
  private final Path gitDir;
  private final Path mainWorkingTree;
  /**
   * What was derived from walking history. A commit's parents never change, but in a shallow repository the history
   * that can be read does, when it is deepened: everything here belongs to one extent of it and is dropped with it.
   */
  private static final class Derived {
    final String extent;
    final Lru<String, List<String>> mergeBases = new Lru<>(50_000);
    final Lru<String, Optional<List<String>>> histories = new Lru<>(2_000);
    /** The parents of the commits asked about, for merge bases; read once and kept, where a walk costs as much for every pair. */
    final Ancestry ancestry;
    /** By the directory whose children are followed: for Missions, one. */
    final Map<String, DirectoryPast> pasts = new HashMap<>();

    Derived(String extent, Repository repository) {
      this.extent = extent;
      this.ancestry = new Ancestry(repository, (reader, commit, number, parents) -> {});
    }
  }

  private volatile Derived derived;

  private JGitMaterialStore(Repository repository, Path gitDir, Path mainWorkingTree) {
    this.repository = repository;
    this.gitDir = gitDir;
    this.mainWorkingTree = mainWorkingTree;
    this.derived = new Derived(historyExtent(), repository);
  }

  /** The root is refused: it is no repository, or it is a linked working tree. The message carries no path. */
  public static final class RootRefused extends Exception {
    private static final long serialVersionUID = 1L;

    RootRefused(String message) {
      super(message);
    }
  }

  /** Whether Git accepts the full name of a ref: JGit's rule, and the one of Git's that it lacks (no part ends in {@code .lock}). */
  public static boolean isRefName(String name) {
    return Repository.isValidRefName(name) && !name.contains(".lock/");
  }

  /** Opens the repository a root names: its main working tree, or a bare repository. */
  public static JGitMaterialStore open(Path root) throws RootRefused {
    try {
      Path real = root.toRealPath();
      Path dotGit = real.resolve(Constants.DOT_GIT);
      Path gitDir;
      Path workingTree = real;
      if (Files.isDirectory(dotGit)) {
        gitDir = dotGit;
      } else if (Files.isRegularFile(dotGit)) {
        gitDir = pointer(dotGit, real);
        if (Files.exists(gitDir.resolve("commondir"))) {
          throw new RootRefused("the root is a linked working tree; name the repository's main working tree");
        }
      } else if (Files.isRegularFile(real.resolve(Constants.HEAD)) && Files.isDirectory(real.resolve("objects")) && Files.isDirectory(real.resolve("refs"))) {
        gitDir = real;
        workingTree = null;
      } else {
        throw new RootRefused("the root is no Git repository");
      }
      isolateFromHost();
      Repository repository = new FileRepositoryBuilder().setGitDir(gitDir.toFile()).setMustExist(true).build();
      // In memory only (never saved): read the commit-graph file when the repository has one.
      repository.getConfig().setBoolean("core", null, "commitGraph", true);
      return new JGitMaterialStore(repository, gitDir.toRealPath(), workingTree);
    } catch (IOException e) {
      throw new RootRefused("the root cannot be opened as a Git repository (" + e.getClass().getSimpleName() + ")");
    }
  }

  private static Path pointer(Path file, Path base) throws IOException {
    String text = Files.readString(file, StandardCharsets.UTF_8).trim();
    if (!text.startsWith("gitdir:")) {
      throw new IOException("not a gitdir pointer");
    }
    return base.resolve(text.substring("gitdir:".length()).trim()).normalize();
  }

  /**
   * Cuts JGit off from the host's Git configuration. JGit's own reader runs {@code git} to find the system configuration,
   * reads the user's {@code ~/.gitconfig}, and measures a file system's timestamp resolution by creating a probe file in
   * the directory it reads (here: the repository), saving the result under the user's XDG configuration directory. This
   * service executes nothing and, unless it is started with writes, writes nothing outside its state directory; in either
   * case it takes no identity and no setting from the host. So JGit is given empty in-memory
   * configurations that answer the timestamp question up front, and sees no environment variable. The reader is
   * process-wide, as JGit's is.
   */
  public static void isolateFromHost() {
    if (!(SystemReader.getInstance() instanceof Isolated)) {
      SystemReader.setInstance(new Isolated(SystemReader.getInstance()));
    }
  }

  private static final class Isolated extends SystemReader.Delegate {

    Isolated(SystemReader host) {
      super(host);
    }

    @Override
    public String getenv(String variable) {
      return null;
    }

    @Override
    public FileBasedConfig openSystemConfig(Config parent, FS fs) {
      return new NoFile(parent, fs);
    }

    @Override
    public FileBasedConfig openUserConfig(Config parent, FS fs) {
      return new NoFile(parent, fs);
    }

    @Override
    public FileBasedConfig openJGitConfig(Config parent, FS fs) {
      return new NoFile(parent, fs);
    }
  }

  /** A configuration with no file behind it: nothing is loaded, nothing is saved. */
  private static final class NoFile extends FileBasedConfig {

    NoFile(Config parent, FS fs) {
      super(parent, null, fs);
    }

    @Override
    public void load() {
      // nothing to read
    }

    @Override
    public void save() {
      // nothing is written
    }

    @Override
    public boolean isOutdated() {
      return false;
    }

    /**
     * Every file system is answered with a coarse timestamp resolution, so JGit never measures one. Coarse is the safe
     * side: JGit reads a ref file again when it changed within this interval of being read.
     */
    @Override
    public String getString(String section, String subsection, String name) {
      if ("filesystem".equals(section) && ("timestampResolution".equals(name) || "minRacyThreshold".equals(name))) {
        return "2 seconds";
      }
      return super.getString(section, subsection, name);
    }

    @Override
    public String toString() {
      return "NoFile";
    }
  }

  @Override
  public Refs refs() {
    try {
      // Before the refs are listed: a file seen here, not listed after and still there is one the listing passed over.
      Map<String, Path> files = refFiles();
      List<RefTip> tips = new ArrayList<>();
      Set<String> remotes = new LinkedHashSet<>();
      Map<String, String> aliases = new HashMap<>();
      for (Ref ref : repository.getRefDatabase().getRefsByPrefix(HEADS, REMOTES)) {
        String name = ref.getName();
        if (ref.isSymbolic() && name.startsWith(HEADS)) {
          aliases.put(name, ref.getLeaf().getName());
        }
        int remoteEnd = name.startsWith(REMOTES) ? name.indexOf('/', REMOTES.length()) : -1;
        if (remoteEnd > 0) {
          remotes.add(name.substring(REMOTES.length(), remoteEnd));
        }
        // A branch that is another name for a branch has that one's tip. A remote's HEAD is no branch: it says which is the default.
        boolean remoteHead = ref.isSymbolic() && name.startsWith(REMOTES) && name.endsWith("/HEAD");
        if (!remoteHead && ref.getObjectId() != null) {
          tips.add(new RefTip(name, ref.getObjectId().name()));
        }
      }
      Map<String, String> remoteHeads = remoteHeads(remotes);
      Set<String> branches = tips.stream().map(RefTip::ref).collect(Collectors.toSet());
      Set<String> unreadable = new TreeSet<>();
      Optional<String> defaultRemote = defaultRemote(remotes, remoteHeads, branches);
      Set<String> defaults = new LinkedHashSet<>();
      defaultRemote
          .map(remoteHeads::get)
          .ifPresent(
              target -> {
                defaults.add(HEADS + target.substring(REMOTES.length() + defaultRemote.get().length() + 1));
                defaults.add(target);
                // Whatever a local branch of that name holds: it can be what was left behind when the default was renamed.
                if (!branches.contains(target)) {
                  unreadable.add(target);
                }
              });
      if (mainWorkingTree == null) {
        Ref head = repository.getRefDatabase().exactRef(Constants.HEAD);
        if (head != null && head.isSymbolic() && head.getTarget().getName().startsWith(HEADS)) {
          String name = head.getTarget().getName();
          defaults.add(name);
          if (!branches.contains(name) && !branches.isEmpty()) { // with no branch at all it is a repository nothing was put in yet
            unreadable.add(name);
          }
        }
      }
      for (Map.Entry<String, Path> file : files.entrySet()) {
        String name = file.getKey();
        boolean known = branches.contains(name) || (name.endsWith("/HEAD") && remoteHeads.containsKey(name.substring(REMOTES.length(), name.length() - "/HEAD".length())));
        if (known ? isEmpty(file.getValue()) : Files.exists(file.getValue())) {
          unreadable.add(name);
        }
      }
      tips.removeIf(tip -> unreadable.contains(tip.ref()));
      return new Refs(tips, List.copyOf(defaults), defaultRemote, branches.containsAll(remoteHeads.values()), List.copyOf(unreadable), Map.copyOf(aliases), derived().extent);
    } catch (IOException e) {
      throw new StoreUnavailable("the refs cannot be read", e);
    }
  }

  /**
   * The remote that says where its default branch is, when one does; a {@code HEAD} whose branch is there comes before one
   * whose branch is gone. When none does: the only remote there is.
   */
  private static Optional<String> defaultRemote(Set<String> remotes, Map<String, String> remoteHeads, Set<String> branches) {
    List<String> live = remoteHeads.keySet().stream().filter(remote -> branches.contains(remoteHeads.get(remote))).toList();
    Collection<String> saying = live.isEmpty() ? remoteHeads.keySet() : live;
    Collection<String> candidates = saying.isEmpty() ? remotes : saying;
    return candidates.size() == 1 ? Optional.of(candidates.iterator().next()) : Optional.empty();
  }

  /** The branches that are a file of their own, by ref name. A listing of the refs leaves out, silently, one that is damaged or names nothing. */
  private Map<String, Path> refFiles() throws IOException {
    Map<String, Path> files = new HashMap<>();
    for (String prefix : List.of(HEADS, REMOTES)) {
      Path directory = gitDir.resolve(prefix);
      if (Files.isDirectory(directory)) {
        Files.walkFileTree(
            directory,
            new SimpleFileVisitor<>() {
              @Override
              public FileVisitResult visitFile(Path file, BasicFileAttributes attributes) {
                String name = StreamSupport.stream(gitDir.relativize(file).spliterator(), false).map(Path::toString).collect(Collectors.joining("/"));
                if (attributes.isRegularFile() && Repository.isValidRefName(name)) { // a lock file's name is no valid one
                  files.put(name, file);
                }
                return FileVisitResult.CONTINUE;
              }

              @Override
              public FileVisitResult visitFileFailed(Path file, IOException gone) {
                return FileVisitResult.CONTINUE; // refs are packed and removed while they are read
              }

              @Override
              public FileVisitResult postVisitDirectory(Path visited, IOException gone) {
                return FileVisitResult.CONTINUE;
              }
            });
      }
    }
    return files;
  }

  /** An empty ref file is what a crash leaves; git writes a ref whole and then renames it. */
  private static boolean isEmpty(Path refFile) {
    try {
      return Files.size(refFile) == 0;
    } catch (IOException gone) {
      return false;
    }
  }

  /**
   * By remote, the branch its {@code HEAD} names. Each is read by its own name: a listing of the refs leaves out a
   * {@code HEAD} whose branch is gone, and with it that the repository has a default branch.
   */
  private Map<String, String> remoteHeads(Set<String> withBranches) throws IOException {
    Set<String> remotes = new LinkedHashSet<>(withBranches);
    remotes.addAll(repository.getRemoteNames());
    Map<String, String> heads = new HashMap<>();
    for (String remote : remotes) {
      String branches = REMOTES + remote + "/";
      Ref head = Repository.isValidRefName(branches + Constants.HEAD) ? repository.getRefDatabase().exactRef(branches + Constants.HEAD) : null;
      if (head != null && head.isSymbolic() && head.getTarget().getName().startsWith(branches)) {
        heads.put(remote, head.getTarget().getName());
      }
    }
    return heads;
  }

  /** What is derived from history, for the history that can be read now. */
  private Derived derived() {
    String extent = historyExtent();
    Derived current = derived;
    if (!current.extent.equals(extent)) {
      current = new Derived(extent, repository);
      derived = current;
    }
    return current;
  }

  /** The content of the repository's {@code shallow} file, which lists the commits whose parents are cut off; empty when there is none. */
  private String historyExtent() {
    try {
      return new String(Files.readAllBytes(gitDir.resolve("shallow")), StandardCharsets.ISO_8859_1);
    } catch (IOException absent) {
      return "";
    }
  }

  @Override
  public Optional<CommitInfo> commit(String commitId) {
    try (RevWalk walk = new RevWalk(repository)) {
      RevCommit commit = walk.parseCommit(ObjectId.fromString(commitId));
      List<String> parents = Stream.of(commit.getParents()).map(RevCommit::name).toList();
      // A commit object need not name an author; JGit then answers null.
      PersonIdent author = commit.getAuthorIdent();
      return Optional.of(
          new CommitInfo(
              commit.name(),
              commit.getTree().name(),
              parents,
              commit.getCommitTime(),
              Optional.ofNullable(author).map(ident -> ident.getWhenAsInstant().getEpochSecond()),
              Optional.ofNullable(author).map(PersonIdent::getName),
              commit.getShortMessage()));
    } catch (MissingObjectException | IncorrectObjectTypeException e) {
      return Optional.empty();
    } catch (IOException | RuntimeException e) {
      throw new MaterialMissing("the commit cannot be read", e);
    }
  }

  @Override
  public Optional<Entry> entry(String treeId, String path) {
    try (ObjectReader reader = repository.newObjectReader();
        TreeWalk walk = TreeWalk.forPath(reader, path, ObjectId.fromString(treeId))) {
      return walk == null ? Optional.empty() : Optional.of(new Entry(path, kind(walk.getFileMode(0)), walk.getObjectId(0).name()));
    } catch (IOException | RuntimeException e) {
      throw new MaterialMissing("the tree cannot be read", e);
    }
  }

  @Override
  public List<Entry> children(String treeId) {
    return walk(treeId, false);
  }

  @Override
  public List<Entry> leaves(String treeId) {
    return walk(treeId, true);
  }

  private List<Entry> walk(String treeId, boolean recursive) {
    try (ObjectReader reader = repository.newObjectReader();
        TreeWalk walk = new TreeWalk(reader)) {
      walk.addTree(ObjectId.fromString(treeId));
      walk.setRecursive(recursive);
      List<Entry> entries = new ArrayList<>();
      long characters = 0;
      while (walk.next()) {
        String path = walk.getPathString();
        characters += path.length();
        if (entries.size() == MAX_ENTRIES || characters > MAX_PATH_CHARACTERS) {
          throw new MaterialMissing("the tree has more entries than are read", null);
        }
        entries.add(new Entry(path, kind(walk.getFileMode(0)), walk.getObjectId(0).name()));
      }
      return entries;
    } catch (MaterialMissing tooMany) {
      throw tooMany;
    } catch (IOException | RuntimeException e) {
      // JGit reports a malformed tree as an unchecked exception.
      throw new MaterialMissing("the tree cannot be read", e);
    }
  }

  private static EntryKind kind(FileMode mode) {
    return switch (mode.getObjectType()) {
      case Constants.OBJ_TREE -> EntryKind.TREE;
      case Constants.OBJ_COMMIT -> EntryKind.GITLINK;
      default -> FileMode.SYMLINK.equals(mode) ? EntryKind.SYMLINK : EntryKind.FILE;
    };
  }

  @Override
  public long blobSize(String blobId) {
    try (ObjectReader reader = repository.newObjectReader()) {
      return reader.getObjectSize(ObjectId.fromString(blobId), Constants.OBJ_BLOB);
    } catch (IOException | RuntimeException e) {
      throw new MaterialMissing("the blob cannot be read", e);
    }
  }

  @Override
  public byte[] blob(String blobId) {
    try (ObjectReader reader = repository.newObjectReader()) {
      ObjectLoader loader = reader.open(ObjectId.fromString(blobId), Constants.OBJ_BLOB);
      return loader.getBytes();
    } catch (IOException | RuntimeException e) {
      throw new MaterialMissing("the blob cannot be read", e);
    }
  }

  @Override
  public List<String> mergeBases(String commitA, String commitB) {
    if (commitA.equals(commitB)) {
      return List.of(commitA);
    }
    Derived current = derived();
    String key = commitA.compareTo(commitB) < 0 ? commitA + commitB : commitB + commitA;
    return current.mergeBases.get(
        key,
        k -> {
          try {
            synchronized (current.ancestry) {
              return current.ancestry.mergeBases(ObjectId.fromString(commitA), ObjectId.fromString(commitB)).stream().map(ObjectId::name).sorted().toList();
            }
          } catch (IOException | RuntimeException e) {
            throw new MaterialMissing("the history cannot be read", e);
          }
        });
  }

  @Override
  public boolean reachableFromAny(String commitId, Collection<String> tipCommits) {
    if (tipCommits.contains(commitId)) {
      return true;
    }
    try (RevWalk walk = new RevWalk(repository)) {
      RevCommit target = walk.parseCommit(ObjectId.fromString(commitId));
      List<RevCommit> starters = new ArrayList<>();
      for (String tip : tipCommits) {
        try {
          starters.add(walk.parseCommit(ObjectId.fromString(tip)));
        } catch (IncorrectObjectTypeException notACommit) {
          // A branch that names no commit holds no history.
        }
      }
      return walk.getObjectReader().createReachabilityChecker(walk).areAllReachable(List.of(target), starters.stream()).isEmpty();
    } catch (IOException | RuntimeException damaged) {
      return reachableInWhatCanBeRead(ObjectId.fromString(commitId), tipCommits);
    }
  }

  /**
   * The same in a history with a commit that cannot be read: found by any way that can be, it is reachable; not found, it
   * could be behind what cannot be read, and that is no "no".
   */
  private boolean reachableInWhatCanBeRead(ObjectId sought, Collection<String> tipCommits) {
    try (RevWalk walk = new RevWalk(repository)) {
      Set<ObjectId> seen = new HashSet<>();
      Deque<ObjectId> open = new ArrayDeque<>();
      tipCommits.stream().map(ObjectId::fromString).filter(seen::add).forEach(open::add);
      Exception unreadable = null;
      while (!open.isEmpty()) {
        ObjectId next = open.remove();
        if (next.equals(sought)) {
          return true;
        }
        try {
          for (RevCommit parent : walk.parseCommit(next).getParents()) {
            if (seen.add(parent.copy())) {
              open.add(parent.copy());
            }
          }
        } catch (IncorrectObjectTypeException notACommit) {
          // Holds no history.
        } catch (IOException | RuntimeException damaged) {
          unreadable = damaged;
        }
      }
      if (unreadable != null) {
        throw new MaterialMissing("the history cannot be read", unreadable);
      }
      return false;
    }
  }

  @Override
  public Optional<List<String>> history(String tipCommit, String path, Optional<String> after, int limit) {
    // The history below a commit never changes, so a page of it is kept by the commit it starts from.
    return derived().histories.get(tipCommit + "\0" + path + "\0" + after.orElse("") + "\0" + limit, key -> walkHistory(tipCommit, path, after, limit));
  }

  /** Empty when {@code after} is given and the walk never meets it. */
  private Optional<List<String>> walkHistory(String tipCommit, String path, Optional<String> after, int limit) {
    try (RevWalk walk = new RevWalk(repository)) {
      walk.markStart(walk.parseCommit(ObjectId.fromString(tipCommit)));
      walk.setTreeFilter(AndTreeFilter.create(PathFilter.create(path), TreeFilter.ANY_DIFF));
      List<String> commits = new ArrayList<>();
      boolean collecting = after.isEmpty();
      for (RevCommit commit : walk) {
        if (collecting) {
          commits.add(commit.name());
          if (commits.size() >= limit) {
            break;
          }
        } else if (commit.name().equals(after.get())) {
          collecting = true;
        }
      }
      return collecting ? Optional.of(List.copyOf(commits)) : Optional.empty();
    } catch (IOException | RuntimeException e) {
      throw new MaterialMissing("the history cannot be read", e);
    }
  }

  @Override
  public boolean heldInHistory(String tipCommit, String path, String treeId) {
    int slash = path.lastIndexOf('/');
    String directory = slash < 0 ? "" : path.substring(0, slash);
    Derived current = derived();
    DirectoryPast past;
    synchronized (current.pasts) {
      past = current.pasts.computeIfAbsent(directory, key -> new DirectoryPast(repository, key));
    }
    try {
      return past.held(ObjectId.fromString(tipCommit), path.substring(slash + 1), ObjectId.fromString(treeId));
    } catch (IOException | RuntimeException e) {
      throw new MaterialMissing("the history cannot be read", e);
    }
  }

  @Override
  public List<WorkingPlace> workingPlaces() {
    return checkouts().stream().map(Checkout::place).toList();
  }

  /** A working place with the directory that holds its own {@code HEAD} and index: the git directory, or its entry under {@code worktrees/}. */
  record Checkout(WorkingPlace place, Path adminDirectory) {}

  Repository repository() {
    return repository;
  }

  /**
   * Why this repository cannot be written, in words for whoever starts the service; empty when it can. A write must see
   * every checkout of the branch it moves, and {@link #checkouts} reads them from files that this repository may not have.
   */
  public Optional<String> notWritable() {
    String refStorage = repository.getConfig().getString("extensions", null, "refStorage");
    if (refStorage != null && !refStorage.equalsIgnoreCase("files")) {
      return Optional.of("the repository keeps its refs in another form than files (extensions.refStorage), in which the service cannot see which branch a working tree has checked out");
    }
    String worktree = repository.getConfig().getString("core", null, "worktree");
    if (worktree != null && !sameDirectory(gitDir.resolve(worktree), mainWorkingTree)) { // a submodule's names the root itself
      return Optional.of("the repository has its working tree in another place than the root (core.worktree), where the service does not look");
    }
    return Optional.empty();
  }

  private static boolean sameDirectory(Path one, Path other) {
    try {
      return other != null && Files.isSameFile(one, other);
    } catch (IOException gone) {
      return false;
    }
  }

  List<Checkout> checkouts() {
    List<Checkout> places = new ArrayList<>();
    if (mainWorkingTree != null) {
      places.add(new Checkout(place(mainWorkingTree, gitDir.resolve(Constants.HEAD)), gitDir));
    }
    Path linked = gitDir.resolve("worktrees");
    if (Files.isDirectory(linked)) {
      try (Stream<Path> entries = Files.list(linked)) {
        for (Path entry : entries.sorted().toList()) {
          Path gitdirFile = entry.resolve("gitdir");
          if (!Files.isRegularFile(gitdirFile)) {
            continue;
          }
          // The file names the working tree's .git file; its parent is the working tree.
          Path dotGit = entry.resolve(Files.readString(gitdirFile, StandardCharsets.UTF_8).trim()).normalize();
          Path root = dotGit.getParent();
          // Only a working tree whose own .git file points back at this entry is one of the repository's.
          if (root != null && Files.isDirectory(root, LinkOption.NOFOLLOW_LINKS) && pointsBack(dotGit, root, entry)) {
            places.add(new Checkout(place(root, entry.resolve(Constants.HEAD)), entry));
          }
        }
      } catch (IOException e) {
        throw new StoreUnavailable("the working trees cannot be listed", e);
      }
    }
    return places;
  }

  private static boolean pointsBack(Path dotGit, Path root, Path entry) {
    try {
      return Files.isRegularFile(dotGit, LinkOption.NOFOLLOW_LINKS) && pointer(dotGit, root).toRealPath().equals(entry.toRealPath());
    } catch (IOException | RuntimeException unreadable) {
      return false;
    }
  }

  private WorkingPlace place(Path root, Path headFile) {
    try {
      String head = Files.readString(headFile, StandardCharsets.UTF_8).trim();
      if (head.startsWith("ref:")) {
        String name = head.substring("ref:".length()).trim();
        Ref ref = repository.getRefDatabase().exactRef(name);
        if (ref != null) {
          name = ref.getLeaf().getName(); // HEAD may name another name for a branch; a commit there moves the branch itself
        }
        return new WorkingPlace(root, Optional.of(name), Optional.ofNullable(ref).map(Ref::getObjectId).map(ObjectId::name));
      }
      return new WorkingPlace(root, Optional.empty(), Optional.of(head).filter(ObjectId::isId));
    } catch (IOException e) {
      return new WorkingPlace(root, Optional.empty(), Optional.empty());
    }
  }

  @Override
  public void close() {
    repository.close();
  }
}
