package org.openkitty.custody.api.http;

import java.nio.charset.StandardCharsets;
import java.util.Map;
import org.openkitty.custody.Custody;
import org.openkitty.custody.Custody.Selector;
import org.openkitty.custody.CustodyException;
import org.openkitty.custody.CustodyException.Code;
import org.openkitty.custody.Model.Content;
import org.openkitty.custody.Model.Source;
import org.openkitty.custody.api.http.Problems.ParameterInvalid;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/** The undertaking and artefact routes of the contract. Parameters arrive as text, so each is refused with the contract's own code. */
@RestController
@RequestMapping("/api/v1/undertakings")
class UndertakingController {

  private static final int DEFAULT_PAGE = 50;
  private static final int MAX_PAGE = 200;
  private static final int MAX_CURSOR = 128;

  private final Custody custody;

  UndertakingController(Custody custody) {
    this.custody = custody;
  }

  @GetMapping
  Map<String, Object> list(@RequestParam(required = false) String pageSize, @RequestParam(required = false) String pageCursor) {
    if (pageCursor != null && (pageCursor.isEmpty() || pageCursor.length() > MAX_CURSOR)) {
      throw CustodyException.of(Code.PAGE_CURSOR_INVALID, "the cursor is not one this service issued");
    }
    return Bodies.page(custody.undertakings(bounded("pageSize", pageSize), pageCursor));
  }

  @GetMapping("/{undertakingId}")
  Map<String, Object> get(@PathVariable String undertakingId) {
    return Bodies.detail(custody.undertaking(undertakingId));
  }

  @GetMapping("/{undertakingId}/artefacts")
  Map<String, Object> artefacts(
      @PathVariable String undertakingId,
      @RequestParam(required = false) String ref,
      @RequestParam(required = false) String revision,
      @RequestParam(required = false) String workspace) {
    return Bodies.listing(custody.artefacts(undertakingId, new Selector(ref, revision, workspace)));
  }

  @GetMapping("/{undertakingId}/artefacts/content")
  ResponseEntity<byte[]> content(
      @PathVariable String undertakingId,
      @RequestParam(required = false) String artefact,
      @RequestParam(required = false) String ref,
      @RequestParam(required = false) String revision,
      @RequestParam(required = false) String workspace,
      @RequestHeader(value = HttpHeaders.IF_NONE_MATCH, required = false) String ifNoneMatch) {
    Content content = custody.content(undertakingId, required(artefact), new Selector(ref, revision, workspace));
    Source source = content.source();
    String etag = "\"" + content.contentHash() + "\"";
    HttpHeaders headers = new HttpHeaders();
    headers.set(HttpHeaders.ETAG, etag);
    headers.set("Custody-State", source.state().wire());
    headers.set("Custody-Revision", source.revision());
    if (source.ref() != null) {
      headers.set("Custody-Ref", percentEncoded(source.ref()));
    }
    headers.set("Custody-Selection", source.selection().wire());
    headers.set("Custody-Content-Hash", content.contentHash());
    if (source.workspace() != null) {
      headers.set("Custody-Workspace", source.workspace());
    }
    headers.set("X-Content-Type-Options", "nosniff");
    headers.setCacheControl("no-cache");
    if (matches(ifNoneMatch, etag)) {
      return ResponseEntity.status(HttpStatus.NOT_MODIFIED).headers(headers).build();
    }
    return ResponseEntity.ok().headers(headers).contentType(MediaType.parseMediaType(content.mediaType() + ";charset=utf-8")).body(content.bytes());
  }

  @GetMapping("/{undertakingId}/artefacts/revisions")
  Map<String, Object> revisions(
      @PathVariable String undertakingId,
      @RequestParam(required = false) String artefact,
      @RequestParam(required = false) String ref,
      @RequestParam(required = false) String revision,
      @RequestParam(required = false) String workspace,
      @RequestParam(required = false) String limit,
      @RequestParam(required = false) String after) {
    if (revision != null || workspace != null) {
      throw CustodyException.of(Code.SELECTOR_CONFLICT, "revisions are those of the current source or of a ref; revision and workspace do not apply");
    }
    return Bodies.revisions(custody.revisions(undertakingId, required(artefact), ref, bounded("limit", limit), after));
  }

  @GetMapping("/{undertakingId}/workspaces")
  Map<String, Object> workspaces(@PathVariable String undertakingId) {
    return Bodies.workspaces(custody.workspaces(undertakingId));
  }

  /** A header value is ASCII: a ref name is sent as UTF-8 with every byte outside RFC 3986's unreserved set and {@code /} percent-encoded. */
  static String percentEncoded(String ref) {
    StringBuilder encoded = new StringBuilder();
    for (byte b : ref.getBytes(StandardCharsets.UTF_8)) {
      char c = (char) (b & 0xff);
      if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || "-._~/".indexOf(c) >= 0) {
        encoded.append(c);
      } else {
        encoded.append('%').append(Character.toUpperCase(Character.forDigit(c >> 4, 16))).append(Character.toUpperCase(Character.forDigit(c & 15, 16)));
      }
    }
    return encoded.toString();
  }

  private static String required(String artefact) {
    if (artefact == null) {
      throw CustodyException.of(Code.ARTEFACT_INVALID, "the artefact parameter is required");
    }
    return artefact;
  }

  private static int bounded(String name, String value) {
    if (value == null) {
      return DEFAULT_PAGE;
    }
    try {
      int number = Integer.parseInt(value);
      if (number >= 1 && number <= MAX_PAGE) {
        return number;
      }
    } catch (NumberFormatException notANumber) {
      // falls through
    }
    throw new ParameterInvalid(name + " is a whole number from 1 to " + MAX_PAGE);
  }

  private static boolean matches(String ifNoneMatch, String etag) {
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
