package org.openkitty.custody.launch;

import org.openkitty.custody.testsupport.GitFixture;
import org.openkitty.custody.testsupport.ContractValidator;
import org.openkitty.custody.testsupport.RunningService;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.ByteArrayOutputStream;
import java.io.PrintStream;
import java.net.URI;
import java.net.http.HttpRequest;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.PosixFilePermissions;
import java.time.Duration;
import java.util.Map;
import org.eclipse.jgit.internal.storage.file.FileRepository;
import org.eclipse.jgit.lib.Repository;
import org.eclipse.jgit.storage.file.FileRepositoryBuilder;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.openkitty.custody.launch.Launcher.Prepared;
import tools.jackson.databind.JsonNode;

/** The process contract of LAUNCH.md: exit codes, the state directory, the endpoint file and the stop. */
class LauncherTest {

  @TempDir Path temp;

  private final ByteArrayOutputStream err = new ByteArrayOutputStream();

  private Prepared prepare(String... argv) {
    return Launcher.prepare(argv, new PrintStream(err, true, StandardCharsets.UTF_8));
  }

  private String stderr() {
    return err.toString(StandardCharsets.UTF_8);
  }

  private Path repository(String name) throws Exception {
    Path root = Files.createDirectory(temp.resolve(name));
    try (GitFixture git = GitFixture.init(root)) {
      git.commit("refs/heads/main", null, Map.of("README.md", "hello\n"));
    }
    return root;
  }

