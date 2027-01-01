package org.openkitty.custody.launch;

import java.nio.charset.StandardCharsets;
import org.openkitty.custody.config.CustodyApplication;
import org.openkitty.custody.testsupport.GitFixture;
import org.openkitty.custody.testsupport.RunningService;

import static org.assertj.core.api.Assertions.assertThat;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.TimeUnit;
import java.util.stream.Stream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;
import org.junit.jupiter.api.io.TempDir;
import tools.jackson.databind.JsonNode;

/**
 * The service as a process of its own, started through {@code main} as {@code java -jar} starts it, in an environment that
 * tries to reconfigure it (LAUNCH.md: nothing but the command line configures the service).
 */
class ProcessTest {

  @TempDir Path temp;

  @Test
  @Timeout(value = 120, threadMode = Timeout.ThreadMode.SEPARATE_THREAD) // a pipe nobody writes to would hang it
  void theEnvironmentConfiguresNothingAndSigtermEndsTheProcessWithExit0OnceTheRevisionBeingRecordedIs() throws Exception {
    Path root = Files.createDirectory(temp.resolve("repo"));
    String id = GitFixture.ulid(1);
    String before;
    try (GitFixture git = GitFixture.init(root)) {
      String main = git.commit("refs/heads/main", null, Map.of("README.md", "hello\n"));
      before = git.commit("refs/heads/work", main, Map.of("kitty-specs/work/meta.json", GitFixture.meta(id, "work", "work", "main"), "kitty-specs/work/spec.md", "as it was\n"));
    }
    Path state = temp.resolve("state");
    Path logs = Files.createDirectory(temp.resolve("logs"));
    Path tomcat = Files.createDirectory(temp.resolve("tomcat"));
    ProcessBuilder builder =
        new ProcessBuilder(
            Path.of(System.getProperty("java.home"), "bin", "java").toString(),
            "-Dserver.servlet.context-path=/from-system-property",
            "-Dserver.port=18997",
            "-cp",
            System.getProperty("java.class.path"),
            CustodyApplication.class.getName(),
            "serve",
            "--root",
            root.toString(),
            "--state-dir",
            state.toString(),
            "--writes",
            "--write-default-branch");
    Map<String, String> environment = builder.environment();
    environment.put("SERVER_TOMCAT_ACCESSLOG_ENABLED", "true");
    environment.put("SERVER_TOMCAT_ACCESSLOG_DIRECTORY", logs.toString());
    environment.put("SERVER_TOMCAT_ACCESSLOG_PATTERN", "%{Authorization}i %r");
    environment.put("SERVER_TOMCAT_BASEDIR", tomcat.toString());
    environment.put("SERVER_SERVLET_CONTEXT_PATH", "/from-environment");
    environment.put("SERVER_ADDRESS", "0.0.0.0");
    environment.put("SERVER_PORT", "18998");
    environment.put("SPRING_APPLICATION_JSON", "{\"server\":{\"servlet\":{\"context-path\":\"/from-json\"},\"port\":18999}}");
    environment.put("SPRING_CONFIG_ADDITIONAL_LOCATION", temp.toString() + "/");
    environment.put("LOGGING_FILE_NAME", logs.resolve("service.log").toString());
    Files.writeString(temp.resolve("application.properties"), "server.servlet.context-path=/from-file\n", StandardCharsets.UTF_8);
    builder.redirectErrorStream(true).redirectOutput(temp.resolve("out.txt").toFile());
    Process process = builder.start();
    try {
      Path endpointFile = state.resolve("endpoint.json");
      long deadline = System.nanoTime() + Duration.ofSeconds(60).toNanos();
      while (!Files.exists(endpointFile) && process.isAlive() && System.nanoTime() < deadline) {
        Thread.sleep(50);
      }
      assertThat(endpointFile).as(Files.readString(temp.resolve("out.txt"), StandardCharsets.UTF_8)).exists();
      JsonNode endpoint = RunningService.JSON.readTree(Files.readAllBytes(endpointFile));
      int port = endpoint.get("port").asInt();
      assertThat(port).isNotIn(18997, 18998, 18999);

      HttpResponse<String> health =
          HttpClient.newHttpClient()
              .send(
                  HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + "/api/v1/health")).header("Authorization", "Bearer " + endpoint.get("token").asString()).build(),
                  HttpResponse.BodyHandlers.ofString());
      assertThat(health.statusCode()).as(health.body()).isEqualTo(200);
      assertThat(health.body()).contains("\"ready\"");

      try (Stream<Path> written = Files.list(logs)) {
        assertThat(written.toList()).as("no access log, no log file").isEmpty();
      }
      try (Stream<Path> written = Files.list(tomcat)) {
        assertThat(written.toList()).isEmpty();
      }

