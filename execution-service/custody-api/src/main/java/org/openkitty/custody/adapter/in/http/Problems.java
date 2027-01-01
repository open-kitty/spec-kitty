package org.openkitty.custody.adapter.in.http;

import jakarta.servlet.RequestDispatcher;
import jakarta.servlet.http.HttpServletRequest;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.openkitty.custody.domain.CustodyException;
import org.openkitty.custody.domain.Model.DraftConflict;
import org.openkitty.custody.domain.Model.Holder;
import org.openkitty.custody.application.port.out.MaterialStore.MaterialMissing;
import org.openkitty.custody.application.port.out.MaterialStore.StoreUnavailable;
import org.springframework.boot.webmvc.error.ErrorController;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.ErrorResponse;
import org.springframework.web.HttpRequestMethodNotSupportedException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.servlet.NoHandlerFoundException;
import org.springframework.web.servlet.resource.NoResourceFoundException;

/** Every non-2xx body is an RFC 9457 problem with a stable {@code code}. No problem carries a host path or an exception's text. */
public final class Problems {

  public static final String REQUEST_REFUSED = "request_refused";
  public static final String TOKEN_INVALID = "token_invalid";
  public static final String SERVICE_DRAINING = "service_draining";
  public static final String PARAMETER_INVALID = "parameter_invalid";
  public static final String TOO_MANY_WRITES = "too_many_writes";

  private Problems() {}

  public static Map<String, Object> body(HttpStatus status, String code, String detail) {
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("type", "about:blank");
    body.put("title", status.getReasonPhrase());
    body.put("status", status.value());
    if (detail != null) {
      body.put("detail", detail);
    }
    body.put("code", code);
    return body;
  }

  static ResponseEntity<Map<String, Object>> problem(HttpStatus status, String code, String detail) {
    return ResponseEntity.status(status).contentType(MediaType.APPLICATION_PROBLEM_JSON).body(body(status, code, detail));
  }

  /** A request parameter that is not what the contract's schema says, where the contract names no narrower code. */
  static final class ParameterInvalid extends RuntimeException {
    private static final long serialVersionUID = 1L;

    ParameterInvalid(String detail) {
      super(detail);
    }
  }

  /** More revisions are being received at once than the service takes; this one was not read. */
  static final class TooManyWrites extends RuntimeException {
    private static final long serialVersionUID = 1L;

    TooManyWrites() {
      super("too many revisions are being received at once; this one was not read and nothing was written. Try again");
    }
  }

  static HttpStatus statusOf(CustodyException.Code code) {
    return switch (code) {
      case REVISION_INVALID, REF_INVALID, ARTEFACT_INVALID, PAGE_CURSOR_INVALID, SELECTOR_CONFLICT, REQUEST_INVALID -> HttpStatus.BAD_REQUEST;
      case ARTEFACT_REFUSED, WORKING_DRAFTS_DISABLED, WRITES_DISABLED, REF_PROTECTED, REF_NOT_WRITABLE, ARTEFACT_NOT_WRITABLE -> HttpStatus.FORBIDDEN;
      case UNDERTAKING_NOT_FOUND, ARTEFACT_NOT_FOUND, REVISION_UNAVAILABLE, REF_NOT_FOUND, WORKSPACE_NOT_FOUND -> HttpStatus.NOT_FOUND;
      case UNDERTAKING_SOURCE_AMBIGUOUS, REVISION_CONFLICT, NOTHING_TO_RECORD, WORKING_PLACE_BUSY, WORKSPACE_NOT_ON_REF, DRAFT_CONFLICT, STORE_BUSY -> HttpStatus.CONFLICT;
      case ARTEFACT_TOO_LARGE, REQUEST_TOO_LARGE -> HttpStatus.CONTENT_TOO_LARGE;
      case ARTEFACT_NOT_TEXT -> HttpStatus.UNSUPPORTED_MEDIA_TYPE;
      case CONTENT_INACCESSIBLE, REPOSITORY_UNAVAILABLE -> HttpStatus.SERVICE_UNAVAILABLE;
    };
  }

  @RestControllerAdvice
  static class Advice {

