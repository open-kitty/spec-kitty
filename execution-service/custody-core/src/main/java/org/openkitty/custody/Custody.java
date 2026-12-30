package org.openkitty.custody;

import java.time.Instant;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.ConcurrentHashMap;
import java.util.regex.Pattern;
import org.openkitty.custody.Arrangement.Kinds;
import org.openkitty.custody.Arrangement.Located;
import org.openkitty.custody.CurrentResolver.Outcome;
import org.openkitty.custody.CurrentResolver.State;
import org.openkitty.custody.CustodyException.Code;
import org.openkitty.custody.Model.Artefact;
import org.openkitty.custody.Model.ArtefactListing;
import org.openkitty.custody.Model.Content;
import org.openkitty.custody.Model.Draft;
import org.openkitty.custody.Model.Holder;
import org.openkitty.custody.Model.MaterialState;
import org.openkitty.custody.Model.Revision;
import org.openkitty.custody.Model.RevisionPage;
import org.openkitty.custody.Model.Selection;
import org.openkitty.custody.Model.Source;
import org.openkitty.custody.Model.UndertakingDetail;
import org.openkitty.custody.Model.UndertakingPage;
import org.openkitty.custody.Model.UndertakingSummary;
import org.openkitty.custody.Model.Workspace;
import org.openkitty.custody.Model.WorkspaceListing;
import org.openkitty.custody.WorkingPlaces.DiskFile;
import org.openkitty.custody.WorkingPlaces.Held;
import org.openkitty.custody.store.MaterialStore;
import org.openkitty.custody.store.MaterialStore.CommitInfo;
import org.openkitty.custody.store.MaterialStore.Entry;
import org.openkitty.custody.store.MaterialStore.EntryKind;
import org.openkitty.custody.store.MaterialStore.MaterialMissing;
import org.openkitty.custody.store.MaterialStore.RefTip;
import org.openkitty.custody.store.MaterialStore.Refs;

/**
 * Read-only undertaking custody: which undertakings the store holds, which artefacts each holds, what an artefact says now
 * or at a revision, and which revisions it has. Refs are read again on every request; only data keyed by an object id is
 * kept between requests (D10).
 */
public final class Custody {

  private static final Pattern UNDERTAKING_ID = Pattern.compile("^[0-9A-HJKMNP-TV-Z]{26}$");
  private static final Pattern REVISION_ID = Pattern.compile("^[0-9a-f]{40}$");
  private static final Pattern WORKSPACE_ID = Pattern.compile("^[0-9a-f]{16}$");
  private static final int MAX_REF_LENGTH = 255;

  private static final String ADDED = "added";
  private static final String MODIFIED = "modified";
  private static final String DELETED = "deleted";
  private static final String NOT_TEXT = "artefact_not_text";
  private static final String TOO_LARGE = "artefact_too_large";
  private static final String INACCESSIBLE = "content_inaccessible";

  private final MaterialStore store;
  private final Arrangement arrangement;
  private final WorkingPlaces workingPlaces;
  private final Lru<Refs, Snapshot> snapshots = new Lru<>(2);
  private final Lru<String, BlobFacts> blobFacts = new Lru<>(50_000);
  private final Lru<String, List<Artefact>> listings = new Lru<>(2_000);

  public Custody(MaterialStore store, Arrangement arrangement) {
    this.store = store;
    this.arrangement = arrangement;
    this.workingPlaces = new WorkingPlaces(store, arrangement);
  }

  /** Which of {@code ref}, {@code revision} and {@code workspace} a request named; at most one. */
  public record Selector(String ref, String revision, String workspace) {

    public static final Selector CURRENT = new Selector(null, null, null);

    public Selector {
      int named = (ref == null ? 0 : 1) + (revision == null ? 0 : 1) + (workspace == null ? 0 : 1);
      if (named > 1) {
        throw CustodyException.of(Code.SELECTOR_CONFLICT, "name at most one of ref, revision and workspace");
      }
    }
  }

  // ------------------------------------------------------------------------------------------------------------------
  // The index: every undertaking of every branch tip, assembled from content-addressed parts and kept per set of tips
  // ------------------------------------------------------------------------------------------------------------------

