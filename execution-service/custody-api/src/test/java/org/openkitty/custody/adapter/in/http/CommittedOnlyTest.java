package org.openkitty.custody.adapter.in.http;

import static org.assertj.core.api.Assertions.assertThat;
import static org.openkitty.custody.testsupport.GitFixture.meta;
import static org.openkitty.custody.testsupport.GitFixture.ulid;

import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.eclipse.jgit.lib.Constants;
import org.eclipse.jgit.lib.FileMode;
import org.eclipse.jgit.lib.ObjectId;
import org.eclipse.jgit.lib.TreeFormatter;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.openkitty.custody.testsupport.GitFixture;
import org.openkitty.custody.testsupport.RunningService;
import tools.jackson.databind.JsonNode;

/**
 * The default start: committed Git objects only. Whatever a working tree holds, the service does not open it, says so at
 * its root, refuses every request for working material by name, and writes no link that leads to any.
 */
class CommittedOnlyTest {

  private static final String MAIN = "refs/heads/main";
  private static final String SECRET = "outside the undertaking\n";
  private static final String DISABLED = "working_drafts_disabled";
  private static final Pattern HEADER_LINK = Pattern.compile("<([^>]+)>; rel=\"[a-z-]+\"");

  @TempDir Path temp;

  private GitFixture git;
  private RunningService service;
  private Path outside;

  @BeforeEach
  void repository() throws Exception {
    git = GitFixture.init(Files.createDirectory(temp.resolve("repo")));
    outside = Files.createDirectory(temp.resolve("outside"));
    Files.writeString(outside.resolve("secret.md"), SECRET, StandardCharsets.UTF_8);
  }

  @AfterEach
  void stop() {
    if (service != null) {
      service.close();
    }
    git.close();
  }

  private void start() throws Exception {
    service = RunningService.start(git.root, temp.resolve("state"));
  }

  /**
   * Every answer reachable from the API root by following links only, by the link followed. A link is the {@code href} of
   * any object of a JSON body and every target of a {@code Link} header.
   */
  private Map<String, HttpResponse<String>> everythingLinked() throws Exception {
    Map<String, HttpResponse<String>> answers = new LinkedHashMap<>();
    Deque<String> toFollow = new ArrayDeque<>(List.of("/api/v1"));
    while (!toFollow.isEmpty()) {
      String href = toFollow.removeFirst();
      if (answers.containsKey(href)) {
        continue;
      }
      assertThat(answers).as("a fixture this small links to few places").hasSizeLessThan(200);
      assertThat(href).startsWith("/api/v1");
      HttpResponse<String> response = service.get(href.substring("/api/v1".length()));
      assertThat(response.statusCode()).as(href + ": " + response.body()).isEqualTo(200);
      answers.put(href, response);
      Set<String> found = new LinkedHashSet<>();
      Matcher header = HEADER_LINK.matcher(response.headers().firstValue("Link").orElse(""));
      while (header.find()) {
        found.add(header.group(1));
      }
      if (response.headers().firstValue("Content-Type").orElse("").startsWith("application/json")) {
        collectLinks(RunningService.JSON.readTree(response.body()), found);
      }
      toFollow.addAll(found);
    }
    return answers;
  }

  private static void collectLinks(JsonNode node, Set<String> found) {
    if (node.isObject()) {
      assertThat(node.propertyNames()).as("no relation or field of working places in " + node).doesNotContain("workspaces", "workspace", "workspaceId", "drafts");
      if (node.has("href")) {
        // A template is expanded before it is followed; with no value for its variables the query part falls away (RFC 6570).
        String href = node.get("href").asString();
        found.add(node.path("templated").asBoolean(false) ? href.replaceAll("\\{\\?[^}]*\\}", "") : href);
      }
    }
    node.forEach(child -> collectLinks(child, found));
  }

