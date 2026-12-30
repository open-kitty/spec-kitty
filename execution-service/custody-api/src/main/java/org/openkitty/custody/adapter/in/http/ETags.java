package org.openkitty.custody.adapter.in.http;

/** Conditional reads (RFC 9110): whether an {@code If-None-Match} holds the answer's entity tag, compared weakly. */
final class ETags {

  private ETags() {}

  /** {@code ifNoneMatch} is the header as sent, or null when the request carries none. */
  static boolean matches(String ifNoneMatch, String etag) {
    if (ifNoneMatch == null) {
      return false;
    }
    for (String candidate : ifNoneMatch.split(",")) {
      String tag = candidate.trim();
      if (tag.equals("*") || tag.equals(etag) || tag.equals("W/" + etag)) {
        return true;
      }
    }
    return false;
  }
}
