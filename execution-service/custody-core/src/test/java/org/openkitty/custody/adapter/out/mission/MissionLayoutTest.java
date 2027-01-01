package org.openkitty.custody.adapter.out.mission;

import static org.assertj.core.api.Assertions.assertThat;
import static org.junit.jupiter.api.Assertions.assertTimeoutPreemptively;

import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.openkitty.custody.application.port.out.Arrangement;
import org.openkitty.custody.application.port.out.Arrangement.Kinds;
import org.openkitty.custody.application.port.out.MaterialStore;
import org.openkitty.custody.adapter.out.mission.MissionLayout.DeclaredArtefacts;

/** What the Mission layout reads from repository content it does not control. */
class MissionLayoutTest {

  private static Kinds kinds(String... keysAndPatterns) {
    StringBuilder yaml = new StringBuilder("expected_output_artifacts:\n");
    for (int i = 0; i < keysAndPatterns.length; i += 2) {
      yaml.append("- artifact_key: ").append(keysAndPatterns[i]).append("\n  path_pattern: '").append(keysAndPatterns[i + 1]).append("'\n");
    }
    return read(yaml.toString());
  }

  private static Kinds read(String yaml) {
    return DeclaredArtefacts.read(yaml.getBytes(StandardCharsets.UTF_8)).map(Kinds.class::cast).orElse(Kinds.NONE);
  }

  @Test
  void aDeclaredPatternNamesTheArtefactsItMatches() {
    Kinds kinds = kinds("spec", "spec.md", "wp", "tasks/WP*.md", "contracts", "contracts/", "deep", "research/**/notes-*.md");
    assertThat(kinds.kindOf("spec.md")).contains("spec");
    assertThat(kinds.kindOf("tasks/spec.md")).isEmpty();
    assertThat(kinds.kindOf("tasks/WP01-a.md")).contains("wp");
    assertThat(kinds.kindOf("tasks/WP01/review.md")).isEmpty();
    assertThat(kinds.kindOf("tasks/README.md")).isEmpty();
    assertThat(kinds.kindOf("contracts/a/b.yaml")).contains("contracts");
    assertThat(kinds.kindOf("contracts")).isEmpty();
    assertThat(kinds.kindOf("research/notes-1.md")).contains("deep");
    assertThat(kinds.kindOf("research/a/b/notes-1.md")).contains("deep");
    assertThat(kinds.kindOf("research/a/b/other.md")).isEmpty();
  }

  @Test
  void aHostilePatternCannotStallAListing() {
    // The shape that makes a backtracking regular expression exponential: many stars, then a miss at the very end.
    String pattern = "*a".repeat(120) + "b";
    Kinds kinds = kinds("slow", pattern, "deep", "**/".repeat(100) + "x");
    String name = "a".repeat(500);
    assertTimeoutPreemptively(Duration.ofSeconds(2), () -> assertThat(kinds.kindOf(name)).isEmpty());
    assertTimeoutPreemptively(Duration.ofSeconds(2), () -> assertThat(kinds.kindOf("a/".repeat(200) + "y")).isEmpty());
    assertThat(kinds("long", "x".repeat(300)).kindOf("x".repeat(300))).isEmpty();
  }

  @Test
  void matchingStopsWhenItsBudgetIsSpentAndSaysNoKindRatherThanGoOn() {
    String pattern = "*" + "a".repeat(100) + "b";
    Kinds kinds = kinds("slow", pattern, "plain", "spec.md");
    Arrangement.Budget small = new Arrangement.Budget(1_000);
    assertThat(kinds.kindOf("a".repeat(250), small)).isEmpty();
    assertThat(small.spent()).isTrue();
    // What would be named with a budget is not named without one: not known, which the caller reports as such.
    assertThat(kinds.kindOf("spec.md", small)).isEmpty();
    assertThat(kinds.kindOf("spec.md", new Arrangement.Budget())).contains("plain");
    Arrangement.Budget ample = new Arrangement.Budget();
    assertThat(kinds.kindOf("a".repeat(250), ample)).isEmpty();
    assertThat(ample.spent()).isFalse();
  }

