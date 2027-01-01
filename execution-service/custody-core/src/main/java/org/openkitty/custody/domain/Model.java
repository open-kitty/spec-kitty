package org.openkitty.custody.domain;

import java.util.Arrays;
import java.util.List;
import java.util.Objects;
import java.util.Optional;

/** The answers of the custody service. No answer carries a host path. Every wire value is written here, once. */
public final class Model {

  private Model() {}

  /** A value with a spelling on the wire. The spelling is declared, never derived from the constant's name. */
  public interface Wire {
    String wire();

    /** The constant with that spelling; refuses a spelling the type does not have. */
    static <E extends Enum<E> & Wire> E parse(Class<E> type, String wire) {
      return Arrays.stream(type.getEnumConstants())
          .filter(constant -> constant.wire().equals(wire))
          .findFirst()
          .orElseThrow(() -> new IllegalArgumentException("not a " + type.getSimpleName() + ": " + wire));
    }
  }

  public enum MaterialState implements Wire {
    COMMITTED("committed"),
    WORKING("working");

    private final String wire;

    MaterialState(String wire) {
      this.wire = wire;
    }

    @Override
    public String wire() {
      return wire;
    }
  }

  public enum Selection implements Wire {
    ONLY("only"),
    RECORDED_BRANCH("recorded-branch"),
    DEFAULT_BRANCH("default-branch"),
    SUPERSEDES("supersedes"),
    REQUESTED("requested");

    private final String wire;

    Selection(String wire) {
      this.wire = wire;
    }

    @Override
    public String wire() {
      return wire;
    }
  }

  /** How a revision changed an artefact, or how a working file differs from the commit checked out. */
  public enum Change implements Wire {
    ADDED("added"),
    MODIFIED("modified"),
    DELETED("deleted");

    private final String wire;

    Change(String wire) {
      this.wire = wire;
    }

    @Override
    public String wire() {
      return wire;
    }
  }

  /** Why an artefact that is listed cannot be read. The spellings are those of the problems the content route answers. */
  public enum Unreadable implements Wire {
    NOT_TEXT("artefact_not_text"),
    TOO_LARGE("artefact_too_large"),
    INACCESSIBLE("content_inaccessible");

    private final String wire;

    Unreadable(String wire) {
      this.wire = wire;
    }

    @Override
    public String wire() {
      return wire;
    }
  }

  /** {@code readable} is false for a branch that holds the undertaking in more than one directory: asking for it is refused. */
  public record Holder(String ref, String revision, boolean current, boolean readable) {
    public Holder {
      Objects.requireNonNull(ref, "ref");
      Objects.requireNonNull(revision, "revision");
    }
  }

  /** Where an answer's material came from. No {@code ref} when a revision was named; a {@code workspace} only for working material. */
  public record Source(MaterialState state, String revision, String committedAt, Optional<String> ref, Selection selection, Optional<String> workspace) {
    public Source {
      Objects.requireNonNull(state, "state");
      Objects.requireNonNull(revision, "revision");
      Objects.requireNonNull(committedAt, "committedAt");
      Objects.requireNonNull(ref, "ref");
      Objects.requireNonNull(selection, "selection");
      Objects.requireNonNull(workspace, "workspace");
    }
  }

  /** {@code source} is empty exactly when the undertaking's source is ambiguous. */
  public record UndertakingSummary(
      String undertakingId, String arrangement, String handle, Optional<String> title, Optional<String> type, Optional<String> createdAt, Optional<Source> source) {
    public UndertakingSummary {
      Objects.requireNonNull(undertakingId, "undertakingId");
      Objects.requireNonNull(arrangement, "arrangement");
      Objects.requireNonNull(handle, "handle");
      Objects.requireNonNull(title, "title");
      Objects.requireNonNull(type, "type");
      Objects.requireNonNull(createdAt, "createdAt");
      Objects.requireNonNull(source, "source");
    }
  }

  public record UndertakingDetail(UndertakingSummary summary, List<Holder> holders) {
    public UndertakingDetail {
      Objects.requireNonNull(summary, "summary");
      holders = List.copyOf(holders);
    }
  }

  /** The handle a listing was asked for, and the level of the ladder that named its items; no level when nothing answers to it. */
  public record HandleAsked(String given, Optional<HandleLadder.Level> matchedBy) {
    public HandleAsked {
      Objects.requireNonNull(given, "given");
      Objects.requireNonNull(matchedBy, "matchedBy");
    }
  }

