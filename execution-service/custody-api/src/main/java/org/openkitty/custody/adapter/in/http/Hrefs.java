package org.openkitty.custody.adapter.in.http;

import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Optional;
import org.openkitty.custody.application.port.in.UndertakingCustody.Selector;
import org.openkitty.custody.domain.Model.MaterialState;
import org.openkitty.custody.domain.Model.Source;

/**
 * Every link the service writes (the contract's {@code Link}): an absolute path under {@code /api/v1} with its query.
 * This is the one place a URL of the API is put together; a consumer follows what is written here and builds none.
 */
final class Hrefs {

  static final String ROOT = "/api/v1";
  private static final String UNDERTAKINGS = ROOT + "/undertakings";

  private Hrefs() {}

  /** At most one of the selectors of a request, as a query parameter. */
  record Pin(Optional<String> name, Optional<String> value) {

    static final Pin CURRENT = new Pin(Optional.empty(), Optional.empty());

    static Pin ref(String ref) {
      return new Pin(Optional.of("ref"), Optional.of(ref));
    }

    static Pin revision(String revision) {
      return new Pin(Optional.of("revision"), Optional.of(revision));
    }

    static Pin workspace(String workspace) {
      return new Pin(Optional.of("workspace"), Optional.of(workspace));
    }

    /** What the request named. */
    static Pin of(Selector selector) {
      return selector.ref().map(Pin::ref).or(() -> selector.revision().map(Pin::revision)).or(() -> selector.workspace().map(Pin::workspace)).orElse(CURRENT);
    }

    /** The source itself: the working place for working material, the commit for committed material. */
    static Pin of(Source source) {
      return source.state() == MaterialState.WORKING ? workspace(source.workspace().orElseThrow()) : revision(source.revision());
    }
  }

  static Map<String, Object> link(String href) {
    Map<String, Object> link = new LinkedHashMap<>();
    link.put("href", href);
    return link;
  }

  /** A link whose address is an RFC 6570 template the client expands before following it. */
  static Map<String, Object> template(String href) {
    Map<String, Object> link = link(href);
    link.put("templated", true);
    return link;
  }

  static String root() {
    return ROOT;
  }

  static String service(String name) {
    return ROOT + "/" + name;
  }

  static String undertakings(int pageSize, Optional<String> cursor, Optional<String> handle) {
    return UNDERTAKINGS
        + "?pageSize=" + pageSize
        + cursor.map(given -> "&pageCursor=" + encoded(given)).orElse("")
        + handle.map(given -> "&handle=" + encoded(given)).orElse("");
  }

  /** The RFC 6570 template of the listing asked for a handle: the one address of this contract a client fills in. */
  static String undertakingsByHandle() {
    return UNDERTAKINGS + "{?handle}";
  }

  static String undertakings() {
    return UNDERTAKINGS;
  }

  static String undertaking(String undertakingId) {
    return UNDERTAKINGS + "/" + encoded(undertakingId);
  }

  static String workspaces(String undertakingId) {
    return undertaking(undertakingId) + "/workspaces";
  }

  /** Where a revision of the undertaking is recorded: the one address of this contract that is posted to. */
  static String recordRevision(String undertakingId) {
    return undertaking(undertakingId) + "/revisions";
  }

  static String artefacts(String undertakingId, Pin pin) {
    return undertaking(undertakingId) + "/artefacts" + query(Optional.empty(), pin, "");
  }

  static String expectations(String undertakingId, Pin pin) {
    return undertaking(undertakingId) + "/expectations" + query(Optional.empty(), pin, "");
  }

  static String content(String undertakingId, String artefactId, Pin pin) {
    return undertaking(undertakingId) + "/artefacts/content" + query(Optional.of(artefactId), pin, "");
  }

  static String revisions(String undertakingId, String artefactId, Pin pin) {
    return undertaking(undertakingId) + "/artefacts/revisions" + query(Optional.of(artefactId), pin, "");
  }

  static String revisions(String undertakingId, String artefactId, Pin pin, int limit, Optional<String> after) {
    return undertaking(undertakingId) + "/artefacts/revisions" + query(Optional.of(artefactId), pin, "&limit=" + limit + after.map(given -> "&after=" + encoded(given)).orElse(""));
  }

  private static String query(Optional<String> artefactId, Pin pin, String more) {
    String query = artefactId.map(id -> "&artefact=" + encoded(id)).orElse("") + pin.name().map(name -> "&" + name + "=" + encoded(pin.value().orElseThrow())).orElse("") + more;
    return query.isEmpty() ? "" : "?" + query.substring(1);
  }

  /** UTF-8 with every byte outside RFC 3986's unreserved set and {@code /} percent-encoded: safe in a path, a query and a header. */
  static String encoded(String text) {
    StringBuilder encoded = new StringBuilder();
    for (byte b : text.getBytes(StandardCharsets.UTF_8)) {
      char c = (char) (b & 0xff);
      if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || "-._~/".indexOf(c) >= 0) {
        encoded.append(c);
      } else {
        encoded.append('%').append(Character.toUpperCase(Character.forDigit(c >> 4, 16))).append(Character.toUpperCase(Character.forDigit(c & 15, 16)));
      }
    }
    return encoded.toString();
  }
}