  /** What the refs held at one reading. Immutable but for the resolutions, which are derived from it lazily. */
  private static final class Snapshot {
    final List<RefTip> tips;
    final List<String> defaultBranchRefs;
    final Map<String, List<State>> states;
    final List<String> newestFirst;
    final Map<String, Outcome> outcomes = new ConcurrentHashMap<>();
    final Map<String, Boolean> reachable = new ConcurrentHashMap<>();

    Snapshot(Refs refs, Map<String, List<State>> states) {
      this.tips = refs.tips();
      this.defaultBranchRefs = refs.defaultBranchRefs();
      this.states = states;
      this.newestFirst = states.keySet().stream().sorted(Comparator.reverseOrder()).toList();
    }
  }

  private Snapshot snapshot() {
    Refs read = store.refs();
    return snapshots.get(new Refs(read.tips().stream().sorted(CurrentResolver.PREFERENCE).toList(), read.defaultBranchRefs()), this::assemble);
  }

  private Snapshot assemble(Refs refs) {
    Map<String, Map<Located, List<RefTip>>> found = new HashMap<>();
    for (RefTip tip : refs.tips()) {
      Map<String, Located> held;
      try {
        held = arrangement.undertakingsAt(tip.commit());
      } catch (MaterialMissing unreadable) {
        continue; // one branch whose tip cannot be read does not take the others down; it holds nothing we can serve
      }
      held.forEach((id, located) -> found.computeIfAbsent(id, key -> new LinkedHashMap<>()).computeIfAbsent(located, key -> new ArrayList<>()).add(tip));
    }
    Map<String, List<State>> states = new HashMap<>();
    found.forEach((id, byState) -> states.put(id, byState.entrySet().stream().map(entry -> new State(entry.getKey(), List.copyOf(entry.getValue()))).toList()));
    return new Snapshot(refs, states);
  }

  private List<State> statesOf(Snapshot snapshot, String undertakingId) {
    List<State> states = UNDERTAKING_ID.matcher(undertakingId).matches() ? snapshot.states.get(undertakingId) : null;
    if (states == null) {
      throw CustodyException.of(Code.UNDERTAKING_NOT_FOUND, "no branch holds this identity");
    }
    return states;
  }

  private Outcome outcome(Snapshot snapshot, String undertakingId) {
    return snapshot.outcomes.computeIfAbsent(
        undertakingId,
        id ->
            CurrentResolver.resolve(snapshot.states.get(id), snapshot.defaultBranchRefs, (a, b) -> materialAtFork(id, a, b)));
  }

  /** The undertaking's material at the merge base of two commits; a history that cannot be read proves nothing. */
  private Optional<Located> materialAtFork(String undertakingId, String commitA, String commitB) {
    try {
      return store.mergeBase(commitA, commitB).map(base -> arrangement.undertakingsAt(base).get(undertakingId));
    } catch (MaterialMissing unreadable) {
      return Optional.empty();
    }
  }

  // ------------------------------------------------------------------------------------------------------------------
  // Undertakings
  // ------------------------------------------------------------------------------------------------------------------

  public UndertakingPage undertakings(int pageSize, String cursor) {
    if (cursor != null && !UNDERTAKING_ID.matcher(cursor).matches()) {
      throw CustodyException.of(Code.PAGE_CURSOR_INVALID, "the cursor is not one this service issued");
    }
    Snapshot snapshot = snapshot();
    List<UndertakingSummary> items = new ArrayList<>();
    String next = null;
    for (String id : snapshot.newestFirst) {
      if (cursor != null && id.compareTo(cursor) >= 0) {
        continue;
      }
      if (items.size() == pageSize) {
        next = items.get(items.size() - 1).undertakingId();
        break;
      }
      items.add(summary(snapshot, id));
    }
    return new UndertakingPage(items, next);
  }