  /**
   * One page of undertakings. {@code incompleteRefs}: the refs that could not be read in full, so that what they hold may be
   * missing from the items. {@code handle} is present exactly when the listing was asked for a handle.
   */
  public record UndertakingPage(List<UndertakingSummary> items, Optional<String> next, List<String> incompleteRefs, Optional<HandleAsked> handle) {
    public UndertakingPage {
      items = List.copyOf(items);
      incompleteRefs = List.copyOf(incompleteRefs);
      Objects.requireNonNull(next, "next");
      Objects.requireNonNull(handle, "handle");
    }
  }

  /** {@code draft} is present only for a working file that differs from the commit checked out. */
  public record Artefact(
      String artefactId, Optional<String> kind, String mediaType, long size, Optional<String> contentHash, Optional<Unreadable> unreadable, Optional<Change> draft) {
    public Artefact {
      Objects.requireNonNull(artefactId, "artefactId");
      Objects.requireNonNull(kind, "kind");
      Objects.requireNonNull(mediaType, "mediaType");
      Objects.requireNonNull(contentHash, "contentHash");
      Objects.requireNonNull(unreadable, "unreadable");
      Objects.requireNonNull(draft, "draft");
    }
  }

  public record ArtefactListing(String undertakingId, Source source, List<Artefact> artefacts) {
    public ArtefactListing {
      Objects.requireNonNull(undertakingId, "undertakingId");
      Objects.requireNonNull(source, "source");
      artefacts = List.copyOf(artefacts);
    }
  }

  /** The bytes are served as they are; the holder does not change them. */
  public record Content(String undertakingId, String artefactId, byte[] bytes, String mediaType, String contentHash, Source source) {
    public Content {
      Objects.requireNonNull(undertakingId, "undertakingId");
      Objects.requireNonNull(artefactId, "artefactId");
      Objects.requireNonNull(bytes, "bytes");
      Objects.requireNonNull(mediaType, "mediaType");
      Objects.requireNonNull(contentHash, "contentHash");
      Objects.requireNonNull(source, "source");
    }
  }

  /**
   * No author when the commit records none; no hash or size when the revision deleted the artefact or it cannot be read.
   * {@code held}: whether the commit holds the undertaking there, so that it can be asked for at this revision; a commit
   * from before the directory recorded its identity does not.
   */
  public record Revision(
      String revision,
      String committedAt,
      Optional<String> authoredAt,
      Optional<String> author,
      String summary,
      Change change,
      Optional<String> contentHash,
      Optional<Long> size,
      boolean held) {
    public Revision {
      Objects.requireNonNull(revision, "revision");
      Objects.requireNonNull(committedAt, "committedAt");
      Objects.requireNonNull(authoredAt, "authoredAt");
      Objects.requireNonNull(author, "author");
      Objects.requireNonNull(summary, "summary");
      Objects.requireNonNull(change, "change");
      Objects.requireNonNull(contentHash, "contentHash");
      Objects.requireNonNull(size, "size");
    }
  }

  public record RevisionPage(String undertakingId, String artefactId, Source source, List<Revision> items, Optional<String> next) {
    public RevisionPage {
      Objects.requireNonNull(undertakingId, "undertakingId");
      Objects.requireNonNull(artefactId, "artefactId");
      Objects.requireNonNull(source, "source");
      items = List.copyOf(items);
      Objects.requireNonNull(next, "next");
    }
  }

  /** No {@code modifiedAt} for a file that is gone. */
  public record Draft(String artefactId, Change change, Optional<String> modifiedAt) {
    public Draft {
      Objects.requireNonNull(artefactId, "artefactId");
      Objects.requireNonNull(change, "change");
      Objects.requireNonNull(modifiedAt, "modifiedAt");
    }
  }

  /** No {@code ref} when the working place's head is detached. */
  public record Workspace(String workspaceId, Optional<String> ref, String revision, List<Draft> drafts) {
    public Workspace {
      Objects.requireNonNull(workspaceId, "workspaceId");
      Objects.requireNonNull(ref, "ref");
      Objects.requireNonNull(revision, "revision");
      drafts = List.copyOf(drafts);
    }
  }

  /** {@code onABranch} is false for an undertaking that exists only as files of a working place. */
  public record WorkspaceListing(String undertakingId, List<Workspace> workspaces, boolean onABranch) {
    public WorkspaceListing {
      Objects.requireNonNull(undertakingId, "undertakingId");
      workspaces = List.copyOf(workspaces);
    }
  }

  /** Whether a step takes a declared artefact in or puts it out. */
  public enum Direction implements Wire {
    INPUT("input"),
    OUTPUT("output");

    private final String wire;

    Direction(String wire) {
      this.wire = wire;
    }

