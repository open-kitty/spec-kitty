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
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--storage-dir", state.toString()},
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--working-drafts", "--working-drafts"},
          {"serve", "--root", root.toString(), "--state-dir", state.toString(), "--working-drafts", "true"},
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
    assertThat(endpoint.propertyNames()).containsExactly("schema_version", "host", "port", "token", "instance_id", "pid", "protocol_versions", "started_at", "contract", "working_drafts");
    assertThat(endpoint.get("working_drafts").asBoolean()).as("drafts are off unless the launcher asks").isFalse();
    assertThat(endpoint.get("port").asInt()).isNotEqualTo(18999);
    assertThat(endpoint.get("contract").get("version").asString()).isEqualTo(contract.document().get("info").get("version").asString());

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

  private static String sha256(String text) throws Exception {
    return java.util.HexFormat.of().formatHex(java.security.MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8)));
  }
}
