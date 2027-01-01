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
import org.openkitty.custody.application.port.out.Arrangement.Budget;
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
import org.openkitty.custody.application.port.out.MaterialWriter;
import org.openkitty.custody.application.port.out.MaterialWriter.PathWrite;
import org.openkitty.custody.application.port.out.MaterialWriter.Place;
import org.openkitty.custody.application.port.out.MaterialWriter.Staged;
import org.openkitty.custody.application.port.out.MaterialWriter.Write;
import org.openkitty.custody.application.port.out.MaterialWriter.Written;
import org.openkitty.custody.application.port.out.WorkingFiles;
import org.openkitty.custody.application.port.out.WorkingFiles.Previous;
import org.openkitty.custody.domain.Model.ArtefactWrite;
import org.openkitty.custody.domain.Model.Author;
import org.openkitty.custody.domain.Model.Brought;
import org.openkitty.custody.domain.Model.DraftConflict;
import org.openkitty.custody.domain.Model.OnDraft;
import org.openkitty.custody.domain.Model.BroughtArtefact;
import org.openkitty.custody.domain.Model.BroughtPlace;
import org.openkitty.custody.domain.Model.Recorded;
import org.openkitty.custody.domain.Model.RecordedArtefact;
import org.openkitty.custody.domain.Model.RevisionReceipt;
import org.openkitty.custody.domain.Model.RevisionRequest;
import org.openkitty.custody.domain.Model.WriteTargets;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Collection;
import java.util.HexFormat;
import java.util.concurrent.locks.ReentrantLock;

