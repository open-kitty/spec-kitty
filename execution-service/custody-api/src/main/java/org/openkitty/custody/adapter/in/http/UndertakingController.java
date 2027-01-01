package org.openkitty.custody.adapter.in.http;

import java.nio.charset.StandardCharsets;
import java.util.Map;
import org.openkitty.custody.application.port.in.UndertakingCustody;
import org.openkitty.custody.application.port.out.WorkingTrees;
import org.openkitty.custody.application.port.in.UndertakingCustody.Selector;
import org.openkitty.custody.adapter.in.http.Hrefs.Pin;
import java.util.Optional;
import java.util.Objects;
import org.openkitty.custody.domain.CustodyException;
import org.openkitty.custody.domain.CustodyException.Code;
import org.openkitty.custody.domain.Model.Content;
import org.openkitty.custody.domain.Model.MaterialState;
import org.openkitty.custody.domain.Model.Source;
import org.openkitty.custody.adapter.in.http.Problems.ParameterInvalid;
import jakarta.servlet.http.HttpServletRequest;
import java.io.IOException;
import java.time.Duration;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;
import org.openkitty.custody.adapter.in.http.Problems.TooManyWrites;
import org.openkitty.custody.application.port.out.MaterialWriter;
import org.openkitty.custody.domain.Model.RevisionReceipt;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpHeaders;
import org.springframework.web.HttpMediaTypeNotSupportedException;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/**
 * The undertaking and artefact routes of the contract. Parameters arrive as text, so each is refused with the contract's own
 * code. Every route reads, but the one that records a revision, which an instance started without writes refuses.
 */
@RestController
@RequestMapping("/api/v1/undertakings")
class UndertakingController {

  private static final int DEFAULT_PAGE = 50;
  private static final int MAX_PAGE = 200;
  private static final int MAX_CURSOR = 128;
  private static final int MAX_HANDLE = 128;

  /** How many revisions are received and recorded at once. Each holds its body (up to 8 MiB) and what is parsed from it. */
  static final int WRITES_AT_ONCE = 2;

  /** How long a further one waits for its turn before it is answered {@code too_many_writes}, unread. */
  static final Duration ADMISSION_WAIT = Duration.ofSeconds(2);

  private final UndertakingCustody custody;
  private final Semaphore receiving = new Semaphore(WRITES_AT_ONCE, true);

  UndertakingController(UndertakingCustody custody) {
    this.custody = Objects.requireNonNull(custody, "custody");
  }

  /** A request that names a workspace is refused outright when working drafts are off, whatever else it names. */
  private Selector selector(String ref, String revision, String workspace) {
    if (workspace != null && !custody.workingDrafts()) {
      throw WorkingTrees.disabled();
    }
    return new Selector(Optional.ofNullable(ref), Optional.ofNullable(revision), Optional.ofNullable(workspace));
  }

  @GetMapping
  Map<String, Object> list(
      @RequestParam(required = false) String pageSize,
      @RequestParam(required = false) String pageCursor,
      @RequestParam(required = false) String handle) {
    if (pageCursor != null && (pageCursor.isEmpty() || pageCursor.length() > MAX_CURSOR)) {
      throw CustodyException.of(Code.PAGE_CURSOR_INVALID, "the cursor is not one this service issued");
    }
    if (handle != null && (handle.isEmpty() || handle.length() > MAX_HANDLE || handle.chars().anyMatch(Character::isISOControl))) {
      throw new ParameterInvalid("handle is 1 to " + MAX_HANDLE + " characters, none of them a control character");
    }
    int size = bounded("pageSize", pageSize);
    Optional<String> cursor = Optional.ofNullable(pageCursor);
    return Bodies.page(custody.undertakings(size, cursor, Optional.ofNullable(handle)), size, cursor, custody.workingDrafts(), custody.writeTargets());
  }

  @GetMapping("/{undertakingId}")
  Map<String, Object> get(@PathVariable String undertakingId) {
    return Bodies.detail(custody.undertaking(undertakingId), custody.workingDrafts(), custody.writeTargets());
  }

  @GetMapping("/{undertakingId}/artefacts")
  Map<String, Object> artefacts(
      @PathVariable String undertakingId,
      @RequestParam(required = false) String ref,
      @RequestParam(required = false) String revision,
      @RequestParam(required = false) String workspace) {
    Selector selector = selector(ref, revision, workspace);
    return Bodies.listing(custody.artefacts(undertakingId, selector), selector, custody.workingDrafts(), custody.writeTargets());
  }

  @GetMapping("/{undertakingId}/expectations")
  Map<String, Object> expectations(
      @PathVariable String undertakingId,
      @RequestParam(required = false) String ref,
      @RequestParam(required = false) String revision,
      @RequestParam(required = false) String workspace) {
    Selector selector = selector(ref, revision, workspace);
    if (workspace != null) {
      throw CustodyException.of(Code.SELECTOR_CONFLICT, "expectations are those of the current source, of a ref or of a revision; a workspace has none");
    }
    return Bodies.expectations(custody.expectations(undertakingId, selector), selector);
  }

