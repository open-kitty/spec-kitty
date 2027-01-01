package org.openkitty.custody.application;

import org.openkitty.custody.application.port.out.Arrangement;
import org.openkitty.custody.domain.CurrentResolver;
import org.openkitty.custody.domain.CustodyException;
import org.openkitty.custody.domain.Eligibility;

import java.time.Instant;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.stream.Collectors;
import java.util.function.Supplier;
import java.util.regex.Pattern;
import java.util.stream.Stream;
import org.openkitty.custody.application.port.out.Arrangement.Declared;
import org.openkitty.custody.application.port.out.Arrangement.Definition;
import org.openkitty.custody.application.port.out.Arrangement.Kinds;
import org.openkitty.custody.application.port.in.UndertakingCustody;
import org.openkitty.custody.application.port.out.WorkingTrees;
import org.openkitty.custody.application.port.out.WorkingTrees.DiskFile;
import org.openkitty.custody.application.port.out.WorkingTrees.Held;
import org.openkitty.custody.domain.CurrentResolver.Ambiguous;
import org.openkitty.custody.domain.CurrentResolver.EvidenceUnreadable;
import org.openkitty.custody.domain.CurrentResolver.Outcome;
import org.openkitty.custody.domain.CurrentResolver.Resolved;
import org.openkitty.custody.domain.Located;
import org.openkitty.custody.domain.Model.Change;
import org.openkitty.custody.domain.Model.Unreadable;
import org.openkitty.custody.domain.RefTip;
import java.util.Objects;
import org.openkitty.custody.domain.CurrentResolver.Standing;
import org.openkitty.custody.domain.CurrentResolver.State;
import org.openkitty.custody.domain.CustodyException.Code;
import org.openkitty.custody.domain.Model.Artefact;
import org.openkitty.custody.domain.Model.ArtefactListing;
import org.openkitty.custody.domain.Model.Content;
import org.openkitty.custody.domain.Model.DefinitionRecord;
import org.openkitty.custody.domain.Model.Draft;
import org.openkitty.custody.domain.Model.Expectation;
import org.openkitty.custody.domain.Model.ExpectationListing;
import org.openkitty.custody.domain.HandleLadder;
import org.openkitty.custody.domain.Model.HandleAsked;
import org.openkitty.custody.domain.Model.Holder;
import org.openkitty.custody.domain.Model.MaterialState;
import org.openkitty.custody.domain.Model.Revision;
import org.openkitty.custody.domain.Model.RevisionPage;
import org.openkitty.custody.domain.Model.Selection;
import org.openkitty.custody.domain.Model.Source;
import org.openkitty.custody.domain.Model.UndertakingDetail;
import org.openkitty.custody.domain.Model.UndertakingPage;
import org.openkitty.custody.domain.Model.UndertakingSummary;
import org.openkitty.custody.domain.Model.Workspace;
import org.openkitty.custody.domain.Model.WorkspaceListing;
import org.openkitty.custody.application.port.out.MaterialStore;
import org.openkitty.custody.application.port.out.MaterialStore.CommitInfo;
import org.openkitty.custody.application.port.out.MaterialStore.Entry;
import org.openkitty.custody.application.port.out.MaterialStore.EntryKind;
import org.openkitty.custody.application.port.out.MaterialStore.MaterialMissing;
import org.openkitty.custody.application.port.out.MaterialStore.Refs;

/**
 * Read-only undertaking custody: which undertakings the store holds, which artefacts each holds, what an artefact says now
 * or at a revision, and which revisions it has. Refs are read again on every request; only data keyed by an object id is
 * kept between requests (D10).
 */
public final class Custody implements UndertakingCustody {

  private static final Pattern UNDERTAKING_ID = Pattern.compile("^[0-9A-HJKMNP-TV-Z]{26}$");
  private static final Pattern REVISION_ID = Pattern.compile("^[0-9a-f]{40}$");
  private static final Pattern WORKSPACE_ID = Pattern.compile("^[0-9a-f]{16}$");
  private static final int MAX_REF_LENGTH = 255;

  private final MaterialStore store;
  private final Arrangement arrangement;
  private final WorkingTrees workingPlaces;
  private final Lru<Refs, Snapshot> snapshots = new Lru<>(2);
  private final Lru<String, BlobFacts> blobFacts = new Lru<>(50_000);
  private final Lru<String, List<Artefact>> listings = new Lru<>(2_000);
  private final Lru<String, Expected> expected = new Lru<>(2_000);

