package org.openkitty.custody.config;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import org.apache.catalina.connector.Request;
import org.apache.catalina.connector.Response;
import org.apache.catalina.valves.ErrorReportValve;

/**
 * What the server answers when it refuses a request before the application sees it: a request target it cannot decode,
 * an encoded slash, a header too large. Tomcat's own answer is an HTML page that names the server; this one is the
 * contract's problem for a 400 ({@code bad_request}) and an empty body for any other status. It says nothing of the
 * request and nothing of the server.
 */
public final class UnreadableRequestValve extends ErrorReportValve {

  private static final byte[] BAD_REQUEST =
      "{\"type\":\"about:blank\",\"title\":\"Bad Request\",\"status\":400,\"detail\":\"the request could not be read\",\"code\":\"bad_request\"}".getBytes(StandardCharsets.UTF_8);

  public UnreadableRequestValve() {
    setShowReport(false);
    setShowServerInfo(false);
  }

  @Override
  protected void report(Request request, Response response, Throwable throwable) {
    if (response.getStatus() < 400 || response.getContentWritten() > 0 || !response.setErrorReported()) {
      return;
    }
    if (response.getStatus() != 400) {
      return;
    }
    try {
      response.setContentType("application/problem+json");
      response.setContentLength(BAD_REQUEST.length);
      response.getOutputStream().write(BAD_REQUEST);
    } catch (IOException | IllegalStateException unwritable) {
      // the status stands without a body
    }
  }
}