  @GetMapping("/{undertakingId}/artefacts/content")
  ResponseEntity<byte[]> content(
      @PathVariable String undertakingId,
      @RequestParam(required = false) String artefact,
      @RequestParam(required = false) String ref,
      @RequestParam(required = false) String revision,
      @RequestParam(required = false) String workspace,
      @RequestHeader(value = HttpHeaders.IF_NONE_MATCH, required = false) String ifNoneMatch) {
    Content content = custody.content(undertakingId, required(artefact), selector(ref, revision, workspace));
    Source source = content.source();
    String etag = "\"" + content.contentHash() + "\"";
    HttpHeaders headers = new HttpHeaders();
    headers.set(HttpHeaders.ETAG, etag);
    headers.set(HttpHeaders.LINK, links(content));
    headers.set("Custody-State", source.state().wire());
    headers.set("Custody-Revision", source.revision());
    source.ref().ifPresent(named -> headers.set("Custody-Ref", Hrefs.encoded(named)));
    headers.set("Custody-Selection", source.selection().wire());
    headers.set("Custody-Content-Hash", content.contentHash());
    source.workspace().ifPresent(place -> headers.set("Custody-Workspace", place));
    headers.set("X-Content-Type-Options", "nosniff");
    headers.setCacheControl("no-cache");
    if (ETags.matches(ifNoneMatch, etag)) {
      return ResponseEntity.status(HttpStatus.NOT_MODIFIED).headers(headers).build();
    }
    return ResponseEntity.ok().headers(headers).contentType(MediaType.parseMediaType(content.mediaType() + ";charset=utf-8")).body(content.bytes());
  }

  /** The RFC 8288 links of a content answer: the listing it belongs to and, for committed material, its revisions. */
  private static String links(Content content) {
    Pin pin = Pin.of(content.source());
    String up = "<" + Hrefs.artefacts(content.undertakingId(), pin) + ">; rel=\"up\"";
    return content.source().state() == MaterialState.WORKING
        ? up
        : up + ", <" + Hrefs.revisions(content.undertakingId(), content.artefactId(), pin) + ">; rel=\"revisions\"";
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
    Selector selector = selector(ref, revision, workspace);
    if (workspace != null) {
      throw CustodyException.of(Code.SELECTOR_CONFLICT, "revisions are those of the current source, of a ref or of a revision; a workspace has none");
    }
    int size = bounded("limit", limit);
    Optional<String> from = Optional.ofNullable(after);
    return Bodies.revisions(custody.revisions(undertakingId, required(artefact), selector, size, from), selector, size, from);
  }

  @GetMapping("/{undertakingId}/workspaces")
  Map<String, Object> workspaces(@PathVariable String undertakingId) {
    return Bodies.workspaces(custody.workspaces(undertakingId));
  }

  /**
   * Records a revision. The body is read here, whole and bounded, and taken apart strictly: a member the contract does not
   * name, a member of another type and a second document are refused, so that nothing a consumer wrote is passed over.
   */
  @PostMapping("/{undertakingId}/revisions")
  ResponseEntity<Map<String, Object>> record(@PathVariable String undertakingId, HttpServletRequest request) throws IOException, HttpMediaTypeNotSupportedException {
    if (!custody.writes()) {
      throw MaterialWriter.disabled(); // whatever else the request is: this instance records nothing
    }
    // A query, and a parameter written into the path (;name=value), which the routing passes over without a word.
    if (request.getQueryString() != null || (request.getRequestURI() != null && request.getRequestURI().indexOf(';') >= 0)) {
      throw new ParameterInvalid("a revision is recorded from the body of the request; the address takes no parameter");
    }
    String contentType = request.getContentType();
    if (contentType == null || !isJson(contentType)) {
      throw new HttpMediaTypeNotSupportedException("the body is application/json");
    }
    // A body is held whole, and so is what is made of it, until its revision is recorded: only so many at once.
    boolean admitted;
    try {
      admitted = receiving.tryAcquire(ADMISSION_WAIT.toMillis(), TimeUnit.MILLISECONDS);
    } catch (InterruptedException stopping) {
      Thread.currentThread().interrupt();
      admitted = false;
    }
    if (!admitted) {
      throw new TooManyWrites();
    }
    RevisionReceipt receipt;
    try {
      receipt = custody.record(undertakingId, RevisionBodies.parse(RevisionBodies.read(request.getInputStream(), request.getContentLengthLong())));
    } finally {
      receiving.release();
    }
    return ResponseEntity.status(HttpStatus.CREATED)
        .header(HttpHeaders.LOCATION, Hrefs.artefacts(receipt.undertakingId(), Pin.revision(receipt.revision())))
        .cacheControl(CacheControl.noStore())
        .body(Bodies.receipt(receipt));
  }

  private static boolean isJson(String contentType) {
    try {
      MediaType given = MediaType.parseMediaType(contentType);
      return given.equalsTypeAndSubtype(MediaType.APPLICATION_JSON) && (given.getCharset() == null || StandardCharsets.UTF_8.equals(given.getCharset()));
    } catch (RuntimeException unreadable) {
      return false;
    }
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
}
