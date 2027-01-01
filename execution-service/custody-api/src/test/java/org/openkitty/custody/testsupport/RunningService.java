package org.openkitty.custody.testsupport;

import org.openkitty.custody.config.CustodyApplication;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.ByteArrayOutputStream;
import java.io.PrintStream;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.concurrent.CopyOnWriteArrayList;
import org.openkitty.custody.launch.Launcher;
import org.openkitty.custody.launch.Launcher.Prepared;
import org.openkitty.custody.launch.ServiceRuntime;
import org.openkitty.custody.launch.StateDirectory;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** The real application, started through the launcher on a repository and a state directory, and driven over HTTP. */
public final class RunningService implements AutoCloseable {

  public static final JsonMapper JSON = JsonMapper.builder().build();

  public final Path stateDir;
  public final JsonNode endpoint;
  public final int port;
  public final String token;
  private final List<Integer> exits;
  private final ServiceRuntime runtime;
  private final HttpClient client = HttpClient.newHttpClient();

  private RunningService(Path stateDir, ServiceRuntime runtime, List<Integer> exits) throws Exception {
    this.stateDir = stateDir;
    this.exits = exits;
    this.runtime = runtime;
    this.endpoint = JSON.readTree(Files.readAllBytes(stateDir.resolve(StateDirectory.ENDPOINT)));
    this.port = endpoint.get("port").asInt();
    this.token = endpoint.get("token").asString();
  }

  public static RunningService start(Path root, Path stateDir, String... more) throws Exception {
    String[] argv = new String[4 + more.length + 1];
    argv[0] = "serve";
    argv[1] = "--root";
    argv[2] = root.toString();
    argv[3] = "--state-dir";
    argv[4] = stateDir.toString();
    System.arraycopy(more, 0, argv, 5, more.length);
    ByteArrayOutputStream err = new ByteArrayOutputStream();
    Prepared prepared = Launcher.prepare(argv, new PrintStream(err, true, StandardCharsets.UTF_8));
    assertThat(prepared.launch()).as(err.toString(StandardCharsets.UTF_8)).isPresent();
    CopyOnWriteArrayList<Integer> exits = new CopyOnWriteArrayList<>();
    return new RunningService(stateDir, CustodyApplication.start(CustodyApplication.runtime(prepared.launch().get(), exits::add, code -> {})), exits);
  }

  /** The codes the service asked the process to exit with. */
  public List<Integer> exitCodes() {
    return exits;
  }

  public String url(String path) {
    return "http://127.0.0.1:" + port + "/api/v1" + path;
  }

  public static String q(String value) {
    return URLEncoder.encode(value, StandardCharsets.UTF_8);
  }

  /** A GET with the token; {@code headers} are name, value pairs added to it. The answer is checked against the contract. */
  public HttpResponse<String> get(String path, String... headers) throws Exception {
    HttpRequest.Builder request = HttpRequest.newBuilder(URI.create(url(path))).header("Authorization", "Bearer " + token);
    for (int i = 0; i < headers.length; i += 2) {
      request.header(headers[i], headers[i + 1]);
    }
    return send(request.build());
  }

  /** A POST of a JSON body with the token; {@code headers} are name, value pairs added to it. The answer is checked against the contract. */
  public HttpResponse<String> post(String path, String json, String... headers) throws Exception {
    HttpRequest.Builder request =
        HttpRequest.newBuilder(URI.create(url(path)))
            .header("Authorization", "Bearer " + token)
            .header("Content-Type", "application/json")
            .POST(HttpRequest.BodyPublishers.ofString(json, StandardCharsets.UTF_8));
    for (int i = 0; i < headers.length; i += 2) {
      request.header(headers[i], headers[i + 1]);
    }
    return send(request.build());
  }

  /** Any request; the answer is checked against the contract: an undocumented status, content type, code or field fails. */
  public HttpResponse<String> send(HttpRequest request) throws Exception {
    HttpResponse<String> response = client.send(request, HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
    String target = request.uri().getRawPath().replaceFirst("^/api/v1", "") + (request.uri().getRawQuery() == null ? "" : "?" + request.uri().getRawQuery());
    ContractValidator.packaged().check(request.method(), target, response.statusCode(), response.headers().firstValue("Content-Type"), response.body());
    return response;
  }

  public JsonNode json(String path) throws Exception {
    HttpResponse<String> response = get(path);
    assertThat(response.statusCode()).as(response.body()).isEqualTo(200);
    return JSON.readTree(response.body());
  }

  /** Follows a link as the service wrote it: the {@code href} of a {@code _links} entry, used as given. */
  public HttpResponse<String> follow(JsonNode link) throws Exception {
    assertThat(link).as("the link to follow").isNotNull();
    String href = link.get("href").asString();
    assertThat(href).startsWith("/api/v1");
    return get(href.substring("/api/v1".length()));
  }

  public JsonNode followJson(JsonNode link) throws Exception {
    HttpResponse<String> response = follow(link);
    assertThat(response.statusCode()).as(response.body()).isEqualTo(200);
    return JSON.readTree(response.body());
  }

  /** The problem a GET is answered with: its status is checked, its body returned. Its shape is the contract's to check. */
  public JsonNode problem(int status, String path) throws Exception {
    HttpResponse<String> response = get(path);
    assertThat(response.statusCode()).as(response.body()).isEqualTo(status);
    return JSON.readTree(response.body());
  }

  @Override
  public void close() {
    runtime.end();
  }
}
