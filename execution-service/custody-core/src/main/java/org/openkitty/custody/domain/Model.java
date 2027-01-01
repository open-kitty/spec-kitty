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
}