  @Test
  void anyOtherCommandLineExits2AndPublishesNothing() throws Exception {
    Path root = repository("repo");
    Path state = temp.resolve("state");
    for (String[] argv :
        new String[][] {
          {},
          {"run", "--root", root.toString(), "--state-dir", state.toString()},
          {"serve", "--root", root.toString()},
          {"serve", "--root", "relative", "--state-dir", state.toString()},
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--server.address=0.0.0.0"},
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--idle-timeout", "0"},
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--idle-timeout", "31536001"},
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--idle-timeout", "9223372036854775807"},
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--idle-timeout", "99999999999999999999999"},
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--idle-timeout", "-5"},
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--storage-dir", state.toString()},
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--working-drafts", "--working-drafts"},
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--working-drafts", "true"},
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--writes", "--writes"},
          // The switches that shape writing mean nothing without it, and a launcher that gives them is told so.
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--write-default-branch"},
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--protected-ref", "refs/heads/main"},
          // A protected ref is a full local branch name: a short name or a pattern would protect nothing.
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--writes", "--protected-ref", "main"},
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--writes", "--protected-ref", "refs/heads/release/*"},
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--writes", "--protected-ref", "refs/remotes/origin/main"},
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--writes", "--protected-ref", "refs/heads/a/.b"},
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--writes", "--protected-ref", "refs/heads/a.lock/b"},
        }) {
      Prepared prepared = prepare(argv);
      assertThat(prepared.launch()).isEmpty();
      assertThat(prepared.exitCode()).as(String.join(" ", argv)).isEqualTo(2);
    }
    assertThat(stderr()).contains("usage: undertaking-custody-api serve");
    assertThat(state).doesNotExist();
  }

  @Test
  void aRootThatIsNoRepositoryOrIsALinkedWorkingTreeExits1() throws Exception {
    Path plain = Files.createDirectory(temp.resolve("plain"));
    assertThat(prepare("serve", "--root", plain.toString(), "--state-dir", temp.resolve("s1").toString()).exitCode()).isEqualTo(1);

    Path root = repository("repo");
    Path linked;
    try (GitFixture git = GitFixture.init(root)) {
      linked = git.linkedWorktree(temp.resolve("linked"), "main");
    }
    assertThat(prepare("serve", "--root", linked.toString(), "--state-dir", temp.resolve("s2").toString()).exitCode()).isEqualTo(1);
    assertThat(stderr()).contains("linked working tree").doesNotContain(temp.toString());
  }

  @Test
  void aStateDirectoryOthersCanReachOrThatIsALinkExits1() throws Exception {
    Path root = repository("repo");
    Path open = Files.createDirectory(temp.resolve("open"), PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rwxr-xr-x")));
    assertThat(prepare("serve", "--root", root.toString(), "--state-dir", open.toString()).exitCode()).isEqualTo(1);
    Path link = Files.createSymbolicLink(temp.resolve("link"), Files.createDirectory(temp.resolve("target"), PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rwx------"))));
    assertThat(prepare("serve", "--root", root.toString(), "--state-dir", link.toString()).exitCode()).isEqualTo(1);
  }

  @Test
  void aRepositoryWhoseCheckoutsCannotAllBeSeenIsReadAndNotStartedWithWrites() throws Exception {
    Path root = repository("repo");
    try (Repository repository = new FileRepositoryBuilder().setGitDir(root.resolve(".git").toFile()).build()) {
      ((FileRepository) repository).convertRefStorage("reftable", true, false); // HEAD is no longer a file that says anything
    }
    String[] reading = {"serve", "--root", root.toString(), "--state-dir", temp.resolve("state").toString()};
    String[] writing = java.util.Arrays.copyOf(reading, reading.length + 1);
    writing[reading.length] = "--writes";

    assertThat(prepare(writing).exitCode()).isEqualTo(1);
    assertThat(stderr()).contains("extensions.refStorage").doesNotContain(temp.toString());
    Launcher.Launch launch = prepare(reading).launch().orElseThrow();
    launch.lock().close();
    launch.store().close();
  }

  @Test
  void aStateDirectoryBoundToAnotherRootExits3() throws Exception {
    Path first = repository("first");
    Path second = repository("second");
    Path state = temp.resolve("state");
    try (RunningService service = RunningService.start(first, state)) {
      assertThat(service.port).isPositive();
    }
    Prepared prepared = prepare("serve", "--root", second.toString(), "--state-dir", state.toString());
    assertThat(prepared.exitCode()).isEqualTo(3);
    assertThat(stderr().lines().findFirst().orElse("")).contains("STATE_DIR_ROOT_MISMATCH");
  }

  @Test
  void publishesTheEndpointFileServesOnLoopbackOnlyAndRemovesItOnShutdown() throws Exception {
    Path root = repository("repo");
    Path state = temp.resolve("state");
    // No property of the environment changes what the service binds (LAUNCH.md).
    System.setProperty("server.port", "18999");
    System.setProperty("server.address", "0.0.0.0");
    RunningService service;
    try {
      service = RunningService.start(root, state);
    } finally {
      System.clearProperty("server.port");
      System.clearProperty("server.address");
    }
    Path endpointFile = state.resolve("endpoint.json");
    assertThat(PosixFilePermissions.toString(Files.getPosixFilePermissions(state))).isEqualTo("rwx------");
    assertThat(PosixFilePermissions.toString(Files.getPosixFilePermissions(endpointFile))).isEqualTo("rw-------");
    JsonNode endpoint = service.endpoint;
    // The file's form is the contract's (schemas/EndpointFile.yaml); its key order is Events', which a schema cannot say.
    ContractValidator contract = ContractValidator.packaged();
    assertThat(contract.errors(ContractValidator.moduleFile("schemas/EndpointFile.yaml"), Files.readString(endpointFile, StandardCharsets.UTF_8))).isEmpty();
    assertThat(endpoint.propertyNames()).containsExactly("schema_version", "host", "port", "token", "instance_id", "pid", "protocol_versions", "started_at", "contract", "working_drafts", "writes");
    assertThat(endpoint.get("working_drafts").asBoolean()).as("drafts are off unless the launcher asks").isFalse();
    assertThat(endpoint.get("writes").asBoolean()).as("writes are off unless the launcher asks").isFalse();
    assertThat(endpoint.get("port").asInt()).isNotEqualTo(18999);
    assertThat(endpoint.get("contract").get("version").asString()).isEqualTo(contract.document().get("info").get("version").asString());

    // The embedded server works inside the state directory while it runs, owner-only.
    assertThat(PosixFilePermissions.toString(Files.getPosixFilePermissions(state.resolve("server-work")))).isEqualTo("rwx------");

    JsonNode handshake = service.json("/handshake");
    assertThat(handshake.get("instanceId").asString()).isEqualTo(endpoint.get("instance_id").asString());
    assertThat(handshake.get("repositoryId").asString()).isEqualTo(sha256(root.toRealPath().toString()));
    assertThat(handshake.get("protocolVersions").get(0).asInt()).isEqualTo(1);
    assertThat(service.json("/health").get("status").asString()).isEqualTo("ready");
    assertThat(service.get("/openapi.yaml").body()).startsWith("openapi: 3.1.0");

    // A second start on the same state directory finds the lock held: exit 0, nothing published over the first.
    Prepared second = prepare("serve", "--root", root.toString(), "--state-dir", state.toString());
    assertThat(second.launch()).isEmpty();
    assertThat(second.exitCode()).isZero();

    var shutdown = service.send(HttpRequest.newBuilder(URI.create(service.url("/shutdown"))).header("Authorization", "Bearer " + service.token).POST(HttpRequest.BodyPublishers.noBody()).build());
    assertThat(shutdown.statusCode()).isEqualTo(202);
    long deadline = System.nanoTime() + Duration.ofSeconds(10).toNanos();
    while (service.exitCodes().isEmpty() && System.nanoTime() < deadline) {
      Thread.sleep(20);
    }
    assertThat(service.exitCodes()).containsExactly(0);
    assertThat(endpointFile).doesNotExist();
    try (var left = Files.list(state)) {
      assertThat(left.map(file -> file.getFileName().toString())).as("what a stopped service leaves in its state directory").containsExactlyInAnyOrder("binding.json", "service.lock");
    }
    // The lock is released: the same root can be served again from the same state directory.
    try (RunningService again = RunningService.start(root, state)) {
      assertThat(again.endpoint.get("instance_id").asString()).isNotEqualTo(endpoint.get("instance_id").asString());
    }
  }

  @Test
  void theIdleTimeoutEndsTheService() throws Exception {
    Path root = repository("repo");
    Path state = temp.resolve("state");
    RunningService service = RunningService.start(root, state, "--idle-timeout", "1");
    long deadline = System.nanoTime() + Duration.ofSeconds(10).toNanos();
    while (service.exitCodes().isEmpty() && System.nanoTime() < deadline) {
      Thread.sleep(50);
    }
    assertThat(service.exitCodes()).containsExactly(0);
    assertThat(state.resolve("endpoint.json")).doesNotExist();
  }

  /** One request written to the socket as given, and everything the server answers before it closes. */
  private static String raw(int port, String request) throws Exception {
    try (java.net.Socket socket = new java.net.Socket(java.net.InetAddress.getLoopbackAddress(), port)) {
      socket.setSoTimeout(5000);
      socket.getOutputStream().write(request.getBytes(StandardCharsets.ISO_8859_1));
      socket.getOutputStream().flush();
      return new String(socket.getInputStream().readAllBytes(), StandardCharsets.ISO_8859_1);
    }
  }

  @Test
  void aRequestTheServerCannotReadIsAnsweredInTheContractsFormAndNamesNoServer() throws Exception {
    Path root = repository("repo");
    try (RunningService service = RunningService.start(root, temp.resolve("state"))) {
      String host = "Host: 127.0.0.1:" + service.port + "\r\nAuthorization: Bearer " + service.token + "\r\nConnection: close\r\n";
      Map<String, String> requests =
          Map.of(
              "a percent sign that encodes nothing", "GET /api/v1/undertakings/%zz HTTP/1.1\r\n" + host + "\r\n",
              "an encoded slash", "GET /api/v1/undertakings/a%2Fb HTTP/1.1\r\n" + host + "\r\n",
              "an encoded null", "GET /api/v1/undertakings/a%00b HTTP/1.1\r\n" + host + "\r\n",
              "a character no request target may hold", "GET /api/v1/undertakings/a|b^c HTTP/1.1\r\n" + host + "\r\n",
              "a header larger than the server reads", "GET /api/v1 HTTP/1.1\r\n" + host + "X-Large: " + "x".repeat(64 * 1024) + "\r\n\r\n",
              "no request at all", "\u0001\u0002\u0003 nothing HTTP\r\n\r\n");
      ContractValidator contract = ContractValidator.packaged();
      for (Map.Entry<String, String> request : requests.entrySet()) {
        String answer = raw(service.port, request.getValue());
        String what = request.getKey() + ": " + answer;
        assertThat(answer).as(what).startsWith("HTTP/1.1 400");
        assertThat(answer.toLowerCase(java.util.Locale.ROOT)).as(what).doesNotContain("<html").doesNotContain("tomcat").doesNotContain("\nserver:");
        int bodyAt = answer.indexOf("\r\n\r\n");
        String body = bodyAt < 0 ? "" : answer.substring(bodyAt + 4);
        if (!body.isEmpty()) {
          assertThat(answer).as(what).containsIgnoringCase("Content-Type: application/problem+json");
          assertThat(RunningService.JSON.readTree(body).get("code").asString()).as(what).isEqualTo("bad_request");
          // The same answer the contract documents for the API root's 400.
          contract.check("GET", "/api/v1", 400, java.util.Optional.of("application/problem+json"), body);
        }
      }
    }
  }

  private static String sha256(String text) throws Exception {
    return java.util.HexFormat.of().formatHex(java.security.MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8)));
  }
}