    @ExceptionHandler(CustodyException.class)
    ResponseEntity<Map<String, Object>> custody(CustodyException refusal) {
      HttpStatus status = statusOf(refusal.code());
      Map<String, Object> body = body(status, refusal.code().wire(), refusal.getMessage());
      refusal.reason().ifPresent(reason -> body.put("reason", reason));
      // Where the branch is now: what a refused write reads again before it decides anew.
      refusal.currentRevision().ifPresent(tip -> body.put("currentRevision", tip));
      // Which working places hold a draft of which artefacts: what the consumer publishes, or knowingly leaves.
      if (refusal.code() == CustodyException.Code.DRAFT_CONFLICT) {
        body.put("drafts", refusal.drafts().stream().map(Advice::draft).toList());
      }
      // Each candidate links to the artefacts as that branch holds them: the way on from an ambiguous source.
      refusal.undertakingId().ifPresent(id -> body.put("candidates", refusal.candidates().stream().map(candidate -> Bodies.holder(id, candidate)).toList()));
      return ResponseEntity.status(status).contentType(MediaType.APPLICATION_PROBLEM_JSON).body(body);
    }

    private static Map<String, Object> draft(DraftConflict conflict) {
      Map<String, Object> body = new LinkedHashMap<>();
      body.put("workspaceId", conflict.workspaceId());
      body.put("artefacts", conflict.artefacts());
      return body;
    }

    @ExceptionHandler(TooManyWrites.class)
    ResponseEntity<Map<String, Object>> tooMany(TooManyWrites busy) {
      return problem(HttpStatus.TOO_MANY_REQUESTS, TOO_MANY_WRITES, busy.getMessage());
    }

    @ExceptionHandler(ParameterInvalid.class)
    ResponseEntity<Map<String, Object>> parameter(ParameterInvalid invalid) {
      return problem(HttpStatus.BAD_REQUEST, PARAMETER_INVALID, invalid.getMessage());
    }

    @ExceptionHandler(MaterialMissing.class)
    ResponseEntity<Map<String, Object>> missing(MaterialMissing missing) {
      return problem(HttpStatus.SERVICE_UNAVAILABLE, "content_inaccessible", "the repository names an object and cannot supply it");
    }

    @ExceptionHandler(StoreUnavailable.class)
    ResponseEntity<Map<String, Object>> unavailable(StoreUnavailable unavailable) {
      return problem(HttpStatus.SERVICE_UNAVAILABLE, "repository_unavailable", "the repository cannot be read");
    }

    @ExceptionHandler({NoHandlerFoundException.class, NoResourceFoundException.class})
    ResponseEntity<Map<String, Object>> noRoute(Exception unknown) {
      return problem(HttpStatus.NOT_FOUND, "not_found", "no such route");
    }

    @ExceptionHandler(HttpRequestMethodNotSupportedException.class)
    ResponseEntity<Map<String, Object>> method(HttpRequestMethodNotSupportedException unsupported) {
      return problem(HttpStatus.METHOD_NOT_ALLOWED, "method_not_allowed", null);
    }

    @ExceptionHandler(Exception.class)
    ResponseEntity<Map<String, Object>> other(Exception failure) {
      // What Spring itself refuses about a request (a header it cannot accept, a body nobody asked for) keeps its status.
      if (failure instanceof ErrorResponse refusal && refusal.getStatusCode().is4xxClientError()) {
        HttpStatus status = HttpStatus.resolve(refusal.getStatusCode().value());
        return problem(status == null ? HttpStatus.BAD_REQUEST : status, "bad_request", null);
      }
      // The failure's text may name a path; it goes to the log by its type only.
      org.slf4j.LoggerFactory.getLogger(Problems.class).error("request failed: {}", failure.getClass().getName());
      return problem(HttpStatus.INTERNAL_SERVER_ERROR, "internal_error", null);
    }
  }

  /** What the container itself refuses (a malformed request, an unmapped error) is answered as a problem too. */
  @RestController
  static class Errors implements ErrorController {

    @RequestMapping("${server.error.path:/error}")
    ResponseEntity<Map<String, Object>> error(HttpServletRequest request) {
      Object code = request.getAttribute(RequestDispatcher.ERROR_STATUS_CODE);
      HttpStatus status = code instanceof Integer value ? HttpStatus.resolve(value) : HttpStatus.NOT_FOUND;
      if (status == null) {
        status = HttpStatus.INTERNAL_SERVER_ERROR;
      }
      return problem(status, status == HttpStatus.NOT_FOUND ? "not_found" : status.is4xxClientError() ? "bad_request" : "internal_error", null);
    }
  }
}