  private void assertNothingOfAWorkingTreeIsLinked(Map<String, HttpResponse<String>> answers) {
    answers.forEach(
        (href, response) -> {
          assertThat(href).doesNotContainIgnoringCase("workspace");
          assertThat(response.headers().firstValue("Custody-Workspace")).as(href).isEmpty();
          assertThat(response.body()).as(href).doesNotContain(SECRET.strip());
        });
  }

  private void assertWorkingMaterialIsRefused(String undertaking) throws Exception {
    String anyWorkspace = "w".repeat(22);
    for (String route :
        List.of(
            undertaking + "/workspaces",
            undertaking + "/artefacts?workspace=" + anyWorkspace,
            undertaking + "/artefacts/content?artefact=spec.md&workspace=" + anyWorkspace,
            undertaking + "/artefacts/revisions?artefact=spec.md&workspace=" + anyWorkspace,
            // Refused as working material whatever else the request names, valid or not.
            undertaking + "/artefacts?workspace=" + anyWorkspace + "&ref=refs/heads/main",
            undertaking + "/artefacts/content?artefact=" + RunningService.q("../../escape.md") + "&workspace=" + anyWorkspace,
            "/undertakings/" + ulid(999) + "/workspaces")) {
      assertThat(service.problem(403, route).get("code").asString()).as(route).isEqualTo(DISABLED);
    }
  }

  @Test
  void theRootAndTheEndpointFileSayThatDraftsAreOff() throws Exception {
    git.commit(MAIN, null, Map.of("README.md", "a repository\n"));
    start();

    assertThat(service.json("").get("capabilities").get("workingDrafts").asBoolean()).isFalse();
    assertThat(service.endpoint.get("working_drafts").asBoolean()).isFalse();
  }

  @Test
  void aDraftInTheWorkingTreeIsNeitherServedNorLinkedNorNamed() throws Exception {
    String id = ulid(601);
    String first = git.commit(MAIN, null, Map.of("kitty-specs/plain/meta.json", meta(id, "plain", null, "main"), "kitty-specs/plain/spec.md", "one\n"));
    git.commit(MAIN, null, Map.of("kitty-specs/plain/spec.md", "two\n"));
    git.checkout();
    Files.writeString(git.root.resolve("kitty-specs/plain/spec.md"), SECRET, StandardCharsets.UTF_8);
    Files.writeString(git.root.resolve("kitty-specs/plain/notes.md"), SECRET, StandardCharsets.UTF_8);
    start();

    Map<String, HttpResponse<String>> answers = everythingLinked();
    assertNothingOfAWorkingTreeIsLinked(answers);
    // The journey was a real one: the listing, both revisions' content and the history were reached by links.
    assertThat(answers.keySet()).anyMatch(href -> href.contains("/artefacts/revisions")).anyMatch(href -> href.contains("revision=" + first));
    assertThat(answers.values().stream().map(HttpResponse::body)).contains("one\n", "two\n");
    assertWorkingMaterialIsRefused("/undertakings/" + id);
  }