/**
 * Undertaking custody: which undertakings the store holds, which artefacts each holds, what an artefact says now or at a
 * revision, and which revisions it has. Refs are read again on every request; only data keyed by an object id is kept
 * between requests (D10).
 *
 * <p>Everything here reads, but {@link #record}. Constructed without a writer, as a service started without writes is,
 * that method refuses and nothing in this class can change the store or a working place.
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
  private final Optional<Writing> writing;
  /** One write at a time: the tip that is compared is the tip that is replaced. */
  private final ReentrantLock oneWrite = new ReentrantLock();

  /**
   * What a service started with writes writes with, and the launcher's policy for it.
   *
   * @param defaultBranchWritable whether the launcher opened the default branch: nothing is then protected but what it names.
   *     When not, the default branch is protected, and where it cannot be told which branch that is, every branch is
   * @param protectedRefs the full names of the local branches the launcher protects besides
   * @param recordedBy how the service names itself in the trailer of every commit it records
   */
  public record Writing(MaterialWriter writer, WorkingFiles files, boolean defaultBranchWritable, Set<String> protectedRefs, String recordedBy) {
    public Writing {
      Objects.requireNonNull(writer, "writer");
      Objects.requireNonNull(files, "files");
      protectedRefs = Set.copyOf(protectedRefs);
      Objects.requireNonNull(recordedBy, "recordedBy");
    }
  }

  /** Custody that reads only: every write is refused with {@code writes_disabled}. */
  public Custody(MaterialStore store, Arrangement arrangement, WorkingTrees workingTrees) {
    this(store, arrangement, workingTrees, Optional.empty());
  }

  public Custody(MaterialStore store, Arrangement arrangement, WorkingTrees workingTrees, Optional<Writing> writing) {
    this.store = Objects.requireNonNull(store, "store");
    this.arrangement = Objects.requireNonNull(arrangement, "arrangement");
    this.workingPlaces = Objects.requireNonNull(workingTrees, "workingTrees");
    this.writing = Objects.requireNonNull(writing, "writing");
  }

  // ------------------------------------------------------------------------------------------------------------------
  // The index: every undertaking of every branch tip, assembled from content-addressed parts and kept per set of tips
  // ------------------------------------------------------------------------------------------------------------------

  /** What the refs held at one reading. Immutable but for the resolutions, which are derived from it lazily. */
  private static final class Snapshot {
    final List<RefTip> tips;
    final Standing standing;
    final Refs refs;
    final Map<String, List<State>> states;
    final List<String> newestFirst;
    /** The refs whose tip cannot be read: what they hold is not known, which is not that they hold nothing. */
    final Set<String> unreadable;
    /** By identity, the refs whose commit holds it in more than one directory. */
    final Map<String, Set<String>> contested;
    /** By ref, the directories whose record is there and cannot be understood. */
    final Map<String, Set<String>> unidentified;
    /** The local branches that are another name for a branch. */
    final Set<String> aliases;
    final Map<String, Outcome> outcomes = new ConcurrentHashMap<>();
    final Map<String, Boolean> reachable = new ConcurrentHashMap<>();

    Snapshot(Refs refs, Map<String, List<State>> states, Set<String> unreadable, Map<String, Set<String>> contested, Map<String, Set<String>> unidentified) {
      this.refs = refs;
      this.tips = refs.tips();
      this.standing = new Standing(refs.defaultBranchRefs(), refs.defaultRemote());
      this.states = states;
      this.unreadable = unreadable;
      this.contested = contested;
      this.unidentified = unidentified;
      this.aliases = refs.aliases().keySet();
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
    Refs refs = new Refs(read.tips().stream().sorted(CurrentResolver.PREFERENCE).toList(), read.defaultBranchRefs(), read.defaultRemote(), read.remoteHeadsAreThere(), read.unreadable(), read.aliases(), read.historyExtent());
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
    // A listing that could not read one of its blobs is not kept: the object may be supplied later. Asked for many times at
    // once it is computed once: what it costs is decided by repository content.
    List<Artefact> artefacts = listings.once(treeId, this::committedArtefacts, Custody::allAccessible);
    return new ArtefactListing(undertakingId, origin.source(), artefacts);
  }

  private static boolean allAccessible(List<Artefact> artefacts) {
    return artefacts.stream().noneMatch(artefact -> artefact.unreadable().filter(Unreadable.INACCESSIBLE::equals).isPresent());
  }

  private List<Artefact> committedArtefacts(String undertakingTreeId) {
    Kinds kinds = arrangement.kindsOf(undertakingTreeId);
    Budget matching = new Budget();
    List<Artefact> artefacts = new ArrayList<>();
    for (Entry leaf : store.leaves(undertakingTreeId)) {
      if (leaf.kind() != EntryKind.FILE || !eligible(leaf.name())) {
        continue;
      }
      BlobFacts facts = facts(leaf.id());
      artefacts.add(
          new Artefact(
              leaf.name(), kinds.kindOf(leaf.name(), matching), Eligibility.mediaType(leaf.name()), facts.size(), facts.contentHash(), facts.unreadable(), Optional.empty()));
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
    Budget matching = new Budget();
    List<Artefact> artefacts = new ArrayList<>();
    for (DiskFile file : workingPlaces.files(held)) {
      if (!eligible(file.artefactId())) {
        continue;
      }
      artefacts.add(
          new Artefact(
              file.artefactId(),
              kinds.kindOf(file.artefactId(), matching),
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
    Expected answer = expected.once(origin.located().treeId(), this::expectedOf, any -> true);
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
    // One budget for the whole answer. When it is spent, what a declaration holds beyond what was found is not known: it is
    // reported as truncated, for that declaration and every one after it, never as "holds nothing more".
    Budget matching = new Budget();
    for (Declared declared : definition.declared()) {
      List<String> held = new ArrayList<>();
      boolean truncated = matching.spent();
      for (int i = 0; i < byId.size() && !truncated; i++) {
        boolean named = declared.matcher().matches(byId.get(i), matching);
        if (matching.spent() || (named && held.size() == Expectation.MAX_HELD)) {
          truncated = true;
        } else if (named) {
          held.add(byId.get(i));
        }
      }
      expectations.add(
          new Expectation(
              declared.key(),
              declared.category(),
              declared.pathPattern(),
              declared.blocking(),
              declared.step(),
              declared.direction(),
              declared.template().filter(template -> files.containsKey(template) && servable(files.get(template))),
              held,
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

  // ------------------------------------------------------------------------------------------------------------------
  // Recording a revision
  // ------------------------------------------------------------------------------------------------------------------

  public static final int MAX_CHANGES = 64;
  static final int MAX_SUMMARY = 200;
  static final int MAX_BODY = 4096;
  static final int MAX_AUTHOR_NAME = 128;
  static final int MAX_AUTHOR_EMAIL = 254;
  private static final String LOCAL_BRANCHES = "refs/heads/";
  private static final String REMOTE_BRANCHES = "refs/remotes/";
  private static final String TRAILER = "Recorded-By";
  private static final Pattern OWN_TRAILER = Pattern.compile("\\s*" + TRAILER + "\\s*:", Pattern.CASE_INSENSITIVE);
  private static final Pattern TRAILER_LINE = Pattern.compile("^[A-Za-z0-9-]+: \\S.*$");
  private static final System.Logger LOG = System.getLogger(Custody.class.getName());

  @Override
  public boolean writes() {
    return writing.isPresent();
  }

  @Override
  public WriteTargets writeTargets() {
    if (writing.isEmpty()) {
      return WriteTargets.NONE;
    }
    Refs refs = store.refs();
    WriteTargets targets = targets(writing.get(), refs);
    // Another name for a branch is never written: no way of recording is offered from it.
    Set<String> refused = new HashSet<>(targets.protectedRefs());
    refused.addAll(refs.aliases().keySet());
    return new WriteTargets(targets.enabled(), refused);
  }

  /**
   * The default branch is the launching consumer's to open; until it does, its local name is protected. A service that was
   * not told to open it and cannot tell which branch it is protects every branch: it accepts a revision nowhere.
   */
  private static WriteTargets targets(Writing writing, Refs refs) {
    Set<String> protectedRefs = new HashSet<>(writing.protectedRefs());
    if (!writing.defaultBranchWritable()) {
      if (!defaultBranchKnown(refs)) {
        return WriteTargets.NONE;
      }
      refs.defaultBranchRefs().stream().filter(ref -> ref.startsWith(LOCAL_BRANCHES)).forEach(protectedRefs::add);
    }
    // A protected name that stands for another branch protects that one: a write there moves what the name stands for.
    protectedRefs.addAll(List.copyOf(protectedRefs).stream().map(refs.aliases()::get).filter(Objects::nonNull).toList());
    return new WriteTargets(true, protectedRefs);
  }

  /**
   * Whether what says which branch is the default can be relied on to protect it. A {@code HEAD} that names a branch that
   * is gone, as after the remote renamed its default and a pruning fetch, says nothing about which branch is the default now.
   * That holds for the {@code HEAD} of any remote: the one that is there need not be the one the repository's work goes to.
   */
  private static boolean defaultBranchKnown(Refs refs) {
    return refs.defaultBranchRefs().stream().anyMatch(ref -> ref.startsWith(LOCAL_BRANCHES))
        && refs.remoteHeadsAreThere()
        && refs.defaultBranchRefs().stream().noneMatch(refs.unreadable()::contains);
  }

  /** One artefact of a request, with everything the write and its receipt need, established before anything is written. */
  private record Prepared(String artefactId, String path, byte[] bytes, Recorded change, Optional<Previous> previous, boolean fromWorkspace) {}

  @Override
  public RevisionReceipt record(String undertakingId, RevisionRequest request) {
    Writing with = writing.orElseThrow(MaterialWriter::disabled);
    wellFormed(request);
    oneWrite.lock();
    try {
      return record(with, undertakingId, request);
    } finally {
      oneWrite.unlock();
    }
  }

  private RevisionReceipt record(Writing with, String undertakingId, RevisionRequest request) {
    String ref = request.ref();
    Snapshot snapshot = snapshot();
    if (!with.defaultBranchWritable() && !defaultBranchKnown(snapshot.refs)) {
      // Asked now, not when the service started: what says which branch is the default can be removed while it runs.
      throw CustodyException.of(
          Code.REF_PROTECTED,
          "this service protects the repository's default branch and cannot tell which branch that is (no remote names a default branch, or one names a branch that is gone), so it writes to no branch."
              + " Make the default branch known (for example: git remote set-head <remote> --auto), or start the service with --write-default-branch and name"
              + " each branch to protect with --protected-ref");
    }
    if (!targets(with, snapshot.refs).accepts(ref)) {
      throw CustodyException.of(Code.REF_PROTECTED, "the branch is protected: this service was started not to write to it");
    }
    Origin origin = atRef(snapshot, undertakingId, ref);
    String tip = origin.source().revision();
    if (!tip.equals(request.expectedRevision())) {
      throw CustodyException.conflict(tip);
    }
    Optional<Held> place = request.workspace().map(workspaceId -> workspace(undertakingId, workspaceId));
    if (place.filter(held -> !(held.place().branch().filter(ref::equals).isPresent() && held.place().head().filter(tip::equals).isPresent())).isPresent()) {
      throw CustodyException.of(Code.WORKSPACE_NOT_ON_REF, "the working place does not have that branch checked out");
    }

    List<Prepared> prepared = new ArrayList<>();
    for (ArtefactWrite change : request.changes()) {
      prepared.add(prepare(origin.located(), change, place));
    }
    List<Prepared> changed = prepared.stream().filter(artefact -> artefact.change() != Recorded.UNCHANGED).toList();
    if (changed.isEmpty()) {
      throw CustodyException.of(Code.NOTHING_TO_RECORD, "the branch already holds exactly this content; no revision was recorded");
    }

    List<BroughtPlace> places = new ArrayList<>();
    Written written;
    try {
      written =
          with.writer()
              .record(
                  new Write(
                      ref,
                      tip,
                      message(request.message(), request.body(), with.recordedBy()),
                      request.author().name(),
                      request.author().email(),
                      changed.stream()
                          .map(artefact -> new PathWrite(artefact.path(), artefact.bytes(), place.filter(held -> artefact.fromWorkspace()).map(held -> held.place().root())))
                          .toList()),
                  new MaterialWriter.Gate() {
                    @Override
                    public void beforeMove(List<Place> checkedOut) {
                      Custody.beforeMove(with.files(), checkedOut, changed, request);
                    }

                    @Override
                    public void moved(List<Place> checkedOut) {
                      // The revision exists. Nothing from here can make it less so: what cannot be brought along is told, not thrown.
                      for (Place place : checkedOut) {
                        try {
                          places.add(bring(with.files(), place, changed));
                        } catch (Throwable failed) {
                          LOG.log(System.Logger.Level.ERROR, "a revision was recorded and a working place could not be brought along: {0}", failed.getClass().getName());
                          places.add(new BroughtPlace(UNNAMED_PLACE, changed.stream().map(artefact -> new BroughtArtefact(artefact.artefactId(), Brought.NOT_UPDATED)).toList()));
                        }
                      }
                    }
                  });
    } catch (MaterialWriter.Refused refused) {
      throw switch (refused.why()) {
        case STORE_BUSY -> CustodyException.of(Code.STORE_BUSY, "the branch could not be locked or written, or the repository took no new object; nothing was recorded. Try again");
        case TIP_MOVED ->
            refused.currentTip().map(CustodyException::conflict).orElseGet(() -> CustodyException.of(Code.REF_NOT_FOUND, "the branch is gone; nothing was written"));
        case NOT_A_BRANCH -> CustodyException.of(Code.REF_NOT_WRITABLE, "the name is another name for a branch, or the branch is gone; nothing was written");
        case PLACE_BUSY ->
            CustodyException.of(
                Code.WORKING_PLACE_BUSY,
                "a working place of the repository is being changed (an index is locked, or a merge, cherry-pick, revert, bisect or rebase of the branch is under way);"
                    + " nothing was written. Try again when that is done. When nothing is under way, a program that died may have left an index.lock in one of the"
                    + " repository's working places (git worktree list names them)");
        case INDEX_UNREADABLE ->
            CustodyException.of(
                Code.WORKING_PLACE_BUSY,
                "a working place that has the branch checked out has an index this service cannot read or lock: a split index, a sparse index, or a damaged one;"
                    + " nothing was written. Trying again does not help until that index is changed (git update-index --no-split-index, git sparse-checkout reapply --no-sparse-index)");
        case NAME_UNSAFE -> CustodyException.of(Code.ARTEFACT_INVALID, "a new artefact's name is one Git or a file system confuses with another; nothing was written");
        case NOT_A_FILE -> CustodyException.refused(Eligibility.NOT_A_FILE);
      };
    }

    return new RevisionReceipt(
        undertakingId,
        ref,
        written.commit(),
        tip,
        instant(written.committedAtEpochSecond()),
        prepared.stream().map(artefact -> new RecordedArtefact(artefact.artefactId(), Eligibility.sha256(artefact.bytes()), artefact.bytes().length, artefact.change())).toList(),
        indexed(places, written.places(), changed));
  }

  /** The outcomes, corrected for what came last: a place whose index could not be written was not brought along. */
  private static List<BroughtPlace> indexed(List<BroughtPlace> places, List<Place> indexes, List<Prepared> changed) {
    List<BroughtPlace> result = new ArrayList<>();
    for (int i = 0; i < places.size(); i++) {
      BroughtPlace place = places.get(i);
      Map<String, Staged> index = indexes.get(i).paths();
      List<BroughtArtefact> artefacts = new ArrayList<>(place.artefacts());
      for (int j = 0; j < artefacts.size(); j++) {
        if (index.get(changed.get(j).path()) == Staged.NOT_WRITTEN) {
          LOG.log(System.Logger.Level.WARNING, "a revision was recorded and the index of working place {0} could not be written", place.workspaceId());
          artefacts.set(j, new BroughtArtefact(artefacts.get(j).artefactId(), Brought.NOT_UPDATED));
        }
      }
      result.add(new BroughtPlace(place.workspaceId(), artefacts));
    }
    return result;
  }

  private static final String UNNAMED_PLACE = "0000000000000000";

  private static String workspaceIdOf(WorkingFiles files, Place place) {
    try {
      return files.workspaceId(place.root());
    } catch (RuntimeException unnamed) {
      return UNNAMED_PLACE;
    }
  }

  /**
   * The last look before the branch moves, with the index of every working place on the branch held. A working place that
   * holds a draft of a changed artefact would, after the move, show that draft as a change against the new revision, and
   * committing there would put it over what was recorded. So unless the request says {@code onDraft: leave} the write is
   * refused and names the drafts. A place whose files cannot be looked at, or cannot be written on this platform at all,
   * refuses the write either way: its files could only be left stale.
   */
  private static void beforeMove(WorkingFiles files, List<Place> places, List<Prepared> changed, RevisionRequest request) {
    List<DraftConflict> conflicts = new ArrayList<>();
    for (Place place : places) {
      if (place.paths().values().stream().allMatch(Staged.NO_INDEX::equals)) {
        continue; // nothing is checked out there
      }
      if (!files.supported()) {
        throw CustodyException.of(
            Code.WORKING_PLACE_BUSY,
            "a working place has the branch checked out and this platform cannot write working files safely, so its files would be left stale; nothing was written."
                + " Record on a branch no working place has checked out");
      }
      String workspaceId = workspaceIdOf(files, place);
      List<String> drafts = new ArrayList<>();
      for (Prepared artefact : changed) {
        Staged staged = place.paths().getOrDefault(artefact.path(), Staged.NO_INDEX);
        if (staged == Staged.OTHER_LEFT) {
          drafts.add(artefact.artefactId()); // something else is staged
          continue;
        }
        boolean draft =
            switch (files.inspect(place.root(), artefact.path(), artefact.previous(), artefact.bytes())) {
              case CLEAN, HOLDS_NEW -> false;
              // Gone where the previous revision had it is a deletion someone made; not so where the place does not check it out.
              case ABSENT -> staged == Staged.NEW_CONTENT && artefact.previous().isPresent();
              case DRAFT -> true;
              case UNREADABLE ->
                  throw CustodyException.of(Code.WORKING_PLACE_BUSY, "a working file of a working place that has the branch checked out cannot be read, or its folder cannot be written; nothing was written");
            };
        if (draft) {
          drafts.add(artefact.artefactId());
        }
      }
      if (!drafts.isEmpty()) {
        conflicts.add(new DraftConflict(workspaceId, drafts));
      }
    }
    if (!conflicts.isEmpty() && request.onDraft() == OnDraft.REFUSE) {
      throw CustodyException.draftConflict(conflicts);
    }
  }

  private static BroughtPlace bring(WorkingFiles files, Place checkedOut, List<Prepared> changed) {
    String workspaceId = workspaceIdOf(files, checkedOut);
    List<BroughtArtefact> artefacts = new ArrayList<>();
    for (Prepared artefact : changed) {
      Brought outcome;
      try {
        outcome =
            switch (checkedOut.paths().getOrDefault(artefact.path(), Staged.NOT_WRITTEN)) {
              case NEW_CONTENT -> files.bring(checkedOut.root(), artefact.path(), artefact.previous(), artefact.bytes());
              // Not checked out, and a file is there all the same that is neither content: it is told as the draft it is.
              case NEW_CONTENT_NOT_CHECKED_OUT ->
                  files.inspect(checkedOut.root(), artefact.path(), artefact.previous(), artefact.bytes()) == WorkingFiles.Standing.DRAFT
                      ? Brought.LEFT_AS_DRAFT
                      : Brought.NOT_CHECKED_OUT;
              case NO_INDEX -> Brought.NOT_CHECKED_OUT;
              case OTHER_LEFT -> Brought.LEFT_AS_DRAFT;
              case NOT_WRITTEN -> Brought.NOT_UPDATED;
            };
      } catch (Throwable failed) {
        LOG.log(System.Logger.Level.ERROR, "a revision was recorded and a working file could not be brought along: {0}", failed.getClass().getName());
        outcome = Brought.NOT_UPDATED;
      }
      if (outcome == Brought.NOT_UPDATED) {
        // No path and no name: they are the host's and the repository's.
        LOG.log(System.Logger.Level.WARNING, "a revision was recorded and working place {0} could not be brought along for one artefact", workspaceId);
      }
      artefacts.add(new BroughtArtefact(artefact.artefactId(), outcome));
    }
    return new BroughtPlace(workspaceId, artefacts);
  }

  /** The request's form and bounds, before anything of the repository is read. */
  private void wellFormed(RevisionRequest request) {
    String ref = request.ref();
    if (ref.startsWith(REMOTE_BRANCHES) && ref.length() <= MAX_REF_LENGTH) {
      throw CustodyException.of(Code.REF_NOT_WRITABLE, "a remote-tracking branch says what a remote holds; this service writes local branches only");
    }
    if (ref.length() > MAX_REF_LENGTH || !ref.startsWith(LOCAL_BRANCHES)) {
      throw CustodyException.of(Code.REF_INVALID, "a ref to write is the full name of a local branch: refs/heads/...");
    }
    if (!REVISION_ID.matcher(request.expectedRevision()).matches()) {
      throw CustodyException.of(Code.REVISION_INVALID, "expectedRevision is a full 40-character commit id");
    }
    line("message", request.message(), MAX_SUMMARY);
    request.body().ifPresent(Custody::body);
    Author author = request.author();
    line("author.name", author.name(), MAX_AUTHOR_NAME);
    line("author.email", author.email(), MAX_AUTHOR_EMAIL);
    if ((author.name() + author.email()).chars().anyMatch(c -> c == '<' || c == '>') || author.email().chars().anyMatch(Character::isWhitespace)) {
      throw invalid("author.name and author.email hold no < or >, and the address no blank");
    }
    if (request.workspace().isPresent()) {
      requireWorkingDrafts();
    }
    List<ArtefactWrite> changes = request.changes();
    if (changes.isEmpty() || changes.size() > MAX_CHANGES) {
      throw invalid("changes holds 1 to " + MAX_CHANGES + " artefacts");
    }
    Set<String> named = new HashSet<>();
    for (ArtefactWrite change : changes) {
      if (change.content().isPresent() == change.fromWorkspace()) {
        throw invalid("a change gives its content or says fromWorkspace: true, and not both");
      }
      if (change.fromWorkspace() && request.workspace().isEmpty()) {
        throw invalid("fromWorkspace needs the request to name a workspace");
      }
      String id = change.artefactId();
      requireEligible(id);
      if (id.chars().anyMatch(c -> Character.isISOControl(c) || Character.getType(c) == Character.FORMAT)) {
        throw CustodyException.of(Code.ARTEFACT_INVALID, "an artefact id to write holds no control or formatting character");
      }
      // What a rule protects by name it protects under every spelling that folds to the name (a long s, a full-width
      // letter, another case): such an id is judged as the plain one would be, and one that folds to no id at all is refused.
      String plain = Eligibility.foldedForRules(id);
      if (!plain.equals(id)) {
        requireEligible(plain);
      }
      arrangement
          .notWritable(id)
          .ifPresent(
              reason -> {
                throw CustodyException.notWritable(reason);
              });
      // Names that differ only by case or by how Unicode composes them are one file on some file systems.
      if (!named.add(Eligibility.folded(id))) {
        throw invalid("an artefact is changed once in a request");
      }
      change.content().filter(text -> !StandardCharsets.UTF_8.newEncoder().canEncode(text)).ifPresent(text -> {
        throw invalid("content is well-formed Unicode text");
      });
    }
    for (String id : named) {
      if (named.stream().anyMatch(other -> other.startsWith(id + "/"))) {
        throw invalid("an artefact cannot be a file and a folder of another artefact of the same request");
      }
    }
  }

  private static CustodyException invalid(String detail) {
    return CustodyException.of(Code.REQUEST_INVALID, detail);
  }

  /** One line of text that is recorded in a commit: not blank, bounded, no control character. */
  private static void line(String name, String value, int max) {
    if (value.isBlank() || value.length() > max || !value.strip().equals(value) || value.codePoints().anyMatch(Custody::breaksALine) || !StandardCharsets.UTF_8.newEncoder().canEncode(value)) {
      throw invalid(name + " is one line of 1 to " + max + " characters, with no control, formatting or line-separating character and no blank at either end");
    }
  }

  /** A character that ends a line somewhere, or changes how the text around it is shown without being seen itself. */
  private static boolean breaksALine(int codePoint) {
    int type = Character.getType(codePoint);
    return Character.isISOControl(codePoint) || type == Character.FORMAT || type == Character.LINE_SEPARATOR || type == Character.PARAGRAPH_SEPARATOR;
  }

  private static void body(String body) {
    if (body.length() > MAX_BODY || body.chars().anyMatch(c -> Character.isISOControl(c) && c != '\n') || !StandardCharsets.UTF_8.newEncoder().canEncode(body)) {
      throw invalid("body is at most " + MAX_BODY + " characters, with no control character but the line feed");
    }
    // As the commit message takes it (stripped), and with the blanks Git allows before the name and the colon.
    if (body.strip().lines().anyMatch(line -> OWN_TRAILER.matcher(line).lookingAt())) {
      throw invalid("body holds no " + TRAILER + " line: that trailer is the service's");
    }
  }

  /**
   * The commit message: the summary, the body, and the service's trailer. When the body ends in trailers of its own (a
   * sign-off), the service's joins them, so that they stay trailers.
   */
  static String message(String summary, Optional<String> body, String recordedBy) {
    String trailer = TRAILER + ": " + recordedBy + "\n";
    String text = body.map(String::strip).orElse("");
    if (text.isEmpty()) {
      return summary + "\n\n" + trailer;
    }
    // The last block as it stands: an indented line is no trailer, and the service's trailer does not join it.
    int blank = text.lastIndexOf("\n\n");
    String last = blank < 0 ? text : text.substring(blank + 2);
    boolean trailers = last.lines().allMatch(line -> TRAILER_LINE.matcher(line).matches());
    return summary + "\n\n" + text + (trailers ? "\n" : "\n\n") + trailer;
  }

  private Prepared prepare(Located located, ArtefactWrite change, Optional<Held> place) {
    String id = change.artefactId();
    String treeId = located.treeId();
    // Every segment on the way that exists must be a directory; one that does not is made.
    for (int slash = id.indexOf('/'); slash > 0; slash = id.indexOf('/', slash + 1)) {
      Optional<Entry> onTheWay = store.entry(treeId, id.substring(0, slash));
      if (onTheWay.isEmpty()) {
        break;
      }
      if (onTheWay.get().kind() != EntryKind.TREE) {
        throw CustodyException.refused(onTheWay.get().kind() == EntryKind.SYMLINK ? Eligibility.SYMBOLIC_LINK : Eligibility.NOT_A_FILE);
      }
    }
    Optional<Entry> existing = store.entry(treeId, id);
    if (existing.isPresent() && existing.get().kind() != EntryKind.FILE) {
      throw CustodyException.refused(existing.get().kind() == EntryKind.SYMLINK ? Eligibility.SYMBOLIC_LINK : Eligibility.NOT_A_FILE);
    }
    byte[] bytes =
        change.fromWorkspace()
            ? workingPlaces.read(place.orElseThrow(), id).orElseThrow(Custody::tooLarge)
            : change.content().orElseThrow().getBytes(StandardCharsets.UTF_8);
    if (bytes.length > Eligibility.MAX_BYTES) {
      throw tooLarge();
    }
    if (!Eligibility.isText(bytes)) {
      throw CustodyException.of(Code.ARTEFACT_NOT_TEXT, "the artefact is not UTF-8 text");
    }
    Recorded recorded = existing.isEmpty() ? Recorded.ADDED : existing.get().id().equals(gitBlobId(bytes)) ? Recorded.UNCHANGED : Recorded.MODIFIED;
    return new Prepared(id, located.path() + "/" + id, bytes, recorded, existing.map(entry -> new Previous(entry.id(), store.blobSize(entry.id()))), change.fromWorkspace());
  }

  private static CustodyException tooLarge() {
    return CustodyException.of(Code.ARTEFACT_TOO_LARGE, "the artefact is over the cap of 2 MiB");
  }

  /** The id Git gives these bytes as a blob: how the store names content, so equal content is told without writing it. */
  private static String gitBlobId(byte[] bytes) {
    try {
      MessageDigest digest = MessageDigest.getInstance("SHA-1");
      digest.update(("blob " + bytes.length + "\0").getBytes(StandardCharsets.US_ASCII));
      return HexFormat.of().formatHex(digest.digest(bytes));
    } catch (NoSuchAlgorithmException e) {
      throw new IllegalStateException("SHA-1 is a required JDK algorithm", e);
    }
  }
}