  @Test
  void aProtectedNameIsProtectedUnderEverySpellingThatFoldsToIt() {
    // Neither rule reads the store: a name is judged as a name.
    MaterialStore none =
        (MaterialStore)
            java.lang.reflect.Proxy.newProxyInstance(
                MaterialStore.class.getClassLoader(),
                new Class<?>[] {MaterialStore.class},
                (proxy, method, arguments) -> {
                  throw new UnsupportedOperationException(method.getName());
                });
    MissionLayout layout = new MissionLayout(none);
    assertThat(layout.withheld("\u017ftatus.json")).hasValue(MissionLayout.EVENTS_RECORD);
    assertThat(layout.withheld("STATUS.events.JSONL")).hasValue(MissionLayout.EVENTS_RECORD);
    assertThat(layout.withheld("status-report.json")).isEmpty();
    assertThat(layout.notWritable("META.JSON")).hasValue(MissionLayout.UNDERTAKING_RECORD);
    assertThat(layout.notWritable("meta.j\u017fon")).hasValue(MissionLayout.UNDERTAKING_RECORD);
    assertThat(layout.notWritable("mi\u017f\u017fion-type/templates/x.md")).hasValue(MissionLayout.RECORDED_DEFINITION);
    assertThat(layout.notWritable("\uff2dission-Type")).hasValue(MissionLayout.RECORDED_DEFINITION);
    assertThat(layout.notWritable("mission-types/x.md")).isEmpty();
    assertThat(layout.notWritable("Lanes.JSON")).hasValue(MissionLayout.LANE_RECORD);
    // The 8.3 names Windows gives, which would reach meta.json, mission-type/ or lanes.json under another name.
    for (String alias : List.of("META~1.JSO", "missio~1/x.md", "la1a2b~1.jso")) {
      assertThat(layout.notWritable(alias)).as(alias).hasValue(MissionLayout.SHORT_NAME_ALIAS);
    }
    for (String ordinary : List.of("notes/draft~1.md", "research~2026.md", "draft~.md", "a~1.markdown")) {
      assertThat(layout.notWritable(ordinary)).as(ordinary).isEmpty();
    }
  }

  @Test
  void aMalformedDefinitionDeclaresNothingAndFailsNothing() {
    String declared = "expected_output_artifacts:\n- artifact_key: spec\n  path_pattern: spec.md\n";
    assertThat(read(declared + "steps: &loop\n- *loop\n").kindOf("spec.md")).contains("spec");
    for (String value : List.of("!!int abc", "!!float abc", "!!timestamp abc", "!!binary '*'", "!!set [a]", "[")) {
      assertThat(read(declared + "order: " + value + "\n").kindOf("spec.md")).as(value).isEmpty();
    }
  }

  @Test
  void aRecordContributesBoundedTextAndOnlyWithAUlid() {
    String meta = "{\"mission_id\":\"01JZZZZZZZZZZZZZZZZZ000001\",\"friendly_name\":\"" + "t".repeat(5000) + "\",\"target_branch\":\"main\"}";
    var mission = MissionLayout.parse(meta.getBytes(StandardCharsets.UTF_8), "dir").orElseThrow();
    assertThat(mission.record().handle()).isEqualTo("dir");
    assertThat(mission.record().title()).hasValueSatisfying(title -> assertThat(title).hasSize(512));
    assertThat(mission.record().recordedTarget()).contains("main");
    assertThat(MissionLayout.parse("{\"mission_id\":\"not-a-ulid\"}".getBytes(StandardCharsets.UTF_8), "dir")).isEmpty();
    assertThat(MissionLayout.parse("[".getBytes(StandardCharsets.UTF_8), "dir")).isEmpty();
  }
}