  public Custody(MaterialStore store, Arrangement arrangement, WorkingTrees workingTrees) {
    this.store = Objects.requireNonNull(store, "store");
    this.arrangement = Objects.requireNonNull(arrangement, "arrangement");
    this.workingPlaces = Objects.requireNonNull(workingTrees, "workingTrees");
  }

  // ------------------------------------------------------------------------------------------------------------------
  // The index: every undertaking of every branch tip, assembled from content-addressed parts and kept per set of tips
  // ------------------------------------------------------------------------------------------------------------------

  /** What the refs held at one reading. Immutable but for the resolutions, which are derived from it lazily. */
  private static final class Snapshot {
    final List<RefTip> tips;
    final Standing standing;
    final Map<String, List<State>> states;
    final List<String> newestFirst;
    /** The refs whose tip cannot be read: what they hold is not known, which is not that they hold nothing. */
    final Set<String> unreadable;
    /** By identity, the refs whose commit holds it in more than one directory. */
    final Map<String, Set<String>> contested;
    /** By ref, the directories whose record is there and cannot be understood. */
    final Map<String, Set<String>> unidentified;
    final Map<String, Outcome> outcomes = new ConcurrentHashMap<>();
    final Map<String, Boolean> reachable = new ConcurrentHashMap<>();

    Snapshot(Refs refs, Map<String, List<State>> states, Set<String> unreadable, Map<String, Set<String>> contested, Map<String, Set<String>> unidentified) {
      this.tips = refs.tips();
      this.standing = new Standing(refs.defaultBranchRefs(), refs.defaultRemote());
      this.states = states;
      this.unreadable = unreadable;
      this.contested = contested;
      this.unidentified = unidentified;
      this.newestFirst = states.keySet().stream().sorted(Comparator.reverseOrder()).toList();
    }

    /**
     * By identity, every name a readable branch tip gives the undertaking: the handle its record names and the name of the
     * directory that holds it. The two differ when a directory was renamed or numbered without its record; Core's resolver
     * reads the directory's name, so both answer. Read from what the index already holds.
     */
    Map<String, Set<String>> names() {
      Map<String, Set<String>> names = new HashMap<>();
      states.forEach(
          (id, held) ->
              names.put(
                  id,
                  held.stream()
                      .flatMap(state -> Stream.of(state.located().record().handle(), directoryName(state.located().path())))
                      .collect(Collectors.toSet())));
      return names;
    }

    private static String directoryName(String path) {
      return path.substring(path.lastIndexOf('/') + 1);
    }

    boolean contested(String undertakingId, String ref) {
      return contested.getOrDefault(undertakingId, Set.of()).contains(ref);
    }

    /** The refs that have something of the undertaking, and what it is cannot be told. */
    Set<String> doubtful(String undertakingId) {
      Set<String> doubtful = new HashSet<>(contested.getOrDefault(undertakingId, Set.of()));
      unidentified.forEach(
          (ref, directories) -> {
            if (mayHold(undertakingId, directories)) {
              doubtful.add(ref);
            }
          });
      return doubtful;
    }

    /** Whether a ref that is no known holder could hold the undertaking all the same. */
    boolean cannotTell(String undertakingId, String ref) {
      return unreadable.contains(ref) || doubtful(undertakingId).contains(ref) || (!states.containsKey(undertakingId) && unidentified.containsKey(ref));
    }

    /** Whether one of the directories, whose records say nothing, is where some branch holds the undertaking. */
    boolean mayHold(String undertakingId, Set<String> directories) {
      return !directories.isEmpty() && states.getOrDefault(undertakingId, List.of()).stream().anyMatch(state -> directories.contains(state.located().path()));
    }

    /** The refs that were not read in full, in the order refs are named in. */
    List<String> incomplete() {
      return Stream.concat(unreadable.stream(), unidentified.keySet().stream())
          .distinct()
          .sorted(Comparator.comparing(ref -> new RefTip(ref, ""), CurrentResolver.PREFERENCE))
          .toList();
    }

    boolean defaultBranchIncomplete() {
      return standing.defaultBranchRefs().stream().anyMatch(ref -> unreadable.contains(ref) || unidentified.containsKey(ref));
    }
  }

