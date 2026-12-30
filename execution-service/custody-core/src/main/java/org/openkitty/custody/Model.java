package org.openkitty.custody;

import java.util.List;

/** The answers of the custody service, in the shapes of the contract. No answer carries a host path. */
public final class Model {

  private Model() {}

  public enum MaterialState {
    COMMITTED,
    WORKING;

    public String wire() {
      return name().toLowerCase(java.util.Locale.ROOT);
    }
  }

  public enum Selection {
    ONLY("only"),
    SUPERSEDES("supersedes"),
    RECORDED_BRANCH("recorded-branch"),
    DEFAULT_BRANCH("default-branch"),
    REQUESTED("requested");

    private final String wire;

    Selection(String wire) {
      this.wire = wire;
    }

    public String wire() {
      return wire;
    }
  }

  public record Holder(String ref, String revision, boolean current) {}

  /** Where an answer's material came from. {@code ref} and {@code workspace} may be null. */
  public record Source(MaterialState state, String revision, String committedAt, String ref, Selection selection, String workspace) {}

  /** {@code source} is null exactly when {@code resolved} is false. */
  public record UndertakingSummary(
      String undertakingId, String arrangement, String handle, String title, String type, String createdAt, boolean resolved, Source source) {}

  public record UndertakingDetail(UndertakingSummary summary, List<Holder> holders) {}

  public record UndertakingPage(List<UndertakingSummary> items, String next) {}

  /** {@code draft} is meaningful only in a working listing. */
  public record Artefact(
      String artefactId, String kind, String mediaType, long size, String contentHash, boolean readable, String unreadableReason, String draft) {}

  public record ArtefactListing(String undertakingId, Source source, List<Artefact> artefacts) {}

  public record Content(byte[] bytes, String mediaType, String contentHash, Source source) {}

  public record Revision(
      String revision, String committedAt, String authoredAt, String author, String summary, String change, String contentHash, Long size) {}

  public record RevisionPage(String undertakingId, String artefactId, Source source, List<Revision> items, String next) {}

  public record Draft(String artefactId, String change, String modifiedAt) {}

  public record Workspace(String workspaceId, String ref, String revision, List<Draft> drafts) {}

  public record WorkspaceListing(String undertakingId, List<Workspace> workspaces) {}
}
