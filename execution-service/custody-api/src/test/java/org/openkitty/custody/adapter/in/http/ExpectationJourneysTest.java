package org.openkitty.custody.adapter.in.http;

import static org.assertj.core.api.Assertions.assertThat;
import static org.openkitty.custody.testsupport.GitFixture.meta;
import static org.openkitty.custody.testsupport.GitFixture.ulid;

import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.TestInstance;
import org.junit.jupiter.api.io.TempDir;
import org.openkitty.custody.testsupport.GitFixture;
import org.openkitty.custody.testsupport.RunningService;
import tools.jackson.databind.JsonNode;

/**
 * What an undertaking is expected to hold, asked of the running service: the answer is the definition the undertaking
 * recorded, at the source asked for, and never another. The definitions here carry the keys of a recorded Mission Type
 * definition and nothing else of one.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class ExpectationJourneysTest {

  private static final String MAIN = "refs/heads/main";
  private static final String DEFINITION = "mission-type/software-dev.mission-type.yaml";
  private static final String SPEC_TEMPLATE = "# Specification: [NAME]\n";

  private static final String RECORDED =
      """
      id: software-dev
      expected_output_artifacts:
      - artifact_key: evidence.research
        path_pattern: research.md
        blocking: false
        artifact_class: evidence
      steps:
      - id: specify
        expected_output_artifacts:
        - &spec
          artifact_key: input.spec.main
          path_pattern: spec.md
          blocking: true
          artifact_class: input
          template_path: templates/spec-template.md
        substeps:
        - id: bootstrap
          expected_output_artifacts:
          - artifact_key: output.substep.unread
            path_pattern: substep.md
      - id: plan
        expected_input_artifacts:
        - *spec
      - id: tasks
        expected_input_artifacts:
        - artifact_key: input.spec.main
          path_pattern: spec.md
          blocking: true
        expected_output_artifacts:
        - artifact_key: output.tasks.per_wp
          path_pattern: tasks/WP*.md
          blocking: true
          artifact_class: output
      on_demand_steps:
      - id: retrospect
        expected_output_artifacts:
        - artifact_key: evidence.retrospective
          path_pattern: retrospective/
      """;

  private static final String PROVENANCE =
      """
      id: software-dev
      sha256: e9d443f3
      source: charter
      activation: spec-kitty
      revision: sha256:eeabed83
      governance_fingerprint: sha256:1bec63db
      pack: foundation
      lifecycle_pack: foundation
      """;

  private GitFixture git;
  private RunningService service;
  private String base;

  @BeforeAll
  void start(@TempDir Path temp) throws Exception {
    git = GitFixture.init(Files.createDirectory(temp.resolve("repo")));
    base = git.commit(MAIN, null, Map.of("README.md", "a repository\n"));
    service = RunningService.start(git.root, temp.resolve("state"));
  }

  @AfterAll
  void stop() {
    service.close();
    git.close();
  }

  /** Lands an undertaking on a branch of its own; the paths are relative to the undertaking. */
  private String land(String id, String name, Object... pathsAndContents) throws Exception {
    Map<String, Object> files = new LinkedHashMap<>();
    files.put("kitty-specs/" + name + "/meta.json", meta(id, name, null, "main"));
    for (int i = 0; i < pathsAndContents.length; i += 2) {
      files.put("kitty-specs/" + name + "/" + pathsAndContents[i], pathsAndContents[i + 1]);
    }
    return git.commit("refs/heads/" + name, base, files);
  }

  private JsonNode expectationsOf(String id) throws Exception {
    return service.followJson(service.json("/undertakings/" + id).get("_links").get("expectations"));
  }

  /** The expectation a step declares for a key; the step is null for a declaration of the definition as a whole. */
  private static JsonNode expectation(JsonNode listing, String step, String key) {
    for (JsonNode expectation : listing.get("expectations")) {
      if (expectation.get("key").asString().equals(key) && (step == null ? expectation.get("step").isNull() : step.equals(expectation.get("step").asString("")))) {
        return expectation;
      }
    }
    throw new AssertionError("no expectation " + key + " at " + step + " in " + listing);
  }

  private static List<String> texts(JsonNode array) {
    List<String> texts = new ArrayList<>();
    array.forEach(item -> texts.add(item.asString()));
    return texts;
  }

  @Test
  void theRecordedDefinitionSaysWhatTheUndertakingIsExpectedToHoldAndFromWhichTemplate() throws Exception {
    String id = ulid(501);
    String tip =
        land(
            id,
            "recorded",
            DEFINITION, RECORDED,
            "mission-type/provenance.yaml", PROVENANCE,
            "mission-type/templates/spec-template.md", SPEC_TEMPLATE,
            "spec.md", "# Recorded\n",
            "tasks/WP02-second.md", "# WP02\n",
            "tasks/WP01-first.md", "# WP01\n",
            "tasks/README.md", "not a work package\n");

    JsonNode listing = expectationsOf(id);
    assertThat(listing.get("undertakingId").asString()).isEqualTo(id);
    assertThat(listing.get("arrangement").asString()).isEqualTo("mission");
    assertThat(listing.get("source").get("revision").asString()).isEqualTo(tip);

    JsonNode definition = listing.get("definition");
    assertThat(definition.get("id").asString()).isEqualTo("software-dev");
    assertThat(definition.get("artefactId").asString()).isEqualTo(DEFINITION);
    assertThat(service.follow(definition.get("_links").get("content")).body()).isEqualTo(RECORDED);
    JsonNode provenance = definition.get("provenance");
    assertThat(provenance.get("source").asString()).isEqualTo("charter");
    assertThat(provenance.get("activation").asString()).isEqualTo("spec-kitty");
    assertThat(provenance.get("revision").asString()).isEqualTo("sha256:eeabed83");
    assertThat(provenance.get("governanceFingerprint").asString()).isEqualTo("sha256:1bec63db");
    assertThat(provenance.get("sourceFingerprint").isNull()).as("not recorded").isTrue();
    assertThat(provenance.get("lifecyclePack").asString()).isEqualTo("foundation");
    assertThat(provenance.get("sha256").asString()).as("as recorded: it is not the hash of the definition here").isEqualTo("e9d443f3");

    // Every declaration, in the order the definition makes them; the same key at two steps is two expectations.
    List<String> declared = new ArrayList<>();
    listing.get("expectations").forEach(item -> declared.add(item.get("step").asString("-") + " " + item.get("direction").asString("-") + " " + item.get("key").asString()));
    assertThat(declared)
        .containsExactly(
            "- output evidence.research",
            "specify output input.spec.main",
            "plan input input.spec.main",
            "tasks input input.spec.main",
            "tasks output output.tasks.per_wp",
            "retrospect output evidence.retrospective");

    JsonNode research = expectation(listing, null, "evidence.research");
    assertThat(research.get("class").asString()).isEqualTo("evidence");
    assertThat(research.get("blocking").asBoolean()).isFalse();
    assertThat(research.get("held")).as("expected, and not there yet").isEmpty();
    assertThat(research.get("template").isNull()).isTrue();
    assertThat(research.get("_links").has("template")).isFalse();

    JsonNode spec = expectation(listing, "specify", "input.spec.main");
    assertThat(spec.get("class").asString()).isEqualTo("input");
    assertThat(spec.get("pathPattern").asString()).isEqualTo("spec.md");
    assertThat(spec.get("blocking").asBoolean()).isTrue();
    assertThat(texts(spec.get("held"))).containsExactly("spec.md");
    assertThat(spec.get("template").asString()).isEqualTo("mission-type/templates/spec-template.md");
    HttpResponse<String> template = service.follow(spec.get("_links").get("template"));
    assertThat(template.statusCode()).isEqualTo(200);
    assertThat(template.body()).isEqualTo(SPEC_TEMPLATE);
    assertThat(template.headers().firstValue("Custody-Revision")).contains(tip);

    JsonNode taken = expectation(listing, "tasks", "input.spec.main");
    assertThat(taken.get("class").isNull()).as("the declaration names no class").isTrue();
    assertThat(taken.get("template").isNull()).isTrue();

    JsonNode workPackages = expectation(listing, "tasks", "output.tasks.per_wp");
    assertThat(workPackages.get("pathPattern").asString()).isEqualTo("tasks/WP*.md");
    assertThat(texts(workPackages.get("held"))).containsExactly("tasks/WP01-first.md", "tasks/WP02-second.md");
    assertThat(workPackages.get("heldTruncated").asBoolean()).isFalse();

    assertThat(expectation(listing, "retrospect", "evidence.retrospective").get("blocking").asBoolean()).as("not declared").isFalse();

    // The artefact listing and the expectations lead to each other, at the source asked for.
    JsonNode artefacts = service.followJson(listing.get("_links").get("artefacts"));
    assertThat(service.followJson(artefacts.get("_links").get("expectations"))).isEqualTo(listing);
    JsonNode atRef = service.json("/undertakings/" + id + "/artefacts?ref=refs/heads/recorded");
    assertThat(service.followJson(atRef.get("_links").get("expectations")).get("source").get("selection").asString()).isEqualTo("requested");
    assertThat(service.problem(403, "/undertakings/" + id + "/expectations?workspace=0123456789abcdef").get("code").asString()).isEqualTo("working_drafts_disabled");
  }

  @Test
  void anUndertakingThatRecordedNoDefinitionIsExpectedToHoldNothing() throws Exception {
    String id = ulid(502);
    land(id, "bare", "spec.md", "# Bare\n");

    JsonNode listing = expectationsOf(id);
    assertThat(listing.get("definition").isNull()).isTrue();
    assertThat(listing.get("expectations")).isEmpty();
  }

  @Test
  void atAnEarlierRevisionTheAnswerIsTheDefinitionRecordedThen() throws Exception {
    String id = ulid(503);
    String then = land(id, "changed", DEFINITION, "steps:\n- id: specify\n  expected_output_artifacts:\n  - artifact_key: old.spec\n    path_pattern: spec.md\n", "spec.md", "# Changed\n");
    String now =
        git.commit(
            "refs/heads/changed",
            null,
            Map.of("kitty-specs/changed/" + DEFINITION, "steps:\n- id: shape\n  expected_output_artifacts:\n  - artifact_key: new.spec\n    path_pattern: spec.md\n"));

    JsonNode current = expectationsOf(id);
    assertThat(current.get("source").get("revision").asString()).isEqualTo(now);
    assertThat(expectation(current, "shape", "new.spec").get("held")).hasSize(1);

    JsonNode earlier = service.json("/undertakings/" + id + "/expectations?revision=" + then);
    assertThat(earlier.get("source").get("revision").asString()).isEqualTo(then);
    assertThat(earlier.get("expectations")).hasSize(1);
    assertThat(expectation(earlier, "specify", "old.spec").get("held")).hasSize(1);
    assertThat(service.follow(earlier.get("definition").get("_links").get("content")).body()).contains("old.spec");
    assertThat(earlier.get("_links").get("self").get("href").asString()).endsWith("/expectations?revision=" + then);
    assertThat(earlier.get("_links").get("artefacts").get("href").asString()).endsWith("/artefacts?revision=" + then);
  }

  @Test
  void aDefinitionThatCannotBeUnderstoodIsNoDefinitionAndNoFailure() throws Exception {
    int number = 510;
    byte[] notUtf8 = (RECORDED + "# caf\u00e9\n").getBytes(StandardCharsets.ISO_8859_1);
    for (Object hostile : List.of("[", "just text\n", "- a\n- list\n", "steps: !!int abc\n", "a: &a [*a]\nb: !!binary '*'\n", notUtf8)) {
      String id = ulid(number);
      land(id, "hostile-" + number++, DEFINITION, hostile, "mission-type/provenance.yaml", PROVENANCE, "spec.md", "# Hostile\n");

      JsonNode listing = expectationsOf(id);
      assertThat(listing.get("definition").isNull()).as(String.valueOf(hostile)).isTrue();
      assertThat(listing.get("expectations")).as(String.valueOf(hostile)).isEmpty();
    }

    // Two definitions are no single one; and a provenance record that is no mapping is no provenance.
    String two = ulid(520);
    land(two, "two", DEFINITION, RECORDED, "mission-type/research.mission-type.yaml", RECORDED);
    assertThat(expectationsOf(two).get("definition").isNull()).isTrue();
    String unrecorded = ulid(521);
    land(unrecorded, "unrecorded", DEFINITION, RECORDED, "mission-type/provenance.yaml", "- [\n");
    JsonNode definition = expectationsOf(unrecorded).get("definition");
    assertThat(definition.get("id").asString()).isEqualTo("software-dev");
    assertThat(definition.get("provenance").isNull()).isTrue();
  }

  @Test
  void aTemplateTheUndertakingDoesNotHoldOrThatLeavesItIsNoTemplate() throws Exception {
    String id = ulid(530);
    String definition =
        """
        expected_output_artifacts:
        - {artifact_key: escapes, path_pattern: a.md, template_path: ../spec.md}
        - {artifact_key: rooted, path_pattern: b.md, template_path: /etc/hostname}
        - {artifact_key: missing, path_pattern: c.md, template_path: templates/gone.md}
        - {artifact_key: hidden, path_pattern: d.md, template_path: templates/.env}
        - {artifact_key: directory, path_pattern: e.md, template_path: templates}
        - {artifact_key: held, path_pattern: f.md, template_path: templates/f-template.md}
        - {artifact_key: binary, path_pattern: g.md, template_path: templates/binary.md}
        """;
    land(id, "templates", DEFINITION, definition, "spec.md", "# Outside the recorded definition\n", "mission-type/templates/.env", "X=1\n", "mission-type/templates/f-template.md", "# F\n", "mission-type/templates/binary.md", new byte[] {0, 1});

    JsonNode listing = expectationsOf(id);
    assertThat(listing.get("expectations")).hasSize(7);
    for (String key : List.of("escapes", "rooted", "missing", "hidden", "directory", "binary")) {
      JsonNode expectation = expectation(listing, null, key);
      assertThat(expectation.get("template").isNull()).as(key).isTrue();
      assertThat(expectation.get("_links").has("template")).as(key).isFalse();
    }
    assertThat(expectation(listing, null, "held").get("template").asString()).isEqualTo("mission-type/templates/f-template.md");
  }

  @Test
  void moreHeldArtefactsThanAnAnswerNamesAreSaidToBeMoreAndADefinitionThatIsNotServedHasNoContentLink() throws Exception {
    String id = ulid(540);
    List<Object> files = new ArrayList<>(List.of("mission-type/token-rotation.mission-type.yaml", "expected_output_artifacts:\n- {artifact_key: notes, path_pattern: 'notes/**'}\n"));
    for (int i = 0; i < 201; i++) {
      files.add(String.format("notes/n-%03d.md", i));
      files.add("note " + i + "\n");
    }
    land(id, "many", files.toArray());

    JsonNode listing = expectationsOf(id);
    JsonNode notes = expectation(listing, null, "notes");
    assertThat(texts(notes.get("held"))).hasSize(200).startsWith("notes/n-000.md").endsWith("notes/n-199.md");
    assertThat(notes.get("heldTruncated").asBoolean()).isTrue();
    // The artefact listing withholds a file with a credential-like name, so the definition it holds is named and not linked.
    assertThat(listing.get("definition").get("id").asString()).isEqualTo("token-rotation");
    assertThat(listing.get("definition").get("_links").has("content")).isFalse();
  }
}