  private Snapshot snapshot() {
    Refs read = store.refs();
    Refs refs = new Refs(read.tips().stream().sorted(CurrentResolver.PREFERENCE).toList(), read.defaultBranchRefs(), read.defaultRemote(), read.unreadable(), read.historyExtent());
    return snapshots
        .peek(refs)
        .orElseGet(
            () -> {
              Snapshot assembled = assemble(refs);
              // One with a tip that cannot be read is not kept: the object may be supplied later, and the refs do not change then.
              if (assembled.unreadable.size() == refs.unreadable().size()) {
                snapshots.put(refs, assembled);
              }
              return assembled;
            });
  }

  private Snapshot assemble(Refs refs) {
    Map<String, Map<Located, List<RefTip>>> found = new HashMap<>();
    Set<String> unreadable = new HashSet<>(refs.unreadable());
    Map<String, Set<String>> contested = new HashMap<>();
    Map<String, Set<String>> unidentified = new HashMap<>();
    for (RefTip tip : refs.tips()) {
      Map<String, Located> held;
      try {
        held = arrangement.undertakingsAt(tip.commit());
        arrangement.contestedAt(tip.commit()).forEach(id -> contested.computeIfAbsent(id, key -> new HashSet<>()).add(tip.ref()));
        Set<String> directories = arrangement.unidentifiedAt(tip.commit());
        if (!directories.isEmpty()) {
          unidentified.put(tip.ref(), directories);
        }
      } catch (MaterialMissing missing) {
        unreadable.add(tip.ref()); // it does not take the others down, but where it counts it is not passed over either
        continue;
      }
      held.forEach((id, located) -> found.computeIfAbsent(id, key -> new LinkedHashMap<>()).computeIfAbsent(located, key -> new ArrayList<>()).add(tip));
    }
    Map<String, List<State>> states = new HashMap<>();
    found.forEach((id, byState) -> states.put(id, byState.entrySet().stream().map(entry -> new State(entry.getKey(), List.copyOf(entry.getValue()))).toList()));
    return new Snapshot(refs, states, unreadable, contested, unidentified);
  }

  private List<State> statesOf(Snapshot snapshot, String undertakingId) {
    return Optional.ofNullable(snapshot.states.get(undertakingId))
        .filter(held -> UNDERTAKING_ID.matcher(undertakingId).matches())
        .orElseThrow(() -> notHeld(snapshot, undertakingId));
  }

  /** No branch that could be read holds the identity: it is not there, unless the default branch could not be read in full. */
  private static CustodyException notHeld(Snapshot snapshot, String undertakingId) {
    return UNDERTAKING_ID.matcher(undertakingId).matches() && snapshot.defaultBranchIncomplete()
        ? CustodyException.of(Code.CONTENT_INACCESSIBLE, "the default branch cannot be read in full, and no other branch holds this identity")
        : CustodyException.of(Code.UNDERTAKING_NOT_FOUND, "no branch that can be read holds this identity");
  }

  private Outcome outcome(Snapshot snapshot, String undertakingId) {
    Outcome known = snapshot.outcomes.get(undertakingId);
    if (known != null) {
      return known;
    }
    boolean[] evidenceMissing = {false};
    Outcome outcome =
        CurrentResolver.resolve(
            snapshot.states.get(undertakingId),
            snapshot.unreadable,
            snapshot.doubtful(undertakingId),
            snapshot.standing,
            (a, b) -> evidence(evidenceMissing, () -> materialAtForks(snapshot, undertakingId, a, b)),
            (tip, state) -> evidence(evidenceMissing, () -> store.heldInHistory(tip, state.path(), state.treeId())));
    if (!evidenceMissing[0]) {
      snapshot.outcomes.put(undertakingId, outcome); // otherwise the missing object may be supplied later
    }
    return outcome;
  }

  /** What the store proves; a history it cannot read is told to the rule as unknown, never as "no". */
  private static <T> T evidence(boolean[] missing, Supplier<T> proof) {
    try {
      return proof.get();
    } catch (MaterialMissing unreadable) {
      missing[0] = true;
      throw new EvidenceUnreadable(unreadable);
    }
  }

  /** The undertaking's material at every merge base of two commits. */
  private List<Optional<Located>> materialAtForks(Snapshot snapshot, String undertakingId, String commitA, String commitB) {
    List<Optional<Located>> atForks = new ArrayList<>();
    for (String base : store.mergeBases(commitA, commitB)) {
      if (arrangement.contestedAt(base).contains(undertakingId) || snapshot.mayHold(undertakingId, arrangement.unidentifiedAt(base))) {
        throw new EvidenceUnreadable(null); // it holds the identity twice, or a record that says nothing: what it held cannot be told
      }
      atForks.add(Optional.ofNullable(arrangement.undertakingsAt(base).get(undertakingId)));
    }
    return atForks;
  }

