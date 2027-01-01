package org.openkitty.custody.adapter.in.http;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assertions.assertTimeoutPreemptively;
import static org.openkitty.custody.testsupport.GitFixture.meta;
import static org.openkitty.custody.testsupport.GitFixture.ulid;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.LinkedHashMap;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.openkitty.custody.testsupport.GitFixture;
import org.openkitty.custody.testsupport.RunningService;
import tools.jackson.databind.JsonNode;

/**
 * A committed definition and committed names decide what matching costs. Hundreds of patterns that each take thousands of
 * steps to miss, against hundreds of long names, would take the service billions of steps for one answer. It stops at its
 * budget (design disposition D16) and says what it did not get to, and the answer is what it is on every machine.
 */
class MatchingBudgetTest {

  private static final String DIR = "kitty-specs/costly/";

  @TempDir Path temp;

  @Test
  void anAnswerThatWouldCostTooMuchToMatchStopsAtItsBudgetAndSaysWhatItDidNotMatch() throws Exception {
    String id = ulid(1);
    // Each of these takes about 15 000 steps to find that it does not name one of the long names below.
    String costly = "'*" + "a".repeat(120) + "b'";
    StringBuilder definition = new StringBuilder("id: software-dev\nexpected_output_artifacts:\n- artifact_key: first\n  path_pattern: aaa-first.md\n");
    for (int i = 0; i < 500; i++) {
      definition.append("- artifact_key: costly.").append(i).append("\n  path_pattern: ").append(costly).append('\n');
    }
    definition.append("- artifact_key: last\n  path_pattern: zz-last.md\n");
    Map<String, Object> files = new LinkedHashMap<>();
    files.put(DIR + "meta.json", meta(id, "costly", null, "main"));
    files.put(DIR + "mission-type/software-dev.mission-type.yaml", definition.toString());
    files.put(DIR + "aaa-first.md", "named by the first declaration\n");
    files.put(DIR + "zz-last.md", "named by the last declaration\n");
    for (int i = 0; i < 300; i++) {
      files.put(DIR + "a".repeat(240) + String.format("%03d", i) + ".md", "x\n");
    }
    try (GitFixture git = GitFixture.init(Files.createDirectory(temp.resolve("repo")))) {
      git.commit("refs/heads/main", null, files);
      RunningService service = RunningService.start(git.root, temp.resolve("state"));
      try {
        assertTimeoutPreemptively(
            Duration.ofSeconds(60),
            () -> {
              JsonNode expectations = service.json("/undertakings/" + id + "/expectations").get("expectations");
              assertThat(expectations).hasSize(502);
              // What was matched before the budget was spent is answered as ever.
              assertThat(expectations.get(0).get("key").asString()).isEqualTo("first");
              assertThat(expectations.get(0).get("held")).hasSize(1);
              assertThat(expectations.get(0).get("heldTruncated").asBoolean()).isFalse();
              // What was not: "there may be more", never "it holds none". The last pattern names a file that is there.
              JsonNode last = expectations.get(501);
              assertThat(last.get("key").asString()).isEqualTo("last");
              assertThat(last.get("held")).isEmpty();
              assertThat(last.get("heldTruncated").asBoolean()).isTrue();
              assertThat(expectations.get(500).get("heldTruncated").asBoolean()).isTrue();

              JsonNode artefacts = service.json("/undertakings/" + id + "/artefacts").get("artefacts");
              assertThat(artefacts).hasSize(304);
              assertThat(artefacts.get(0).get("artefactId").asString()).isEqualTo("aaa-first.md");
              assertThat(artefacts.get(0).get("kind").asString()).isEqualTo("first");
              JsonNode final_ = artefacts.get(303);
              assertThat(final_.get("artefactId").asString()).isEqualTo("zz-last.md");
              assertThat(final_.get("kind").isNull()).as("not matched: the budget was spent on the artefacts before it").isTrue();

              // Asked again, the answers are the ones kept for the undertaking's tree.
              assertThat(service.json("/undertakings/" + id + "/expectations").get("expectations")).isEqualTo(expectations);
              assertThat(service.json("/undertakings/" + id + "/artefacts").get("artefacts")).isEqualTo(artefacts);
            });
      } finally {
        service.close();
      }
    }
  }
}