  public UndertakingDetail undertaking(String undertakingId) {
    Snapshot snapshot = snapshot();
    List<State> states = statesOf(snapshot, undertakingId);
    Outcome outcome = outcome(snapshot, undertakingId);
    List<Holder> holders = new ArrayList<>();
    for (State state : states) {
      for (RefTip holder : state.holders()) {
        holders.add(new Holder(holder.ref(), holder.commit(), state == outcome.current()));
      }
    }
    holders.sort(Comparator.comparing((Holder holder) -> new RefTip(holder.ref(), holder.revision()), CurrentResolver.PREFERENCE));
    return new UndertakingDetail(summary(snapshot, undertakingId), holders);
  }

  private UndertakingSummary summary(Snapshot snapshot, String undertakingId) {
    Outcome outcome = outcome(snapshot, undertakingId);
    // An ambiguous undertaking has no source; its handle is read from the first of its states, in ref order.
    Located shown = outcome.resolved() ? outcome.current().located() : snapshot.states.get(undertakingId).get(0).located();
    Source source = outcome.resolved() ? committed(outcome.ref().commit(), outcome.ref().ref(), outcome.selection()) : null;
    return new UndertakingSummary(
        undertakingId,
        arrangement.name(),
        shown.record().handle(),
        shown.record().title(),
        shown.record().type(),
        shown.record().createdAt(),
        outcome.resolved(),
        source);
  }

  // ------------------------------------------------------------------------------------------------------------------
  // Sources
  // ------------------------------------------------------------------------------------------------------------------

  /** Committed material: the undertaking's state and where it was read from. */
  private record Origin(Located located, Source source) {}

  private Source committed(String commitId, String ref, Selection selection) {
    CommitInfo commit = store.commit(commitId).orElseThrow(() -> CustodyException.of(Code.CONTENT_INACCESSIBLE, "the commit cannot be read"));
    return new Source(MaterialState.COMMITTED, commitId, instant(commit.committedAtEpochSecond()), ref, selection, null);
  }

  private static String instant(long epochSecond) {
    return DateTimeFormatter.ISO_OFFSET_DATE_TIME.format(Instant.ofEpochSecond(epochSecond).atOffset(ZoneOffset.UTC));
  }

  private Origin origin(String undertakingId, Selector selector) {
    Snapshot snapshot = snapshot();
    if (selector.revision() != null) {
      return atRevision(snapshot, undertakingId, selector.revision());
    }
    List<State> states = statesOf(snapshot, undertakingId);
    if (selector.ref() != null) {
      return atRef(states, selector.ref());
    }
    Outcome outcome = outcome(snapshot, undertakingId);
    if (!outcome.resolved()) {
      throw CustodyException.ambiguous(outcome.candidates().stream().map(state -> new Holder(state.holders().get(0).ref(), state.holders().get(0).commit(), false)).toList());
    }
    return new Origin(outcome.current().located(), committed(outcome.ref().commit(), outcome.ref().ref(), outcome.selection()));
  }

  private Origin atRevision(Snapshot snapshot, String undertakingId, String revision) {
    if (!REVISION_ID.matcher(revision).matches()) {
      throw CustodyException.of(Code.REVISION_INVALID, "a revision is a full 40-character commit id");
    }
    Located located = UNDERTAKING_ID.matcher(undertakingId).matches() && store.commit(revision).isPresent() ? reachable(snapshot, revision, undertakingId) : null;
    if (located == null) {
      throw CustodyException.of(Code.REVISION_UNAVAILABLE, "the commit is not in the repository, is not reachable from any branch, or does not hold the undertaking");
    }
    return new Origin(located, committed(revision, null, Selection.REQUESTED));
  }

  private Located reachable(Snapshot snapshot, String revision, String undertakingId) {
    Located located = arrangement.undertakingsAt(revision).get(undertakingId);
    if (located == null) {
      return null;
    }
    // Reachability holds for as long as the tips do, so it is kept with the reading of the refs it was decided from.
    boolean reachable =
        snapshot.reachable.computeIfAbsent(revision, id -> store.reachableFromAny(id, snapshot.tips.stream().map(RefTip::commit).distinct().toList()));
    return reachable ? located : null;
  }