    @Override
    public String wire() {
      return wire;
    }
  }

  /** What an undertaking recorded about where its definition came from. As recorded: nothing here is verified. */
  public record DefinitionProvenance(
      Optional<String> source,
      Optional<String> activation,
      Optional<String> revision,
      Optional<String> governanceFingerprint,
      Optional<String> sourceFingerprint,
      Optional<String> pack,
      Optional<String> lifecyclePack,
      Optional<String> sha256) {
    public DefinitionProvenance {
      Objects.requireNonNull(source, "source");
      Objects.requireNonNull(activation, "activation");
      Objects.requireNonNull(revision, "revision");
      Objects.requireNonNull(governanceFingerprint, "governanceFingerprint");
      Objects.requireNonNull(sourceFingerprint, "sourceFingerprint");
      Objects.requireNonNull(pack, "pack");
      Objects.requireNonNull(lifecyclePack, "lifecyclePack");
      Objects.requireNonNull(sha256, "sha256");
    }
  }

  /**
   * The definition an undertaking recorded: its name, the artefact that holds it and what was recorded about its origin.
   * {@code served}: whether that artefact is one the service serves the content of.
   */
  public record DefinitionRecord(String id, String artefactId, boolean served, Optional<DefinitionProvenance> provenance) {
    public DefinitionRecord {
      Objects.requireNonNull(id, "id");
      Objects.requireNonNull(artefactId, "artefactId");
      Objects.requireNonNull(provenance, "provenance");
    }
  }

  /**
   * One artefact the recorded definition declares. {@code template} is present only when the undertaking holds the declared
   * template as an eligible file at the source. {@code held}: the artefacts at the source that the pattern names, by id,
   * at most {@link #MAX_HELD}; {@code heldTruncated} when there are more.
   */
  public record Expectation(
      String key,
      Optional<String> category,
      String pathPattern,
      boolean blocking,
      Optional<String> step,
      Optional<Direction> direction,
      Optional<String> template,
      List<String> held,
      boolean heldTruncated) {

    public static final int MAX_HELD = 200;

    public Expectation {
      Objects.requireNonNull(key, "key");
      Objects.requireNonNull(category, "category");
      Objects.requireNonNull(pathPattern, "pathPattern");
      Objects.requireNonNull(step, "step");
      Objects.requireNonNull(direction, "direction");
      Objects.requireNonNull(template, "template");
      held = List.copyOf(held);
    }
  }

  /** What the undertaking's recorded definition expects it to hold, at one source. No definition: no expectations. */
  public record ExpectationListing(String undertakingId, String arrangement, Source source, Optional<DefinitionRecord> definition, List<Expectation> expectations) {
    public ExpectationListing {
      Objects.requireNonNull(undertakingId, "undertakingId");
      Objects.requireNonNull(arrangement, "arrangement");
      Objects.requireNonNull(source, "source");
      Objects.requireNonNull(definition, "definition");
      expectations = List.copyOf(expectations);
    }
  }

  // ------------------------------------------------------------------------------------------------------------------
  // Recording a revision (a service started with writes)
  // ------------------------------------------------------------------------------------------------------------------

  /** Who a revision is recorded for. Asserted by the caller and recorded as given; the service verifies neither. */
  public record Author(String name, String email) {
    public Author {
      Objects.requireNonNull(name, "name");
      Objects.requireNonNull(email, "email");
    }
  }

  /**
   * One artefact of a revision to record: its whole new content, given inline, or taken from the working draft of the
   * request's working place ({@code fromWorkspace}); exactly one of the two.
   */
  public record ArtefactWrite(String artefactId, Optional<String> content, boolean fromWorkspace) {
    public ArtefactWrite {
      Objects.requireNonNull(artefactId, "artefactId");
      Objects.requireNonNull(content, "content");
    }
  }

  /**
   * A revision to record on a local branch: one commit whose parent is {@code expectedRevision}, the tip the consumer read.
   * The consumer names the branch; the service does not decide where an undertaking's material belongs.
   */
  public record RevisionRequest(
      String ref, String expectedRevision, String message, Optional<String> body, Author author, Optional<String> workspace, OnDraft onDraft, List<ArtefactWrite> changes) {
    public RevisionRequest {
      Objects.requireNonNull(onDraft, "onDraft");
      Objects.requireNonNull(ref, "ref");
      Objects.requireNonNull(expectedRevision, "expectedRevision");
      Objects.requireNonNull(message, "message");
      Objects.requireNonNull(body, "body");
      Objects.requireNonNull(author, "author");
      Objects.requireNonNull(workspace, "workspace");
      changes = List.copyOf(changes);
    }
  }