  // ------------------------------------------------------------------------------------------------------------------
  // Undertakings
  // ------------------------------------------------------------------------------------------------------------------

  @Override
  public boolean workingDrafts() {
    return workingPlaces.enabled();
  }

  @Override
  public UndertakingPage undertakings(int pageSize, Optional<String> cursor, Optional<String> handle) {
    if (cursor.filter(given -> !UNDERTAKING_ID.matcher(given).matches()).isPresent()) {
      throw CustodyException.of(Code.PAGE_CURSOR_INVALID, "the cursor is not one this service issued");
    }
    Snapshot snapshot = snapshot();
    Optional<HandleLadder.Answer> named = handle.map(given -> HandleLadder.ask(given, snapshot.names()));
    List<String> listed = named.map(HandleLadder.Answer::identities).orElse(snapshot.newestFirst);
    List<UndertakingSummary> items = new ArrayList<>();
    Optional<String> next = Optional.empty();
    for (String id : listed) {
      if (cursor.filter(given -> id.compareTo(given) >= 0).isPresent()) {
        continue;
      }
      if (items.size() == pageSize) {
        next = Optional.of(items.get(items.size() - 1).undertakingId());
        break;
      }
      items.add(summary(snapshot, id));
    }
    return new UndertakingPage(items, next, snapshot.incomplete(), handle.map(given -> new HandleAsked(given, named.orElseThrow().level())));
  }

  @Override
  public UndertakingDetail undertaking(String undertakingId) {
    Snapshot snapshot = snapshot();
    List<State> states = statesOf(snapshot, undertakingId);
    Outcome outcome = outcome(snapshot, undertakingId);
    List<Holder> holders = new ArrayList<>();
    for (State state : states) {
      for (RefTip holder : state.holders()) {
        holders.add(new Holder(holder.ref(), holder.commit(), outcome instanceof Resolved resolved && state == resolved.current(), !snapshot.contested(undertakingId, holder.ref())));
      }
    }
    holders.sort(Comparator.comparing((Holder holder) -> new RefTip(holder.ref(), holder.revision()), CurrentResolver.PREFERENCE));
    return new UndertakingDetail(summary(snapshot, undertakingId), holders);
  }

  private UndertakingSummary summary(Snapshot snapshot, String undertakingId) {
    Outcome outcome = outcome(snapshot, undertakingId);
    // An ambiguous undertaking has no source; its handle is read from the first of its states, in ref order.
    Located shown;
    Optional<Source> source;
    switch (outcome) {
      case Resolved resolved -> {
        shown = resolved.current().located();
        source = Optional.of(committed(resolved.ref().commit(), Optional.of(resolved.ref().ref()), resolved.selection()));
      }
      case Ambiguous ambiguous -> {
        shown = ambiguous.candidates().get(0).located();
        source = Optional.empty();
      }
    }
    return new UndertakingSummary(
        undertakingId, arrangement.name(), shown.record().handle(), shown.record().title(), shown.record().type(), shown.record().createdAt(), source);
  }

  // ------------------------------------------------------------------------------------------------------------------
  // Sources
  // ------------------------------------------------------------------------------------------------------------------

  /** Committed material: the undertaking's state and where it was read from. */
  private record Origin(Located located, Source source) {}

  private Source committed(String commitId, Optional<String> ref, Selection selection) {
    CommitInfo commit = store.commit(commitId).orElseThrow(() -> CustodyException.of(Code.CONTENT_INACCESSIBLE, "the commit cannot be read"));
    return new Source(MaterialState.COMMITTED, commitId, instant(commit.committedAtEpochSecond()), ref, selection, Optional.empty());
  }

  private static String instant(long epochSecond) {
    return DateTimeFormatter.ISO_OFFSET_DATE_TIME.format(Instant.ofEpochSecond(epochSecond).atOffset(ZoneOffset.UTC));
  }

