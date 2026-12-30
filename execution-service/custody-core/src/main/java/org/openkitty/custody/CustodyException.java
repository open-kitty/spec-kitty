package org.openkitty.custody;

import java.util.List;

/** A refusal the contract names: its {@code code} is the problem code a consumer branches on. */
public final class CustodyException extends RuntimeException {

  private static final long serialVersionUID = 1L;

  /** The problem codes of the contract. The wire value is the lower-case name. */
  public enum Code {
    REVISION_INVALID,
    REF_INVALID,
    ARTEFACT_INVALID,
    PAGE_CURSOR_INVALID,
    SELECTOR_CONFLICT,
    ARTEFACT_REFUSED,
    UNDERTAKING_NOT_FOUND,
    ARTEFACT_NOT_FOUND,
    REVISION_UNAVAILABLE,
    REF_NOT_FOUND,
    WORKSPACE_NOT_FOUND,
    UNDERTAKING_SOURCE_AMBIGUOUS,
    ARTEFACT_TOO_LARGE,
    ARTEFACT_NOT_TEXT,
    CONTENT_INACCESSIBLE,
    REPOSITORY_UNAVAILABLE;

    public String wire() {
      return name().toLowerCase(java.util.Locale.ROOT);
    }
  }

  private final Code code;
  private final String reason;
  private final transient List<Model.Holder> candidates;

  private CustodyException(Code code, String reason, String detail, List<Model.Holder> candidates) {
    super(detail);
    this.code = code;
    this.reason = reason;
    this.candidates = candidates;
  }

  public static CustodyException of(Code code, String detail) {
    return new CustodyException(code, null, detail, null);
  }

  public static CustodyException refused(String reason) {
    return new CustodyException(Code.ARTEFACT_REFUSED, reason, "the artefact is not eligible", null);
  }

  public static CustodyException ambiguous(List<Model.Holder> candidates) {
    return new CustodyException(
        Code.UNDERTAKING_SOURCE_AMBIGUOUS,
        null,
        "several branches hold different material and none supersedes the others; repeat the request with ref",
        List.copyOf(candidates));
  }

  public Code code() {
    return code;
  }

  /** Why, for a code that has reasons; else null. */
  public String reason() {
    return reason;
  }

  /** The candidate refs of an ambiguous source; else null. */
  public List<Model.Holder> candidates() {
    return candidates;
  }
}