  private Origin atRef(List<State> states, String ref) {
    if (ref.length() > MAX_REF_LENGTH || !(ref.startsWith("refs/heads/") || ref.startsWith("refs/remotes/"))) {
      throw CustodyException.of(Code.REF_INVALID, "a ref is a full name: refs/heads/... or refs/remotes/...");
    }
    for (State state : states) {
      for (RefTip holder : state.holders()) {
        if (holder.ref().equals(ref)) {
          return new Origin(state.located(), committed(holder.commit(), ref, Selection.REQUESTED));
        }
      }
    }
    throw CustodyException.of(Code.REF_NOT_FOUND, "no such ref, or it does not hold the undertaking");
  }

  private Held workspace(String undertakingId, String workspaceId) {
    if (UNDERTAKING_ID.matcher(undertakingId).matches() && WORKSPACE_ID.matcher(workspaceId).matches()) {
      for (Held held : workingPlaces.holding(undertakingId)) {
        if (held.workspaceId().equals(workspaceId)) {
          return held;
        }
      }
    }
    throw CustodyException.of(Code.WORKSPACE_NOT_FOUND, "no such working place, or it does not hold the undertaking");
  }

  private Source working(Held held) {
    Source head = committed(held.place().head(), held.place().branch(), Selection.REQUESTED);
    return new Source(MaterialState.WORKING, head.revision(), head.committedAt(), head.ref(), Selection.REQUESTED, held.workspaceId());
  }

  // ------------------------------------------------------------------------------------------------------------------
  // Artefacts
  // ------------------------------------------------------------------------------------------------------------------

  /** Why a name is not served; empty when it is eligible. */
  private Optional<String> refusal(String artefactId) {
    return Eligibility.refusalByName(artefactId).or(() -> arrangement.withheld(artefactId));
  }

  private boolean eligible(String artefactId) {
    return Eligibility.wellFormed(artefactId) && refusal(artefactId).isEmpty();
  }

  private void requireEligible(String artefactId) {
    if (!Eligibility.wellFormed(artefactId)) {
      throw CustodyException.of(Code.ARTEFACT_INVALID, "not an artefact id a listing issued");
    }
    refusal(artefactId)
        .ifPresent(
            reason -> {
              throw CustodyException.refused(reason);
            });
  }

  /** What is known of a blob without serving it. Keyed by blob id, so it never changes. */
  private record BlobFacts(long size, String contentHash, String unreadableReason) {}

  private BlobFacts facts(String blobId) {
    try {
      return blobFacts.get(
          blobId,
          id -> {
            long size = store.blobSize(id);
            if (size > Eligibility.MAX_BYTES) {
              return new BlobFacts(size, null, TOO_LARGE);
            }
            byte[] bytes = store.blob(id);
            return Eligibility.isText(bytes) ? new BlobFacts(size, Eligibility.sha256(bytes), null) : new BlobFacts(size, null, NOT_TEXT);
          });
    } catch (MaterialMissing missing) {
      return new BlobFacts(0, null, INACCESSIBLE);
    }
  }

  public ArtefactListing artefacts(String undertakingId, Selector selector) {
    if (selector.workspace() != null) {
      Held held = workspace(undertakingId, selector.workspace());
      return new ArtefactListing(undertakingId, working(held), workingArtefacts(held));
    }
    Origin origin = origin(undertakingId, selector);
    String treeId = origin.located().treeId();
    // A listing that could not read one of its blobs is not kept: the object may be supplied later.
    List<Artefact> artefacts = listings.get(treeId, id -> Optional.of(committedArtefacts(id)).filter(Custody::allAccessible).orElse(null));
    return new ArtefactListing(undertakingId, origin.source(), artefacts != null ? artefacts : committedArtefacts(treeId));
  }

  private static boolean allAccessible(List<Artefact> artefacts) {
    return artefacts.stream().noneMatch(artefact -> INACCESSIBLE.equals(artefact.unreadableReason()));
  }

  private List<Artefact> committedArtefacts(String undertakingTreeId) {
    Kinds kinds = arrangement.kindsOf(undertakingTreeId);
    List<Artefact> artefacts = new ArrayList<>();
    for (Entry leaf : store.leaves(undertakingTreeId)) {
      if (leaf.kind() != EntryKind.FILE || !eligible(leaf.name())) {
        continue;
      }
      BlobFacts facts = facts(leaf.id());
      artefacts.add(
          new Artefact(
              leaf.name(), kinds.kindOf(leaf.name()), Eligibility.mediaType(leaf.name()), facts.size(), facts.contentHash(), facts.unreadableReason() == null, facts.unreadableReason(), null));
    }
    return List.copyOf(artefacts);
  }