  private Origin origin(String undertakingId, Selector selector) {
    Snapshot snapshot = snapshot();
    if (selector.revision().isPresent()) {
      return atRevision(snapshot, undertakingId, selector.revision().get());
    }
    if (selector.ref().isPresent()) {
      return atRef(snapshot, undertakingId, selector.ref().get());
    }
    statesOf(snapshot, undertakingId);
    return switch (outcome(snapshot, undertakingId)) {
      case Resolved resolved ->
          new Origin(resolved.current().located(), committed(resolved.ref().commit(), Optional.of(resolved.ref().ref()), resolved.selection()));
      case Ambiguous ambiguous ->
          throw CustodyException.ambiguous(
              undertakingId,
              ambiguous.candidates().stream()
                  // A branch that holds the identity twice would refuse in turn: no way on.
                  .map(state -> new State(state.located(), state.holders().stream().filter(holder -> !snapshot.contested(undertakingId, holder.ref())).toList()))
                  .filter(state -> !state.holders().isEmpty())
                  .map(state -> CurrentResolver.reported(state, snapshot.standing))
                  .map(named -> new Holder(named.ref(), named.commit(), false, true))
                  .toList());
    };
  }

  private Origin atRevision(Snapshot snapshot, String undertakingId, String revision) {
    if (!REVISION_ID.matcher(revision).matches()) {
      throw CustodyException.of(Code.REVISION_INVALID, "a revision is a full 40-character commit id");
    }
    if (snapshot.tips.stream().anyMatch(tip -> tip.commit().equals(revision) && snapshot.unreadable.contains(tip.ref()))) {
      throw CustodyException.of(Code.CONTENT_INACCESSIBLE, "a branch names that commit and it cannot be read");
    }
    Optional<Located> located =
        UNDERTAKING_ID.matcher(undertakingId).matches() && store.commit(revision).isPresent() ? reachable(snapshot, revision, undertakingId) : Optional.empty();
    if (located.isPresent() && arrangement.contestedAt(revision).contains(undertakingId)) {
      throw CustodyException.ambiguous(undertakingId, List.of());
    }
    return new Origin(
        located.orElseThrow(
            () -> CustodyException.of(Code.REVISION_UNAVAILABLE, "the commit is not in the repository, is not reachable from any branch, or does not hold the undertaking")),
        committed(revision, Optional.empty(), Selection.REQUESTED));
  }

  private Optional<Located> reachable(Snapshot snapshot, String revision, String undertakingId) {
    Optional<Located> located = Optional.ofNullable(arrangement.undertakingsAt(revision).get(undertakingId));
    if (located.isEmpty()) {
      if (snapshot.mayHold(undertakingId, arrangement.unidentifiedAt(revision))) {
        throw CustodyException.of(Code.CONTENT_INACCESSIBLE, "that commit's record of the undertaking cannot be read");
      }
      return located;
    }
    // Reachability holds for as long as the tips do, so it is kept with the reading of the refs it was decided from.
    boolean reachable =
        snapshot.reachable.computeIfAbsent(revision, id -> store.reachableFromAny(id, snapshot.tips.stream().map(RefTip::commit).distinct().toList()));
    return reachable ? located : Optional.empty();
  }

  private Origin atRef(Snapshot snapshot, String undertakingId, String ref) {
    if (ref.length() > MAX_REF_LENGTH || !(ref.startsWith("refs/heads/") || ref.startsWith("refs/remotes/"))) {
      throw CustodyException.of(Code.REF_INVALID, "a ref is a full name: refs/heads/... or refs/remotes/...");
    }
    if (snapshot.contested(undertakingId, ref)) {
      throw CustodyException.ambiguous(undertakingId, List.of());
    }
    for (State state : snapshot.states.getOrDefault(undertakingId, List.of())) {
      for (RefTip holder : state.holders()) {
        if (holder.ref().equals(ref)) {
          return new Origin(state.located(), committed(holder.commit(), Optional.of(ref), Selection.REQUESTED));
        }
      }
    }
    if (UNDERTAKING_ID.matcher(undertakingId).matches() && snapshot.cannotTell(undertakingId, ref)) {
      throw CustodyException.of(Code.CONTENT_INACCESSIBLE, "the branch cannot be read, or its record of the undertaking cannot");
    }
    statesOf(snapshot, undertakingId);
    throw CustodyException.of(Code.REF_NOT_FOUND, "no such ref, or it does not hold the undertaking");
  }

  private void requireWorkingDrafts() {
    if (!workingPlaces.enabled()) {
      throw WorkingTrees.disabled();
    }
  }

