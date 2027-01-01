package org.openkitty.custody.domain;

import java.util.List;
import java.util.Objects;
import java.util.Optional;
import org.openkitty.custody.domain.Model.Wire;

/** A refusal the contract names: its {@code code} is the problem code a consumer branches on. */
public final class CustodyException extends RuntimeException {

  private static final long serialVersionUID = 1L;

  /** The problem codes of the custody rules, each with its spelling on the wire. */
  public enum Code implements Wire {
    REVISION_INVALID("revision_invalid"),
    REF_INVALID("ref_invalid"),
    ARTEFACT_INVALID("artefact_invalid"),
    PAGE_CURSOR_INVALID("page_cursor_invalid"),
    SELECTOR_CONFLICT("selector_conflict"),
    ARTEFACT_REFUSED("artefact_refused"),
    WORKING_DRAFTS_DISABLED("working_drafts_disabled"),
    UNDERTAKING_NOT_FOUND("undertaking_not_found"),
    ARTEFACT_NOT_FOUND("artefact_not_found"),
    REVISION_UNAVAILABLE("revision_unavailable"),
    REF_NOT_FOUND("ref_not_found"),
    WORKSPACE_NOT_FOUND("workspace_not_found"),
    UNDERTAKING_SOURCE_AMBIGUOUS("undertaking_source_ambiguous"),
    ARTEFACT_TOO_LARGE("artefact_too_large"),
    ARTEFACT_NOT_TEXT("artefact_not_text"),
    CONTENT_INACCESSIBLE("content_inaccessible"),
    REPOSITORY_UNAVAILABLE("repository_unavailable"),
    REQUEST_INVALID("request_invalid"),
    REQUEST_TOO_LARGE("request_too_large"),
    WRITES_DISABLED("writes_disabled"),
    REF_PROTECTED("ref_protected"),
    REF_NOT_WRITABLE("ref_not_writable"),
    ARTEFACT_NOT_WRITABLE("artefact_not_writable"),
    REVISION_CONFLICT("revision_conflict"),
    NOTHING_TO_RECORD("nothing_to_record"),
    WORKING_PLACE_BUSY("working_place_busy"),
    WORKSPACE_NOT_ON_REF("workspace_not_on_ref"),
    DRAFT_CONFLICT("draft_conflict"),
    STORE_BUSY("store_busy");

    private final String wire;

    Code(String wire) {
      this.wire = wire;
    }

    @Override
    public String wire() {
      return wire;
    }
  }

  private final Code code;
  private final String reason;
  private final String undertakingId;
  private final transient List<Model.Holder> candidates;
  private final String currentRevision;
  private final transient List<Model.DraftConflict> drafts;

  private CustodyException(Code code, String reason, String detail, String undertakingId, List<Model.Holder> candidates) {
    this(code, reason, detail, undertakingId, candidates, null);
  }

  private CustodyException(Code code, String reason, String detail, String undertakingId, List<Model.Holder> candidates, String currentRevision) {
    this(code, reason, detail, undertakingId, candidates, currentRevision, List.of());
  }

  private CustodyException(
      Code code, String reason, String detail, String undertakingId, List<Model.Holder> candidates, String currentRevision, List<Model.DraftConflict> drafts) {
    super(detail);
    this.drafts = List.copyOf(drafts);
    this.code = Objects.requireNonNull(code, "code");
    this.reason = reason;
    this.undertakingId = undertakingId;
    this.candidates = candidates;
    this.currentRevision = currentRevision;
  }

  public static CustodyException of(Code code, String detail) {
    return new CustodyException(code, null, detail, null, List.of());
  }

  public static CustodyException refused(String reason) {
    return new CustodyException(Code.ARTEFACT_REFUSED, Objects.requireNonNull(reason, "reason"), "the artefact is not eligible", null, List.of());
  }

  /** A write to an artefact the arrangement keeps for another act than an artefact edit; {@code reason} says which. */
  public static CustodyException notWritable(String reason) {
    return new CustodyException(
        Code.ARTEFACT_NOT_WRITABLE, Objects.requireNonNull(reason, "reason"), "the artefact is not written through custody; the reason says what its name belongs to, or could be another name for", null, List.of());
  }

  /** The ref is not at the revision the write was based on; {@code currentRevision} is its tip now. */
  public static CustodyException conflict(String currentRevision) {
    return new CustodyException(
        Code.REVISION_CONFLICT,
        null,
        "the ref is not at the expected revision; nothing was written. Read the material at the current revision and decide anew",
        null,
        List.of(),
        Objects.requireNonNull(currentRevision, "currentRevision"));
  }

  /** Working places that have the branch checked out hold drafts of artefacts the write changes; nothing was written. */
  public static CustodyException draftConflict(List<Model.DraftConflict> drafts) {
    return new CustodyException(
        Code.DRAFT_CONFLICT,
        null,
        "a working place that has the branch checked out holds a draft of an artefact this revision changes (a working file or a staged entry that is neither the"
            + " previous content nor the new); nothing was written. Publish the draft (fromWorkspace, which needs --working-drafts), or send the request again with onDraft: leave, knowing that"
            + " committing in that working place afterwards can put the draft over what was recorded",
        null,
        List.of(),
        null,
        drafts);
  }

  public static CustodyException ambiguous(String undertakingId, List<Model.Holder> candidates) {
    return new CustodyException(
        Code.UNDERTAKING_SOURCE_AMBIGUOUS,
        null,
        "no rule settles which material is current: several branches hold different material, or a branch that counts cannot be read or holds this identity twice; follow the artefacts link of a candidate",
        Objects.requireNonNull(undertakingId, "undertakingId"),
        List.copyOf(candidates));
  }

  public Code code() {
    return code;
  }

  /** Why, for a code that has reasons. */
  public Optional<String> reason() {
    return Optional.ofNullable(reason);
  }

  /** The undertaking an ambiguous source belongs to. */
  public Optional<String> undertakingId() {
    return Optional.ofNullable(undertakingId);
  }

  /** The tip of the ref a write was refused on for not being at the expected revision; empty for every other code. */
  public Optional<String> currentRevision() {
    return Optional.ofNullable(currentRevision);
  }

  /** The working places and artefacts of a {@code draft_conflict}; empty for every other code. */
  public List<Model.DraftConflict> drafts() {
    return drafts == null ? List.of() : drafts;
  }

  /** The candidate refs of an ambiguous source; empty for every other code. */
  public List<Model.Holder> candidates() {
    return candidates == null ? List.of() : candidates;
  }
}