  @Test
  void aTreeEntryNamedAsAPathReachesNoFileOfTheWorkingTree() throws Exception {
    // The crafted commit of HostileRepositoryTest: kitty-specs/ holds an entry literally named "../escape".
    String id = ulid(602);
    String honest = ulid(603);
    String metaBlob = git.raw(Constants.OBJ_BLOB, meta(id, "escape", null, null).getBytes(StandardCharsets.UTF_8));
    String honestBlob = git.raw(Constants.OBJ_BLOB, meta(honest, "honest", null, null).getBytes(StandardCharsets.UTF_8));
    TreeFormatter escaping = new TreeFormatter();
    escaping.append("meta.json", FileMode.REGULAR_FILE, ObjectId.fromString(metaBlob));
    String escapingTree = git.raw(Constants.OBJ_TREE, escaping.toByteArray());
    TreeFormatter honestDirectory = new TreeFormatter();
    honestDirectory.append("../../escape.md", FileMode.REGULAR_FILE, ObjectId.fromString(metaBlob));
    honestDirectory.append("meta.json", FileMode.REGULAR_FILE, ObjectId.fromString(honestBlob));
    TreeFormatter specs = new TreeFormatter();
    specs.append("../escape", FileMode.TREE, ObjectId.fromString(escapingTree));
    specs.append("honest", FileMode.TREE, ObjectId.fromString(git.raw(Constants.OBJ_TREE, honestDirectory.toByteArray())));
    TreeFormatter root = new TreeFormatter();
    root.append("kitty-specs", FileMode.TREE, ObjectId.fromString(git.raw(Constants.OBJ_TREE, specs.toByteArray())));
    String tree = git.raw(Constants.OBJ_TREE, root.toByteArray());
    git.ref(MAIN, git.raw(Constants.OBJ_COMMIT, ("tree " + tree + "\nauthor A <a@example.invalid> 1 +0000\ncommitter A <a@example.invalid> 1 +0000\n\ncrafted\n").getBytes(StandardCharsets.UTF_8)));
    // The working tree holds kitty-specs and what the crafted names would resolve to.
    Path escape = Files.createDirectory(git.root.resolve("escape"));
    Files.writeString(escape.resolve("meta.json"), meta(id, "escape", null, null), StandardCharsets.UTF_8);
    Files.writeString(escape.resolve("secret.md"), SECRET, StandardCharsets.UTF_8);
    Files.createDirectories(git.root.resolve("kitty-specs/honest"));
    Files.writeString(git.root.resolve("kitty-specs/honest/meta.json"), meta(honest, "honest", null, null), StandardCharsets.UTF_8);
    Files.writeString(git.root.resolve("kitty-specs/honest/secret.md"), SECRET, StandardCharsets.UTF_8);
    Files.writeString(git.root.resolve("escape.md"), SECRET, StandardCharsets.UTF_8);
    start();

    Map<String, HttpResponse<String>> answers = everythingLinked();
    assertNothingOfAWorkingTreeIsLinked(answers);
    List<String> listed = new ArrayList<>();
    service.json("/undertakings").get("items").forEach(item -> listed.add(item.get("undertakingId").asString()));
    assertThat(listed).containsExactly(honest);
    assertThat(service.problem(404, "/undertakings/" + id).get("code").asString()).isEqualTo("undertaking_not_found");
    JsonNode artefacts = service.json("/undertakings/" + honest + "/artefacts").get("artefacts");
    assertThat(artefacts).hasSize(1);
    assertThat(artefacts.get(0).get("artefactId").asString()).isEqualTo("meta.json");
    assertThat(service.problem(400, "/undertakings/" + honest + "/artefacts/content?artefact=" + RunningService.q("../../escape.md")).get("code").asString()).isEqualTo("artefact_invalid");
    assertThat(service.problem(404, "/undertakings/" + honest + "/artefacts/content?artefact=secret.md").get("code").asString()).isEqualTo("artefact_not_found");
    assertWorkingMaterialIsRefused("/undertakings/" + honest);
  }