  private Map<String, Entry> committedLeaves(Held held) {
    Map<String, Entry> leaves = new HashMap<>();
    if (held.committed() != null) {
      store.leaves(held.committed().treeId()).forEach(leaf -> leaves.put(leaf.name(), leaf));
    }
    return leaves;
  }

  /** How a working file differs from the commit its working place has checked out; null when it does not. */
  private static String difference(DiskFile file, Entry committed) {
    if (committed == null) {
      return ADDED;
    }
    // A file that could not be read cannot be shown to equal the committed one.
    return committed.kind() == EntryKind.FILE && committed.id().equals(file.gitBlobId()) ? null : MODIFIED;
  }

  private List<Artefact> workingArtefacts(Held held) {
    Kinds kinds = held.committed() == null ? Kinds.NONE : arrangement.kindsOf(held.committed().treeId());
    Map<String, Entry> committed = committedLeaves(held);
    List<Artefact> artefacts = new ArrayList<>();
    for (DiskFile file : workingPlaces.files(held)) {
      if (!eligible(file.artefactId())) {
        continue;
      }
      artefacts.add(
          new Artefact(
              file.artefactId(),
              kinds.kindOf(file.artefactId()),
              Eligibility.mediaType(file.artefactId()),
              file.size(),
              file.contentHash(),
              file.unreadableReason() == null,
              file.unreadableReason(),
              difference(file, committed.get(file.artefactId()))));
    }
    return artefacts;
  }

  public Content content(String undertakingId, String artefactId, Selector selector) {
    requireEligible(artefactId);
    if (selector.workspace() != null) {
      Held held = workspace(undertakingId, selector.workspace());
      return served(workingPlaces.read(held, artefactId), artefactId, working(held));
    }
    Origin origin = origin(undertakingId, selector);
    Entry entry = heldFile(origin.located(), artefactId);
    try {
      byte[] bytes = store.blobSize(entry.id()) > Eligibility.MAX_BYTES ? null : store.blob(entry.id());
      return served(bytes, artefactId, origin.source());
    } catch (MaterialMissing missing) {
      throw CustodyException.of(Code.CONTENT_INACCESSIBLE, "the repository names the artefact's content and cannot supply it");
    }
  }

  private Entry heldFile(Located located, String artefactId) {
    Entry entry =
        store.entry(located.treeId(), artefactId).orElseThrow(() -> CustodyException.of(Code.ARTEFACT_NOT_FOUND, "the undertaking holds no such artefact at that source"));
    if (entry.kind() != EntryKind.FILE) {
      throw CustodyException.refused(entry.kind() == EntryKind.SYMLINK ? Eligibility.SYMBOLIC_LINK : Eligibility.NOT_A_FILE);
    }
    return entry;
  }

  private static Content served(byte[] bytes, String artefactId, Source source) {
    if (bytes == null) {
      throw CustodyException.of(Code.ARTEFACT_TOO_LARGE, "the artefact is over the read cap of 2 MiB");
    }
    if (!Eligibility.isText(bytes)) {
      throw CustodyException.of(Code.ARTEFACT_NOT_TEXT, "the artefact is not UTF-8 text");
    }
    return new Content(bytes, Eligibility.mediaType(artefactId), Eligibility.sha256(bytes), source);
  }

  // ------------------------------------------------------------------------------------------------------------------
  // Revisions
  // ------------------------------------------------------------------------------------------------------------------

