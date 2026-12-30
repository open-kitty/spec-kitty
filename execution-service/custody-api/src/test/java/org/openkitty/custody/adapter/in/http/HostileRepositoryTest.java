package org.openkitty.custody.adapter.in.http;

import org.openkitty.custody.testsupport.GitFixture;
import org.openkitty.custody.testsupport.RunningService;

import static org.assertj.core.api.Assertions.assertThat;
import static org.openkitty.custody.testsupport.GitFixture.meta;
import static org.openkitty.custody.testsupport.GitFixture.ulid;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.BasicFileAttributes;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.stream.Stream;
import org.eclipse.jgit.lib.Constants;
import org.eclipse.jgit.lib.FileMode;
import org.eclipse.jgit.lib.ObjectId;
import org.eclipse.jgit.lib.TreeFormatter;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import tools.jackson.databind.JsonNode;

/**
 * A repository's content and its working trees are not the service's to trust: a tree entry can be named anything, and a
 * working tree can hold links to anywhere. Nothing of that may reach a file outside the undertaking, and reading may not
 * change the repository. These scenarios run with working drafts on, where a working tree is read at all;
 * {@link CommittedOnlyTest} runs them against the default start.
 */
class HostileRepositoryTest {

  private static final String MAIN = "refs/heads/main";
  private static final String SECRET = "outside the undertaking\n";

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
    service = RunningService.start(git.root, temp.resolve("state"), "--working-drafts");
  }

  private List<String> listedIds() throws Exception {
    List<String> ids = new ArrayList<>();
    service.json("/undertakings?pageSize=200").get("items").forEach(item -> ids.add(item.get("undertakingId").asString()));
    return ids;
  }

  private static List<String> artefactIds(JsonNode listing) {
    List<String> ids = new ArrayList<>();
    listing.get("artefacts").forEach(artefact -> ids.add(artefact.get("artefactId").asString()));
    return ids;
  }

  @Test
  void aTreeEntryNamedAsAPathIsNeverAnUndertakingAndReachesNoFile() throws Exception {
    // kitty-specs/ holds an entry literally named "../escape": resolved as a path it is <root>/escape, outside kitty-specs.
    String id = ulid(1);
    String honest = ulid(2);
    var repository = git.repository();
    String metaBlob = git.raw(Constants.OBJ_BLOB, meta(id, "escape", null, null).getBytes(StandardCharsets.UTF_8));
    String honestBlob = git.raw(Constants.OBJ_BLOB, meta(honest, "honest", null, null).getBytes(StandardCharsets.UTF_8));
    TreeFormatter escaping = new TreeFormatter();
    escaping.append("meta.json", FileMode.REGULAR_FILE, ObjectId.fromString(metaBlob));
    String escapingTree = git.raw(Constants.OBJ_TREE, escaping.toByteArray());
    TreeFormatter honestDirectory = new TreeFormatter();
    honestDirectory.append("../../escape.md", FileMode.REGULAR_FILE, ObjectId.fromString(metaBlob));
    honestDirectory.append("meta.json", FileMode.REGULAR_FILE, ObjectId.fromString(honestBlob));
    String honestTree = git.raw(Constants.OBJ_TREE, honestDirectory.toByteArray());
    TreeFormatter specs = new TreeFormatter();
    for (String name : List.of("../escape", ".hidden", "a\\b")) {
      specs.append(name, FileMode.TREE, ObjectId.fromString(escapingTree));
    }
    specs.append("honest", FileMode.TREE, ObjectId.fromString(honestTree));
    TreeFormatter root = new TreeFormatter();
    root.append("kitty-specs", FileMode.TREE, ObjectId.fromString(git.raw(Constants.OBJ_TREE, specs.toByteArray())));
    String tree = git.raw(Constants.OBJ_TREE, root.toByteArray());
    String commit = git.raw(Constants.OBJ_COMMIT, ("tree " + tree + "\nauthor A <a@example.invalid> 1 +0000\ncommitter A <a@example.invalid> 1 +0000\n\ncrafted\n").getBytes(StandardCharsets.UTF_8));
    git.ref(MAIN, commit);
    assertThat(repository.resolve("HEAD").name()).isEqualTo(commit);
    // The working tree holds what the crafted name would resolve to.
    Path escape = Files.createDirectory(git.root.resolve("escape"));
    Files.writeString(escape.resolve("meta.json"), meta(id, "escape", null, null), StandardCharsets.UTF_8);
    Files.writeString(escape.resolve("secret.md"), SECRET, StandardCharsets.UTF_8);
    Files.createDirectories(git.root.resolve("kitty-specs/honest"));
    Files.writeString(git.root.resolve("kitty-specs/honest/meta.json"), meta(honest, "honest", null, null), StandardCharsets.UTF_8);
    Files.writeString(git.root.resolve("escape.md"), SECRET, StandardCharsets.UTF_8);
    start();

    assertThat(listedIds()).containsExactly(honest);
    assertThat(service.problem(404, "/undertakings/" + id).get("code").asString()).isEqualTo("undertaking_not_found");
    assertThat(service.problem(404, "/undertakings/" + id + "/workspaces").get("code").asString()).isEqualTo("undertaking_not_found");
    // The honest undertaking's own entry named "../../escape.md" is no artefact, committed or working.
    assertThat(artefactIds(service.json("/undertakings/" + honest + "/artefacts"))).containsExactly("meta.json");
    JsonNode workspace = service.json("/undertakings/" + honest + "/workspaces").get("workspaces").get(0);
    assertThat(workspace.get("drafts")).isEmpty();
    String workspaceId = workspace.get("workspaceId").asString();
    assertThat(artefactIds(service.json("/undertakings/" + honest + "/artefacts?workspace=" + workspaceId))).containsExactly("meta.json");
    assertThat(service.problem(400, "/undertakings/" + honest + "/artefacts/content?artefact=" + RunningService.q("../../escape.md") + "&workspace=" + workspaceId).get("code").asString())
        .isEqualTo("artefact_invalid");
  }

  @Test
  void aSmallTreeThatNamesVeryManyFilesIsRefusedAndTheOthersStillAnswer() throws Exception {
    // Four levels of the same sixty entries: 13 million files in a few kilobytes.
    String blob = git.raw(Constants.OBJ_BLOB, "x".getBytes(StandardCharsets.UTF_8));
    FileMode mode = FileMode.REGULAR_FILE;
    String level = blob;
    for (int depth = 0; depth < 4; depth++) {
      TreeFormatter tree = new TreeFormatter();
      for (int i = 10; i < 70; i++) {
        tree.append("n" + i, mode, ObjectId.fromString(level));
      }
      level = git.raw(Constants.OBJ_TREE, tree.toByteArray());
      mode = FileMode.TREE;
    }
    String id = ulid(6);
    TreeFormatter mission = new TreeFormatter();
    mission.append("deep", FileMode.TREE, ObjectId.fromString(level));
    mission.append("meta.json", FileMode.REGULAR_FILE, ObjectId.fromString(git.raw(Constants.OBJ_BLOB, meta(id, "bomb", null, null).getBytes(StandardCharsets.UTF_8))));
    TreeFormatter specs = new TreeFormatter();
    specs.append("bomb", FileMode.TREE, ObjectId.fromString(git.raw(Constants.OBJ_TREE, mission.toByteArray())));
    TreeFormatter root = new TreeFormatter();
    root.append("kitty-specs", FileMode.TREE, ObjectId.fromString(git.raw(Constants.OBJ_TREE, specs.toByteArray())));
    git.ref(MAIN, git.raw(Constants.OBJ_COMMIT, ("tree " + git.raw(Constants.OBJ_TREE, root.toByteArray()) + "\nauthor A <a@example.invalid> 1 +0000\ncommitter A <a@example.invalid> 1 +0000\n\ncrafted\n").getBytes(StandardCharsets.UTF_8)));
    start();

    assertThat(service.problem(503, "/undertakings/" + id + "/artefacts").get("code").asString()).isEqualTo("content_inaccessible");
    assertThat(service.get("/undertakings/" + id + "/artefacts/content?artefact=meta.json").statusCode()).isEqualTo(200);
  }

  @Test
  void aDamagedBranchHidesNothingTheOthersHoldAndIsNoProofOfAbsence() throws Exception {
    String id = ulid(7);
    String first = git.commit(MAIN, null, Map.of("kitty-specs/sound/meta.json", meta(id, "sound", null, "main"), "kitty-specs/sound/spec.md", "one\n"));
    git.commit(MAIN, null, Map.of("kitty-specs/sound/spec.md", "two\n"));
    String unreachable = git.commit(null, first, Map.of("kitty-specs/sound/spec.md", "on no branch\n"));
    // A tree whose bytes are no tree, below a commit whose parent is not there.
    String malformed = git.raw(Constants.OBJ_TREE, "100644 cut-short".getBytes(StandardCharsets.UTF_8));
    String stray = "tree " + malformed + "\nparent " + "1234567890".repeat(4) + "\nauthor A <a@example.invalid> 1 +0000\ncommitter A <a@example.invalid> 1 +0000\n\ncrafted\n";
    git.ref("refs/heads/stray", git.raw(Constants.OBJ_COMMIT, stray.getBytes(StandardCharsets.UTF_8)));
    start();

    String content = "/undertakings/" + id + "/artefacts/content?artefact=spec.md";
    assertThat(service.get(content).body()).isEqualTo("two\n");
    assertThat(service.get(content + "&revision=" + first).body()).isEqualTo("one\n");
    assertThat(service.problem(503, content + "&revision=" + unreachable).get("code").asString()).isEqualTo("content_inaccessible");
    git.deleteRef("refs/heads/stray");
    assertThat(service.problem(404, content + "&revision=" + unreachable).get("code").asString()).isEqualTo("revision_unavailable");
  }

  @Test
  void anIdentityIsNotCalledAbsentWhileTheDefaultBranchCannotBeRead() throws Exception {
    git.commit("refs/heads/feature", null, Map.of("README.md", "no main here\n"));
    git.remote("origin");
    git.symbolicRef("refs/remotes/origin/HEAD", "refs/remotes/origin/main");
    start();
    assertThat(service.problem(503, "/undertakings/" + ulid(8) + "/workspaces").get("code").asString()).isEqualTo("content_inaccessible");
  }

  @Test
  void aLinkInAWorkingTreeIsNeverFollowed() throws Exception {
    String id = ulid(3);
    String linked = ulid(4);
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
    Path plain = git.root.resolve("kitty-specs/plain");
    // A subdirectory replaced by a link to a directory outside.
    Files.delete(plain.resolve("sub/inner.md"));
    Files.delete(plain.resolve("sub"));
    Files.createSymbolicLink(plain.resolve("sub"), outside);
    Files.createSymbolicLink(plain.resolve("more"), outside);
    Files.createSymbolicLink(plain.resolve("direct.md"), outside.resolve("secret.md"));
    // A whole Mission directory replaced by a link to a directory outside that claims the same identity.
    Files.writeString(outside.resolve("meta.json"), meta(linked, "linked", null, null), StandardCharsets.UTF_8);
    deleteTree(git.root.resolve("kitty-specs/linked"));
    Files.createSymbolicLink(git.root.resolve("kitty-specs/linked"), outside);
    // A worktree entry in the git directory that names a directory which is not a working tree of this repository.
    Path forged = Files.createDirectories(git.root.resolve(".git/worktrees/forged"));
    Files.writeString(forged.resolve("gitdir"), outside.resolve(".git") + "\n", StandardCharsets.UTF_8);
    Files.writeString(forged.resolve("HEAD"), "ref: refs/heads/main\n", StandardCharsets.UTF_8);
    Files.createDirectories(outside.resolve("kitty-specs/plain"));
    Files.writeString(outside.resolve("kitty-specs/plain/secret.md"), SECRET, StandardCharsets.UTF_8);
    start();

    JsonNode workspaces = service.json("/undertakings/" + id + "/workspaces").get("workspaces");
    assertThat(workspaces).hasSize(1);
    String workspaceId = workspaces.get(0).get("workspaceId").asString();
    String root = "/undertakings/" + id + "/artefacts";
    assertThat(artefactIds(service.json(root + "?workspace=" + workspaceId))).containsExactly("meta.json", "spec.md");
    for (String artefact : List.of("sub/secret.md", "more/secret.md", "direct.md", "sub/inner.md")) {
      JsonNode problem = service.problem(403, root + "/content?artefact=" + RunningService.q(artefact) + "&workspace=" + workspaceId);
      assertThat(problem.get("reason").asString()).as(artefact).isEqualTo("symbolic_link");
    }
    assertThat(service.get(root + "/content?artefact=spec.md&workspace=" + workspaceId).body()).isEqualTo("spec\n");

    // The linked Mission directory is no working place of its undertaking; the committed material still reads.
    assertThat(service.json("/undertakings/" + linked + "/workspaces").get("workspaces")).isEmpty();
    assertThat(service.problem(404, "/undertakings/" + linked + "/artefacts?workspace=" + workspaceId).get("code").asString()).isEqualTo("workspace_not_found");
    assertThat(service.get("/undertakings/" + linked + "/artefacts/content?artefact=secret.md").body()).isEqualTo("committed\n");

    // kitty-specs itself replaced by a link: no undertaking has a working place there any more.
    Path specs = git.root.resolve("kitty-specs");
    Files.move(specs, temp.resolve("moved-specs"));
    Files.createSymbolicLink(specs, temp.resolve("moved-specs"));
    assertThat(service.json("/undertakings/" + id + "/workspaces").get("workspaces")).isEmpty();
    assertThat(service.problem(404, root + "/content?artefact=spec.md&workspace=" + workspaceId).get("code").asString()).isEqualTo("workspace_not_found");
  }

  @Test
  void readingChangesNothingInTheRepositoryOrItsWorkingTree() throws Exception {
    String id = ulid(5);
    String first = git.commit(MAIN, null, Map.of("kitty-specs/quiet/meta.json", meta(id, "quiet", null, "main"), "kitty-specs/quiet/spec.md", "one\n"));
    git.commit(MAIN, null, Map.of("kitty-specs/quiet/spec.md", "two\n"));
    git.commit("refs/heads/other", first, Map.of("kitty-specs/quiet/spec.md", "other\n"));
    git.checkout();
    Files.writeString(git.root.resolve("kitty-specs/quiet/spec.md"), "a draft\n", StandardCharsets.UTF_8);
    Map<String, String> before = fingerprint(git.root);
    start();

    String root = "/undertakings/" + id;
    String workspaceId = service.json(root + "/workspaces").get("workspaces").get(0).get("workspaceId").asString();
    for (String route :
        List.of(
            "/handshake",
            "/health",
            "/openapi.yaml",
            "/undertakings",
            root,
            root + "/artefacts",
            root + "/artefacts?ref=refs/heads/other",
            root + "/artefacts?revision=" + first,
            root + "/artefacts?workspace=" + workspaceId,
            root + "/artefacts/content?artefact=spec.md",
            root + "/artefacts/content?artefact=spec.md&revision=" + first,
            root + "/artefacts/content?artefact=spec.md&workspace=" + workspaceId,
            root + "/artefacts/revisions?artefact=spec.md",
            root + "/workspaces")) {
      assertThat(service.get(route).statusCode()).as(route).isEqualTo(200);
    }
    service.close();
    service = null;

    assertThat(fingerprint(git.root)).isEqualTo(before);
  }

  /** Every file and directory below a root, with its size and modification time. */
  private static Map<String, String> fingerprint(Path root) throws IOException {
    Map<String, String> entries = new TreeMap<>();
    try (Stream<Path> paths = Files.walk(root)) {
      for (Path path : paths.toList()) {
        BasicFileAttributes attributes = Files.readAttributes(path, BasicFileAttributes.class, java.nio.file.LinkOption.NOFOLLOW_LINKS);
        entries.put(root.relativize(path).toString(), (attributes.isDirectory() ? "dir" : attributes.size()) + "@" + attributes.lastModifiedTime().toMillis());
      }
    }
    return entries;
  }

  private static void deleteTree(Path directory) throws IOException {
    try (Stream<Path> paths = Files.walk(directory)) {
      for (Path path : paths.sorted(java.util.Comparator.reverseOrder()).toList()) {
        Files.delete(path);
      }
    }
  }
}
