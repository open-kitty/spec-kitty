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
    REPOSITORY_UNAVAILABLE("repository_unavailable");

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

  private CustodyException(Code code, String reason, String detail, String undertakingId, List<Model.Holder> candidates) {
    super(detail);
    this.code = Objects.requireNonNull(code, "code");
    this.reason = reason;
    this.undertakingId = undertakingId;
    this.candidates = candidates;
  }

  public static CustodyException of(Code code, String detail) {
    return new CustodyException(code, null, detail, null, List.of());
  }

  public static CustodyException refused(String reason) {
    return new CustodyException(Code.ARTEFACT_REFUSED, Objects.requireNonNull(reason, "reason"), "the artefact is not eligible", null, List.of());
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

  /** The candidate refs of an ambiguous source; empty for every other code. */
  public List<Model.Holder> candidates() {
    return candidates == null ? List.of() : candidates;
  }
}