  private Held workspace(String undertakingId, String workspaceId) {
    requireWorkingDrafts();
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
    // A working place is held only when it has a commit checked out.
    Source head = committed(held.place().head().orElseThrow(), held.place().branch(), Selection.REQUESTED);
    return new Source(MaterialState.WORKING, head.revision(), head.committedAt(), head.ref(), Selection.REQUESTED, Optional.of(held.workspaceId()));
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
  private record BlobFacts(long size, Optional<String> contentHash, Optional<Unreadable> unreadable) {}

  private BlobFacts facts(String blobId) {
    try {
      return blobFacts.get(
          blobId,
          id -> {
            long size = store.blobSize(id);
            if (size > Eligibility.MAX_BYTES) {
              return new BlobFacts(size, Optional.empty(), Optional.of(Unreadable.TOO_LARGE));
            }
            byte[] bytes = store.blob(id);
            return Eligibility.isText(bytes)
                ? new BlobFacts(size, Optional.of(Eligibility.sha256(bytes)), Optional.empty())
                : new BlobFacts(size, Optional.empty(), Optional.of(Unreadable.NOT_TEXT));
          });
    } catch (MaterialMissing missing) {
      return new BlobFacts(0, Optional.empty(), Optional.of(Unreadable.INACCESSIBLE));
    }
  }

  @Override
  public ArtefactListing artefacts(String undertakingId, Selector selector) {
    if (selector.workspace().isPresent()) {
      Held held = workspace(undertakingId, selector.workspace().get());
      return new ArtefactListing(undertakingId, working(held), workingArtefacts(held));
    }
    Origin origin = origin(undertakingId, selector);
    String treeId = origin.located().treeId();
    // A listing that could not read one of its blobs is not kept: the object may be supplied later.
    List<Artefact> artefacts = listings.peek(treeId).orElseGet(() -> committedArtefacts(treeId));
    if (allAccessible(artefacts)) {
      listings.put(treeId, artefacts);
    }
    return new ArtefactListing(undertakingId, origin.source(), artefacts);
  }

  private static boolean allAccessible(List<Artefact> artefacts) {
    return artefacts.stream().noneMatch(artefact -> artefact.unreadable().filter(Unreadable.INACCESSIBLE::equals).isPresent());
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
              leaf.name(), kinds.kindOf(leaf.name()), Eligibility.mediaType(leaf.name()), facts.size(), facts.contentHash(), facts.unreadable(), Optional.empty()));
    }
    return List.copyOf(artefacts);
  }

  private Map<String, Entry> committedLeaves(Held held) {
    Map<String, Entry> leaves = new HashMap<>();
    held.committed().ifPresent(committed -> store.leaves(committed.treeId()).forEach(leaf -> leaves.put(leaf.name(), leaf)));
    return leaves;
  }

  /** How a working file differs from the commit its working place has checked out; empty when it does not. */
  private Optional<Change> difference(DiskFile file, Optional<Entry> committed) {
    if (committed.isEmpty()) {
      return Optional.of(Change.ADDED);
    }
    if (committed.get().kind() != EntryKind.FILE) {
      return Optional.of(Change.MODIFIED);
    }
    boolean same =
        file.unreadable().filter(Unreadable.TOO_LARGE::equals).isPresent()
            // A file over the cap is not read, so not compared: with the size of the committed one it is taken as unchanged.
            ? store.blobSize(committed.get().id()) == file.size()
            // A file that could not be read cannot be shown to equal the committed one.
            : file.gitBlobId().filter(committed.get().id()::equals).isPresent();
    return same ? Optional.empty() : Optional.of(Change.MODIFIED);
  }

  private List<Artefact> workingArtefacts(Held held) {
    Kinds kinds = held.committed().map(located -> arrangement.kindsOf(located.treeId())).orElse(Kinds.NONE);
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
              file.unreadable(),
              difference(file, Optional.ofNullable(committed.get(file.artefactId())))));
    }
    return artefacts;
  }

  @Override
  public Content content(String undertakingId, String artefactId, Selector selector) {
    if (selector.workspace().isPresent()) {
      requireWorkingDrafts();
    }
    requireEligible(artefactId);
    if (selector.workspace().isPresent()) {
      Held held = workspace(undertakingId, selector.workspace().get());
      return served(workingPlaces.read(held, artefactId), undertakingId, artefactId, working(held));
    }
    Origin origin = origin(undertakingId, selector);
    Entry entry = heldFile(origin.located(), artefactId);
    try {
      Optional<byte[]> bytes = store.blobSize(entry.id()) > Eligibility.MAX_BYTES ? Optional.empty() : Optional.of(store.blob(entry.id()));
      return served(bytes, undertakingId, artefactId, origin.source());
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

  private static Content served(Optional<byte[]> underCap, String undertakingId, String artefactId, Source source) {
    byte[] bytes = underCap.orElseThrow(() -> CustodyException.of(Code.ARTEFACT_TOO_LARGE, "the artefact is over the read cap of 2 MiB"));
    if (!Eligibility.isText(bytes)) {
      throw CustodyException.of(Code.ARTEFACT_NOT_TEXT, "the artefact is not UTF-8 text");
    }
    return new Content(undertakingId, artefactId, bytes, Eligibility.mediaType(artefactId), Eligibility.sha256(bytes), source);
  }

  // ------------------------------------------------------------------------------------------------------------------
  // Expectations
  // ------------------------------------------------------------------------------------------------------------------

  /** What one undertaking tree's own recorded definition expects of it. Keyed by tree id, so it never changes. */
  private record Expected(Optional<DefinitionRecord> definition, List<Expectation> expectations) {
    static final Expected NOTHING = new Expected(Optional.empty(), List.of());
  }

  @Override
  public ExpectationListing expectations(String undertakingId, Selector selector) {
    if (selector.workspace().isPresent()) {
      throw workingPlaces.enabled() ? CustodyException.of(Code.SELECTOR_CONFLICT, "expectations are read from committed material; a workspace has none") : WorkingTrees.disabled();
    }
    Origin origin = origin(undertakingId, selector);
    Expected answer = expected.get(origin.located().treeId(), this::expectedOf);
    return new ExpectationListing(undertakingId, arrangement.name(), origin.source(), answer.definition(), answer.expectations());
  }

  private Expected expectedOf(String undertakingTreeId) {
    Optional<Definition> recorded = arrangement.definitionOf(undertakingTreeId);
    if (recorded.isEmpty()) {
      return Expected.NOTHING; // never another definition in its place: running work continues under the one it recorded
    }
    Definition definition = recorded.get();
    Map<String, String> files = new HashMap<>(); // artefact id to blob id
    for (Entry leaf : store.leaves(undertakingTreeId)) {
      if (leaf.kind() == EntryKind.FILE && eligible(leaf.name())) {
        files.put(leaf.name(), leaf.id());
      }
    }
    List<String> byId = files.keySet().stream().sorted().toList();
    List<Expectation> expectations = new ArrayList<>();
    for (Declared declared : definition.declared()) {
      List<String> held = byId.stream().filter(declared.matcher()::matches).limit(Expectation.MAX_HELD + 1L).toList();
      boolean truncated = held.size() > Expectation.MAX_HELD;
      expectations.add(
          new Expectation(
              declared.key(),
              declared.category(),
              declared.pathPattern(),
              declared.blocking(),
              declared.step(),
              declared.direction(),
              declared.template().filter(template -> files.containsKey(template) && servable(files.get(template))),
              truncated ? held.subList(0, Expectation.MAX_HELD) : held,
              truncated));
    }
    return new Expected(Optional.of(new DefinitionRecord(definition.id(), definition.artefactId(), files.containsKey(definition.artefactId()), definition.provenance())), expectations);
  }

  /** Whether the content is of a kind the content route serves. One that cannot be read now is no fact about the file. */
  private boolean servable(String blobId) {
    return facts(blobId).unreadable().filter(reason -> reason != Unreadable.INACCESSIBLE).isEmpty();
  }

  // ------------------------------------------------------------------------------------------------------------------
  // Revisions
  // ------------------------------------------------------------------------------------------------------------------

  @Override
  public RevisionPage revisions(String undertakingId, String artefactId, Selector selector, int limit, Optional<String> after) {
    if (selector.workspace().isPresent()) {
      throw workingPlaces.enabled() ? CustodyException.of(Code.SELECTOR_CONFLICT, "a workspace has no revisions") : WorkingTrees.disabled();
    }
    requireEligible(artefactId);
    if (after.filter(given -> !REVISION_ID.matcher(given).matches()).isPresent()) {
      throw CustodyException.of(Code.REVISION_INVALID, "after is the next of the previous page: a full commit id");
    }
    Origin origin = origin(undertakingId, selector);
    String path = origin.located().path() + "/" + artefactId;
    Optional<Entry> now = store.entry(origin.located().treeId(), artefactId);
    if (now.isPresent() && now.get().kind() != EntryKind.FILE) {
      throw CustodyException.refused(now.get().kind() == EntryKind.SYMLINK ? Eligibility.SYMBOLIC_LINK : Eligibility.NOT_A_FILE);
    }
    Optional<List<String>> page = store.history(origin.source().revision(), path, after, limit + 1);
    if (page.isEmpty() && store.history(origin.source().revision(), path, Optional.empty(), 1).filter(any -> !any.isEmpty()).isEmpty()) {
      throw CustodyException.of(Code.ARTEFACT_NOT_FOUND, "the undertaking holds no such artefact at that source");
    }
    List<String> commits = page.orElseThrow(() -> CustodyException.of(Code.REVISION_INVALID, "after is not a revision of this artefact at this source"));
    if (commits.isEmpty() && after.isEmpty()) {
      throw CustodyException.of(Code.ARTEFACT_NOT_FOUND, "the undertaking holds no such artefact at that source");
    }
    boolean more = commits.size() > limit;
    List<Revision> items = commits.subList(0, more ? limit : commits.size()).stream().map(commit -> revision(commit, path, held(undertakingId, commit, origin.located().path()))).toList();
    return new RevisionPage(undertakingId, artefactId, origin.source(), items, more ? Optional.of(items.get(items.size() - 1).revision()) : Optional.empty());
  }

  /** Whether a commit holds the undertaking in that directory, and in no other. */
  private boolean held(String undertakingId, String commitId, String directory) {
    try {
      Located then = arrangement.undertakingsAt(commitId).get(undertakingId);
      return then != null && then.path().equals(directory) && !arrangement.contestedAt(commitId).contains(undertakingId);
    } catch (MaterialMissing unreadable) {
      return false;
    }
  }

  private Revision revision(String commitId, String path, boolean held) {
    CommitInfo commit = store.commit(commitId).orElseThrow(() -> CustodyException.of(Code.CONTENT_INACCESSIBLE, "the commit cannot be read"));
    Optional<Entry> entry = store.entry(commit.treeId(), path).filter(found -> found.kind() == EntryKind.FILE);
    Change change;
    if (entry.isEmpty()) {
      change = Change.DELETED;
    } else {
      boolean inAParent = commit.parents().stream().anyMatch(parent -> store.commit(parent).flatMap(info -> store.entry(info.treeId(), path)).isPresent());
      change = inAParent ? Change.MODIFIED : Change.ADDED;
    }
    Optional<BlobFacts> facts = entry.map(found -> facts(found.id()));
    return new Revision(
        commitId,
        instant(commit.committedAtEpochSecond()),
        commit.authoredAtEpochSecond().map(Custody::instant),
        commit.author(),
        commit.summary(),
        change,
        facts.flatMap(BlobFacts::contentHash),
        facts.map(BlobFacts::size),
        held);
  }

  // ------------------------------------------------------------------------------------------------------------------
  // Working places
  // ------------------------------------------------------------------------------------------------------------------

  @Override
  public WorkspaceListing workspaces(String undertakingId) {
    requireWorkingDrafts();
    statesOfOrOnDisk(undertakingId);
    List<Workspace> workspaces = new ArrayList<>();
    for (Held held : workingPlaces.holding(undertakingId)) {
      Map<String, Entry> committed = committedLeaves(held);
      List<Draft> drafts = new ArrayList<>();
      for (DiskFile file : workingPlaces.files(held)) {
        Optional<Entry> before = Optional.ofNullable(committed.remove(file.artefactId()));
        if (!eligible(file.artefactId())) {
          continue;
        }
        difference(file, before).ifPresent(change -> drafts.add(new Draft(file.artefactId(), change, Optional.of(instant(file.modifiedAtEpochMilli() / 1000)))));
      }
      committed.values().stream()
          .filter(gone -> gone.kind() == EntryKind.FILE && eligible(gone.name()))
          .forEach(gone -> drafts.add(new Draft(gone.name(), Change.DELETED, Optional.empty())));
      drafts.sort(Comparator.comparing(Draft::artefactId));
      workspaces.add(new Workspace(held.workspaceId(), held.place().branch(), held.place().head().orElseThrow(), drafts));
    }
    return new WorkspaceListing(undertakingId, workspaces, snapshot().states.containsKey(undertakingId));
  }

  /** An undertaking no branch holds may still be a draft in a working place; only one that is nowhere is not found. */
  private void statesOfOrOnDisk(String undertakingId) {
    Snapshot snapshot = snapshot();
    if (!UNDERTAKING_ID.matcher(undertakingId).matches() || (!snapshot.states.containsKey(undertakingId) && workingPlaces.holding(undertakingId).isEmpty())) {
      throw notHeld(snapshot, undertakingId);
    }
  }
}
