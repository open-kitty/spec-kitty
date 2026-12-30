package org.openkitty.custody.adapter.in.http;

import java.util.Objects;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.List;
import org.openkitty.custody.launch.ServiceRuntime;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.web.filter.OncePerRequestFilter;
import tools.jackson.databind.json.JsonMapper;

/**
 * The guards of LAUNCH.md "Requests", in order: the Host, Origin and Sec-Fetch-Site guard (403 {@code request_refused}),
 * then the bearer token, compared in constant time (401 {@code token_invalid}). An admitted request counts as activity for
 * the idle timeout and as a read the drain waits for; a draining service answers only {@code /health} and {@code /shutdown}.
 */
public class RequestGuardFilter extends OncePerRequestFilter {

  private static final String SCHEME = "Bearer ";

  private final ServiceRuntime runtime;
  private final JsonMapper mapper;

  public RequestGuardFilter(ServiceRuntime runtime, JsonMapper mapper) {
    this.runtime = Objects.requireNonNull(runtime, "runtime");
    this.mapper = Objects.requireNonNull(mapper, "mapper");
  }

  @Override
  protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain) throws ServletException, IOException {
    if (!sameMachineCaller(request)) {
      refuse(response, HttpStatus.FORBIDDEN, Problems.REQUEST_REFUSED, null);
      return;
    }
    if (!authorized(request)) {
      response.setHeader("WWW-Authenticate", "Bearer");
      refuse(response, HttpStatus.UNAUTHORIZED, Problems.TOKEN_INVALID, "the bearer token of the endpoint file is required");
      return;
    }
    String path = request.getRequestURI();
    if (runtime.draining() && !(path.endsWith("/health") || path.endsWith("/shutdown"))) {
      refuse(response, HttpStatus.SERVICE_UNAVAILABLE, Problems.SERVICE_DRAINING, "the service is stopping");
      return;
    }
    // A parameter given twice has no one value; the service does not pick.
    if (request.getParameterMap().values().stream().anyMatch(values -> values.length > 1)) {
      refuse(response, HttpStatus.BAD_REQUEST, Problems.PARAMETER_INVALID, "a query parameter is given more than once");
      return;
    }
    runtime.enter();
    try {
      chain.doFilter(request, response);
    } finally {
      runtime.leave();
    }
  }

  /** A browser page cannot pass: it sends an Origin or a Sec-Fetch-Site, and a rebound name is not this Host. */
  private boolean sameMachineCaller(HttpServletRequest request) {
    int port = runtime.port();
    String host = request.getHeader("Host");
    if (port < 0 || host == null || !(host.equals("127.0.0.1:" + port) || host.equals("localhost:" + port))) {
      return false;
    }
    if (request.getHeader("Origin") != null) {
      return false;
    }
    String site = request.getHeader("Sec-Fetch-Site");
    return site == null || site.equals("none");
  }

  private boolean authorized(HttpServletRequest request) {
    List<String> values = Collections.list(request.getHeaders("Authorization"));
    if (values.size() != 1 || !values.get(0).regionMatches(true, 0, SCHEME, 0, SCHEME.length())) {
      return false;
    }
    return runtime.tokenMatches(values.get(0).substring(SCHEME.length()));
  }

  private void refuse(HttpServletResponse response, HttpStatus status, String code, String detail) throws IOException {
    byte[] body = (mapper.writeValueAsString(Problems.body(status, code, detail)) + "\n").getBytes(StandardCharsets.UTF_8);
    response.setStatus(status.value());
    response.setContentType(MediaType.APPLICATION_PROBLEM_JSON_VALUE);
    response.setContentLength(body.length);
    response.getOutputStream().write(body);
    response.flushBuffer();
  }
}