      // A write that is held between taking the branch's lock and moving the branch: the branch's reflog is a named pipe,
      // and a pipe that nobody reads does not open. Where there is no such thing (Windows) the stop is an idle one.
      Path branch = root.resolve(".git/refs/heads/work");
      Path lock = branch.resolveSibling("work.lock");
      Path reflog = root.resolve(".git/logs/refs/heads/work");
      boolean held = namedPipe(reflog);
      if (held) {
        String body =
            "{\"ref\":\"refs/heads/work\",\"expectedRevision\":\"" + before + "\",\"message\":\"recorded during the stop\",\"author\":{\"name\":\"A\",\"email\":\"a@example.invalid\"},"
                + "\"changes\":[{\"artefact\":\"spec.md\",\"content\":\"revised\\n\"}]}";
        HttpClient.newHttpClient()
            .sendAsync(
                HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + "/api/v1/undertakings/" + id + "/revisions"))
                    .header("Authorization", "Bearer " + endpoint.get("token").asString())
                    .header("Content-Type", "application/json")
                    .POST(HttpRequest.BodyPublishers.ofString(body))
                    .build(),
                HttpResponse.BodyHandlers.ofString());
        for (long giveUp = System.nanoTime() + Duration.ofSeconds(30).toNanos(); !Files.exists(lock) && System.nanoTime() < giveUp; ) {
          Thread.sleep(10);
        }
        assertThat(lock).exists();
      }

      process.destroy(); // SIGTERM
      if (held) {
        process.destroy(); // and once more, which changes nothing
        // Longer than the whole stop takes when nothing is being recorded.
        assertThat(process.waitFor(ServiceRuntime.STOP_BUDGET.toMillis() + 1000, TimeUnit.MILLISECONDS)).as("the process waits for the write").isFalse();
        assertThat(lock).as("the lock of the write is still the write's").exists();
        try (var reader = Files.newInputStream(reflog)) { // the write goes on
          reader.readAllBytes();
        }
      }
      assertThat(process.waitFor(15, TimeUnit.SECONDS)).isTrue();
      if (held) {
        assertThat(branch).as("the branch exists").exists();
        assertThat(Files.readString(branch).trim()).as("and is at the revision that was being recorded").matches("[0-9a-f]{40}").isNotEqualTo(before);
        assertThat(lock).doesNotExist();
      }
      assertThat(process.exitValue()).isZero();
      assertThat(endpointFile).doesNotExist();
      assertThat(Files.readString(temp.resolve("out.txt"), StandardCharsets.UTF_8)).doesNotContain(endpoint.get("token").asString());
    } finally {
      process.destroyForcibly();
    }
  }

  /** Puts a named pipe at the path; false where the platform has none. */
  private static boolean namedPipe(Path path) throws Exception {
    Files.createDirectories(path.getParent());
    Files.deleteIfExists(path);
    try {
      return new ProcessBuilder("mkfifo", path.toString()).start().waitFor() == 0;
    } catch (java.io.IOException noSuchProgram) {
      return false;
    }
  }

  private Process java(Path out, String... arguments) throws Exception {
    List<String> command = new ArrayList<>(List.of(Path.of(System.getProperty("java.home"), "bin", "java").toString(), "-cp", System.getProperty("java.class.path"), CustodyApplication.class.getName()));
    command.addAll(List.of(arguments));
    return new ProcessBuilder(command).redirectErrorStream(false).redirectOutput(out.toFile()).redirectError(temp.resolve("err.txt").toFile()).start();
  }

  @Test
  void versionPrintsTheBuildsOneLineAndExits0AndAnyOtherCommandLineExits2() throws Exception {
    Path out = temp.resolve("version.txt");
    Process version = java(out, "--version");
    assertThat(version.waitFor(60, TimeUnit.SECONDS)).isTrue();
    assertThat(version.exitValue()).isZero();
    BuildIdentity build = BuildIdentity.packaged();
    assertThat(Files.readString(out, StandardCharsets.UTF_8)).isEqualTo("undertaking-custody-api version " + build.version() + " build " + build.commitSha() + System.lineSeparator());
    // Stamped by the build: a commit, or the honest sentinel; never empty and never a placeholder.
    assertThat(build.commitSha()).matches("[0-9a-f]{40}(-dirty)?|unknown");
    assertThat(build.buildDate()).matches("\\d{4}-\\d\\d-\\d\\dT\\d\\d:\\d\\d:\\d\\dZ");
    assertThat(build.version()).isNotEqualTo(BuildIdentity.UNKNOWN);

    for (String[] other : new String[][] {{"--version", "serve"}, {"version"}, {}}) {
      Process refused = java(temp.resolve("refused.txt"), other);
      assertThat(refused.waitFor(60, TimeUnit.SECONDS)).isTrue();
      assertThat(refused.exitValue()).as(String.join(" ", other)).isEqualTo(2);
      assertThat(Files.readString(temp.resolve("refused.txt"), StandardCharsets.UTF_8)).isEmpty();
    }
  }
}