  public RevisionPage revisions(String undertakingId, String artefactId, String ref, int limit, String after) {
    requireEligible(artefactId);
    if (after != null && !REVISION_ID.matcher(after).matches()) {
      throw CustodyException.of(Code.REVISION_INVALID, "after is the next of the previous page: a full commit id");
    }
    Origin origin = origin(undertakingId, new Selector(ref, null, null));
    String path = origin.located().path() + "/" + artefactId;
    Optional<Entry> now = store.entry(origin.located().treeId(), artefactId);
    if (now.isPresent() && now.get().kind() != EntryKind.FILE) {
      throw CustodyException.refused(now.get().kind() == EntryKind.SYMLINK ? Eligibility.SYMBOLIC_LINK : Eligibility.NOT_A_FILE);
    }
    Optional<List<String>> page = store.history(origin.source().revision(), path, after, limit + 1);
    if (page.isEmpty() && store.history(origin.source().revision(), path, null, 1).filter(any -> !any.isEmpty()).isEmpty()) {
      throw CustodyException.of(Code.ARTEFACT_NOT_FOUND, "the undertaking holds no such artefact at that source");
    }
    List<String> commits = page.orElseThrow(() -> CustodyException.of(Code.REVISION_INVALID, "after is not a revision of this artefact at this source"));
    if (commits.isEmpty() && after == null) {
      throw CustodyException.of(Code.ARTEFACT_NOT_FOUND, "the undertaking holds no such artefact at that source");
    }
    boolean more = commits.size() > limit;
    List<Revision> items = commits.subList(0, more ? limit : commits.size()).stream().map(commit -> revision(commit, path)).toList();
    return new RevisionPage(undertakingId, artefactId, origin.source(), items, more ? items.get(items.size() - 1).revision() : null);
  }

  private Revision revision(String commitId, String path) {
    CommitInfo commit = store.commit(commitId).orElseThrow(() -> CustodyException.of(Code.CONTENT_INACCESSIBLE, "the commit cannot be read"));
    Optional<Entry> entry = store.entry(commit.treeId(), path).filter(found -> found.kind() == EntryKind.FILE);
    String change;
    if (entry.isEmpty()) {
      change = DELETED;
    } else {
      boolean inAParent = commit.parents().stream().anyMatch(parent -> store.commit(parent).flatMap(info -> store.entry(info.treeId(), path)).isPresent());
      change = inAParent ? MODIFIED : ADDED;
    }
    BlobFacts facts = entry.map(found -> facts(found.id())).orElse(null);
    return new Revision(
        commitId,
        instant(commit.committedAtEpochSecond()),
        commit.authoredAtEpochSecond() == null ? null : instant(commit.authoredAtEpochSecond()),
        commit.author(),
        commit.summary(),
        change,
        facts == null ? null : facts.contentHash(),
        facts == null ? null : Long.valueOf(facts.size()));
  }

  // ------------------------------------------------------------------------------------------------------------------
  // Working places
  // ------------------------------------------------------------------------------------------------------------------

  public WorkspaceListing workspaces(String undertakingId) {
    statesOfOrOnDisk(undertakingId);
    List<Workspace> workspaces = new ArrayList<>();
    for (Held held : workingPlaces.holding(undertakingId)) {
      Map<String, Entry> committed = committedLeaves(held);
      List<Draft> drafts = new ArrayList<>();
      for (DiskFile file : workingPlaces.files(held)) {
        Entry before = committed.remove(file.artefactId());
        if (!eligible(file.artefactId())) {
          continue;
        }
        String change = difference(file, before);
        if (change != null) {
          drafts.add(new Draft(file.artefactId(), change, instant(file.modifiedAtEpochMilli() / 1000)));
        }
      }
      committed.values().stream()
          .filter(gone -> gone.kind() == EntryKind.FILE && eligible(gone.name()))
          .forEach(gone -> drafts.add(new Draft(gone.name(), DELETED, null)));
      drafts.sort(Comparator.comparing(Draft::artefactId));
      workspaces.add(new Workspace(held.workspaceId(), held.place().branch(), held.place().head(), drafts));
    }
    return new WorkspaceListing(undertakingId, workspaces);
  }

  /** An undertaking no branch holds may still be a draft in a working place; only one that is nowhere is not found. */
  private void statesOfOrOnDisk(String undertakingId) {
    if (!UNDERTAKING_ID.matcher(undertakingId).matches() || (!snapshot().states.containsKey(undertakingId) && workingPlaces.holding(undertakingId).isEmpty())) {
      throw CustodyException.of(Code.UNDERTAKING_NOT_FOUND, "no branch holds this identity");
    }
  }
}