  /** What a recorded revision did to one artefact of the request. */
  public enum Recorded implements Wire {
    ADDED("added"),
    MODIFIED("modified"),
    /** The branch already held exactly this content; the revision did not touch it. */
    UNCHANGED("unchanged");

    private final String wire;

    Recorded(String wire) {
      this.wire = wire;
    }

    @Override
    public String wire() {
      return wire;
    }
  }

  /** What became of an artefact's file in a working place that has the written branch checked out. */
  public enum Brought implements Wire {
    /** The file was as the previous revision had it and now holds the new content. */
    UPDATED("updated"),
    /** The file already held the new content (a draft that was published). */
    UNCHANGED("unchanged"),
    /** The file, or what is staged for it, differed from the previous revision and was left alone: it is a draft against the new one. */
    LEFT_AS_DRAFT("left_as_draft"),
    /** The working place does not have the file checked out (a sparse checkout, or nothing checked out at all). */
    NOT_CHECKED_OUT("not_checked_out"),
    /** The revision is recorded and the working place could not be brought along. */
    NOT_UPDATED("not_updated");

    private final String wire;

    Brought(String wire) {
      this.wire = wire;
    }

    @Override
    public String wire() {
      return wire;
    }
  }

  public record RecordedArtefact(String artefactId, String contentHash, long size, Recorded change) {
    public RecordedArtefact {
      Objects.requireNonNull(artefactId, "artefactId");
      Objects.requireNonNull(contentHash, "contentHash");
      Objects.requireNonNull(change, "change");
    }
  }

  public record BroughtArtefact(String artefactId, Brought outcome) {
    public BroughtArtefact {
      Objects.requireNonNull(artefactId, "artefactId");
      Objects.requireNonNull(outcome, "outcome");
    }
  }

  /** A working place that has the written branch checked out, and what became of each artefact the revision changed. */
  public record BroughtPlace(String workspaceId, List<BroughtArtefact> artefacts) {
    public BroughtPlace {
      Objects.requireNonNull(workspaceId, "workspaceId");
      artefacts = List.copyOf(artefacts);
    }
  }

  /**
   * What a write does when a working place that has the branch checked out holds, for an artefact the write changes, a
   * working file or a staged entry that is neither the previous revision's content nor the new one.
   */
  public enum OnDraft implements Wire {
    /** Nothing is written; the answer names the working places and the artefacts. */
    REFUSE("refuse"),
    /** The revision is recorded and the draft is left where it is, knowingly. */
    LEAVE("leave");

    private final String wire;

    OnDraft(String wire) {
      this.wire = wire;
    }

    @Override
    public String wire() {
      return wire;
    }
  }

  /** The artefacts of a refused write that one working place holds a draft of. */
  public record DraftConflict(String workspaceId, List<String> artefacts) {
    public DraftConflict {
      Objects.requireNonNull(workspaceId, "workspaceId");
      artefacts = List.copyOf(artefacts);
    }
  }

  /** A revision that was recorded. It exists whatever {@code workingPlaces} says. */
  public record RevisionReceipt(
      String undertakingId, String ref, String revision, String previousRevision, String committedAt, List<RecordedArtefact> artefacts, List<BroughtPlace> workingPlaces) {
    public RevisionReceipt {
      Objects.requireNonNull(undertakingId, "undertakingId");
      Objects.requireNonNull(ref, "ref");
      Objects.requireNonNull(revision, "revision");
      Objects.requireNonNull(previousRevision, "previousRevision");
      Objects.requireNonNull(committedAt, "committedAt");
      artefacts = List.copyOf(artefacts);
      workingPlaces = List.copyOf(workingPlaces);
    }
  }

  /**
   * Where this instance accepts a revision: nowhere when it was started without writes, else on every local branch that is
   * not protected. Read with the refs, so it holds for one answer.
   */
  public record WriteTargets(boolean enabled, java.util.Set<String> protectedRefs) {

    public static final WriteTargets NONE = new WriteTargets(false, java.util.Set.of());

    public WriteTargets {
      protectedRefs = java.util.Set.copyOf(protectedRefs);
    }

    public boolean accepts(String ref) {
      return enabled && ref.startsWith("refs/heads/") && !protectedRefs.contains(ref);
    }

    /** Committed material read from a local branch that is not protected; a revision or a working place names no branch to write. */
    public boolean accepts(Source source) {
      return source.state() == MaterialState.COMMITTED && source.ref().filter(this::accepts).isPresent();
    }
  }
}