  @Test
  void linksInAWorkingTreeChangeNoAnswer() throws Exception {
    String id = ulid(604);
    String linked = ulid(605);
    git.commit(
        MAIN,
        null,
        Map.of(
            "kitty-specs/plain/meta.json", meta(id, "plain", null, null),
            "kitty-specs/plain/spec.md", "spec\n",
            "kitty-specs/plain/sub/inner.md", "inner\n",
            "kitty-specs/linked/meta.json", meta(linked, "linked", null, null),
            "kitty-specs/linked/secret.md", "committed\n"));
    git.checkout();
    start();
    Map<String, String> before = bodies(everythingLinked());
    service.close();

    // The working tree of HostileRepositoryTest: a subdirectory, a file and a whole Mission directory replaced by links
    // to a place outside, and a forged worktree entry in the git directory.
    Path plain = git.root.resolve("kitty-specs/plain");
    Files.delete(plain.resolve("sub/inner.md"));
    Files.delete(plain.resolve("sub"));
    Files.createSymbolicLink(plain.resolve("sub"), outside);
    Files.createSymbolicLink(plain.resolve("direct.md"), outside.resolve("secret.md"));
    Files.writeString(outside.resolve("meta.json"), meta(linked, "linked", null, null), StandardCharsets.UTF_8);
    Files.delete(git.root.resolve("kitty-specs/linked/meta.json"));
    Files.delete(git.root.resolve("kitty-specs/linked/secret.md"));
    Files.delete(git.root.resolve("kitty-specs/linked"));
    Files.createSymbolicLink(git.root.resolve("kitty-specs/linked"), outside);
    Path forged = Files.createDirectories(git.root.resolve(".git/worktrees/forged"));
    Files.writeString(forged.resolve("gitdir"), outside.resolve(".git") + "\n", StandardCharsets.UTF_8);
    Files.writeString(forged.resolve("HEAD"), "ref: refs/heads/main\n", StandardCharsets.UTF_8);
    service = RunningService.start(git.root, temp.resolve("state-after"));

    Map<String, HttpResponse<String>> answers = everythingLinked();
    assertNothingOfAWorkingTreeIsLinked(answers);
    assertThat(bodies(answers)).isEqualTo(before);
    assertThat(service.get("/undertakings/" + id + "/artefacts/content?artefact=sub/inner.md").body()).isEqualTo("inner\n");
    assertThat(service.get("/undertakings/" + linked + "/artefacts/content?artefact=secret.md").body()).isEqualTo("committed\n");
    assertThat(service.problem(404, "/undertakings/" + id + "/artefacts/content?artefact=direct.md").get("code").asString()).isEqualTo("artefact_not_found");
    assertWorkingMaterialIsRefused("/undertakings/" + id);
  }

  @Test
  void aWorkingTreeThatCannotBeReadChangesNoAnswer() throws Exception {
    String id = ulid(606);
    git.commit(MAIN, null, Map.of("kitty-specs/closed/meta.json", meta(id, "closed", null, "main"), "kitty-specs/closed/spec.md", "one\n", "kitty-specs/closed/deep/plan.md", "plan\n"));
    git.commit(MAIN, null, Map.of("kitty-specs/closed/spec.md", "two\n"));
    git.checkout();
    start();
    Map<String, String> before = bodies(everythingLinked());
    service.close();

    // Nothing below the Mission directory, nor kitty-specs itself, can be opened, listed or looked into.
    Path mission = git.root.resolve("kitty-specs/closed");
    Path specs = git.root.resolve("kitty-specs");
    Files.setPosixFilePermissions(mission, PosixFilePermissions.fromString("---------"));
    Files.setPosixFilePermissions(specs, PosixFilePermissions.fromString("---------"));
    try {
      assertThat(Files.isReadable(specs)).as("this test needs a user that permissions bind").isFalse();
      service = RunningService.start(git.root, temp.resolve("state-after"));

      assertThat(bodies(everythingLinked())).isEqualTo(before);
      assertThat(service.get("/undertakings/" + id + "/artefacts/content?artefact=deep/plan.md").body()).isEqualTo("plan\n");
    } finally {
      Files.setPosixFilePermissions(specs, PosixFilePermissions.fromString("rwx------"));
      Files.setPosixFilePermissions(mission, PosixFilePermissions.fromString("rwx------"));
    }
  }

  /** The bodies by link, without the two answers that name the instance and its start. */
  private static Map<String, String> bodies(Map<String, HttpResponse<String>> answers) {
    Map<String, String> bodies = new LinkedHashMap<>();
    answers.forEach(
        (href, response) -> {
          if (!href.endsWith("/handshake") && !href.endsWith("/health")) {
            bodies.put(href, response.body());
          }
        });
    return bodies;
  }
}
