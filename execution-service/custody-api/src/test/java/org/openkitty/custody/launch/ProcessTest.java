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
import org.junit.jupiter.api.io.TempDir;
import tools.jackson.databind.JsonNode;

/**
 * The service as a process of its own, started through {@code main} as {@code java -jar} starts it, in an environment that
 * tries to reconfigure it (LAUNCH.md: nothing but the command line configures the service).
 */
class ProcessTest {

  @TempDir Path temp;

  @Test
  void theEnvironmentConfiguresNothingAndSigtermEndsTheProcessWithExit0() throws Exception {
    Path root = Files.createDirectory(temp.resolve("repo"));
    try (GitFixture git = GitFixture.init(root)) {
      git.commit("refs/heads/main", null, Map.of("README.md", "hello\n"));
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
            state.toString());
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

      process.destroy(); // SIGTERM
      assertThat(process.waitFor(15, TimeUnit.SECONDS)).isTrue();
      assertThat(process.exitValue()).isZero();
      assertThat(endpointFile).doesNotExist();
      assertThat(Files.readString(temp.resolve("out.txt"), StandardCharsets.UTF_8)).doesNotContain(endpoint.get("token").asString());
    } finally {
      process.destroyForcibly();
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
