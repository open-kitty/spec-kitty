package org.openkitty.custody.adapter.in.http;

import static org.assertj.core.api.Assertions.assertThat;
import static org.openkitty.custody.testsupport.GitFixture.meta;
import static org.openkitty.custody.testsupport.GitFixture.ulid;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.attribute.BasicFileAttributes;
import java.nio.file.attribute.FileTime;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.stream.Stream;
import org.eclipse.jgit.api.Git;
import org.eclipse.jgit.api.ResetCommand.ResetType;
import org.eclipse.jgit.lib.ObjectId;
import org.eclipse.jgit.lib.Repository;
import org.eclipse.jgit.revwalk.RevCommit;
import org.eclipse.jgit.revwalk.RevWalk;
import org.eclipse.jgit.storage.file.FileRepositoryBuilder;
import org.eclipse.jgit.treewalk.TreeWalk;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.openkitty.custody.testsupport.GitFixture;
import org.openkitty.custody.testsupport.RunningService;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

/**
 * Recording a revision (design disposition D17), against the running service and a real Git repository: what a recorded
 * revision is, what a working place that has the branch checked out looks like afterwards, and that every refusal leaves
 * the branch and the working files as they were. A service that was not started with writes records nothing, ever.
 */
class RecordRevisionTest {

  private static final String MAIN = "refs/heads/main";
  private static final String WORK = "refs/heads/kitty/mission-work";
  private static final String DIR = "kitty-specs/work/";
  private static final String SPEC = "# Specification\n\nAs it was.\n";

  @TempDir Path temp;

  private GitFixture git;
  private RunningService service;
  private final String id = ulid(1);

  @BeforeEach
  void repository() throws Exception {
    git = GitFixture.init(Files.createDirectory(temp.resolve("repo")));
  }

  @AfterEach
  void stop() {
    if (service != null) {
      service.close();
    }
    git.close();
  }

  private void start(String... flags) throws Exception {
    service = RunningService.start(git.root, temp.resolve("state"), flags);
  }

  /**
   * A repository whose main holds a README, and whose work branch holds the undertaking besides. Its remote says main is the
   * default branch, as a clone's does. Returns the work branch's tip.
   */
  private String seed() throws Exception {
    String base = seedWithoutRemote();
    git.remote("origin");
    git.ref("refs/remotes/origin/main", tip(MAIN));
    git.symbolicRef("refs/remotes/origin/HEAD", "refs/remotes/origin/main");
    return base;
  }

  /** The same with no remote at all: a repository made with {@code git init}, in which nothing says which branch is the default. */
  private String seedWithoutRemote() throws Exception {
    String base = git.commit(MAIN, null, Map.of("README.md", "a repository\n", "kitty-specs/other/keep.md", "another undertaking's folder\n"));
    Map<String, Object> files = new LinkedHashMap<>();
    files.put(DIR + "meta.json", meta(id, "work", "kitty/mission-work", "main"));
    files.put(DIR + "spec.md", SPEC);
    files.put(DIR + "notes/kept.md", "kept\n");
    files.put(DIR + "mission-type/software-dev.mission-type.yaml", "id: software-dev\n");
    files.put(DIR + "linked", new GitFixture.Link("notes"));
    return git.commit(WORK, base, files);
  }

  /** Points the main working tree at the work branch and checks it out: files and index, as {@code git switch} leaves them. */
  private void checkOutWork() throws Exception {
    git.repository().getRefDatabase().newUpdate("HEAD", false).link(WORK);
    git.checkout();
  }

  private String tip(String ref) throws IOException {
    return git.repository().getRefDatabase().exactRef(ref).getObjectId().name();
  }

  private static ObjectNode change(String artefact, String content) {
    return RunningService.JSON.createObjectNode().put("artefact", artefact).put("content", content);
  }

  private static ObjectNode fromWorkspace(String artefact) {
    return RunningService.JSON.createObjectNode().put("artefact", artefact).put("fromWorkspace", true);
  }

  private static ObjectNode request(String ref, String expected, ObjectNode... changes) {
    ObjectNode body = RunningService.JSON.createObjectNode();
    body.put("ref", ref).put("expectedRevision", expected).put("message", "record what was agreed");
    body.putObject("author").put("name", "A Performer").put("email", "performer@example.invalid");
    ArrayNode list = body.putArray("changes");
    for (ObjectNode change : changes) {
      list.add(change);
    }
    return body;
  }

  private HttpResponse<String> record(JsonNode body) throws Exception {
    return service.post("/undertakings/" + id + "/revisions", body.toString());
  }

  private JsonNode recorded(JsonNode body) throws Exception {
    HttpResponse<String> response = record(body);
    assertThat(response.statusCode()).as(response.body()).isEqualTo(201);
    return RunningService.JSON.readTree(response.body());
  }

  private JsonNode refused(int status, String code, JsonNode body) throws Exception {
    HttpResponse<String> response = record(body);
    assertThat(response.statusCode()).as(response.body()).isEqualTo(status);
    JsonNode problem = RunningService.JSON.readTree(response.body());
    assertThat(problem.get("code").asString()).isEqualTo(code);
    return problem;
  }

  private static String outcome(JsonNode receipt, int place, String artefact) {
    for (JsonNode one : receipt.get("workingPlaces").get(place).get("artefacts")) {
      if (one.get("artefactId").asString().equals(artefact)) {
        return one.get("outcome").asString();
      }
    }
    throw new AssertionError("no outcome for " + artefact + " in " + receipt);
  }

  /** The object id at a path of a commit; null when the commit has nothing there. */
  private String idAt(String commit, String path) throws IOException {
    Repository repository = git.repository();
    try (RevWalk walk = new RevWalk(repository);
        TreeWalk found = TreeWalk.forPath(repository, path, walk.parseCommit(ObjectId.fromString(commit)).getTree())) {
      return found == null ? null : found.getObjectId(0).name();
    }
  }

  /** Every file and directory below a root, with its size and modification time; {@code .git} left out when asked. */
  private static Map<String, String> fingerprint(Path root, boolean withGit) throws IOException {
    Map<String, String> entries = new TreeMap<>();
    try (Stream<Path> paths = Files.walk(root)) {
      for (Path path : paths.toList()) {
        String name = root.relativize(path).toString();
        if (!withGit && (name.equals(".git") || name.startsWith(".git/"))) {
          continue;
        }
        BasicFileAttributes attributes = Files.readAttributes(path, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
        entries.put(name, (attributes.isDirectory() ? "dir" : attributes.size()) + "@" + attributes.lastModifiedTime().toMillis());
      }
    }
    return entries;
  }

  /** What Git says of a working tree: JGit's own status, and the {@code git} program's when the machine has one. */
  private static void assertClean(Path workingTree, Repository repository) throws Exception {
    try (Git porcelain = new Git(repository)) {
      var status = porcelain.status().call();
      assertThat(status.isClean()).as("modified %s, changed %s, added %s, missing %s, untracked %s", status.getModified(), status.getChanged(), status.getAdded(), status.getMissing(), status.getUntracked()).isTrue();
    }
    realGit(workingTree, "status", "--porcelain").ifPresent(output -> assertThat(output).as("git status --porcelain").isEmpty());
  }

  /** The output of the {@code git} program, isolated from the machine's configuration; empty when there is no such program. */
  private static java.util.Optional<String> realGit(Path directory, String... arguments) throws Exception {
    List<String> command = new ArrayList<>(List.of("git"));
    command.addAll(List.of(arguments));
    ProcessBuilder builder = new ProcessBuilder(command).directory(directory.toFile()).redirectErrorStream(true);
    builder.environment().put("GIT_CONFIG_GLOBAL", "/dev/null");
    builder.environment().put("GIT_CONFIG_NOSYSTEM", "1");
    builder.environment().put("GIT_OPTIONAL_LOCKS", "0");
    Process process;
    try {
      process = builder.start();
    } catch (IOException noGit) {
      return java.util.Optional.empty();
    }
    String output = new String(process.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
    assertThat(process.waitFor(30, TimeUnit.SECONDS)).isTrue();
    assertThat(process.exitValue()).as(output).isZero();
    return java.util.Optional.of(output);
  }

  // (1) ---------------------------------------------------------------------------------------------------------------

  @Test
  void aRevisionCreatesAndRevisesArtefactsOnABranchNoWorkingPlaceHasCheckedOut() throws Exception {
    String before = seed();
    git.checkout(); // the main working tree is on main
    Map<String, String> workingTree = fingerprint(git.root, false);
    String main = tip(MAIN);
    start("--writes");

    JsonNode listing = service.json("/undertakings/" + id + "/artefacts");
    assertThat(listing.get("source").get("ref").asString()).isEqualTo(WORK);
    assertThat(listing.get("_links").get("record-revision").get("href").asString()).isEqualTo("/api/v1/undertakings/" + id + "/revisions");

    ObjectNode body = request(WORK, before, change("plan.md", "# Plan\n"), change("research/first/notes.md", "noted\n"), change("spec.md", "# Specification\n\nRevised.\n"), change("notes/kept.md", "kept\n"));
    body.put("body", "Why it was agreed.\n\nSigned-off-by: A Performer <performer@example.invalid>");
    HttpResponse<String> response = record(body);
    assertThat(response.statusCode()).as(response.body()).isEqualTo(201);
    JsonNode receipt = RunningService.JSON.readTree(response.body());
    String revision = receipt.get("revision").asString();

    assertThat(tip(WORK)).isEqualTo(revision);
    assertThat(receipt.get("previousRevision").asString()).isEqualTo(before);
    assertThat(receipt.get("ref").asString()).isEqualTo(WORK);
    assertThat(receipt.get("workingPlaces")).isEmpty();
    assertThat(response.headers().firstValue("Location")).hasValue(receipt.get("_links").get("artefacts").get("href").asString());
    List<String> changes = new ArrayList<>();
    receipt.get("artefacts").forEach(artefact -> changes.add(artefact.get("artefactId").asString() + " " + artefact.get("change").asString()));
    assertThat(changes).containsExactly("plan.md added", "research/first/notes.md added", "spec.md modified", "notes/kept.md unchanged");

    // What was recorded is what is read, at the revision the receipt names.
    assertThat(service.follow(receipt.get("artefacts").get(0).get("_links").get("content")).body()).isEqualTo("# Plan\n");
    assertThat(service.follow(receipt.get("artefacts").get(1).get("_links").get("content")).body()).isEqualTo("noted\n");
    assertThat(service.follow(receipt.get("artefacts").get(2).get("_links").get("content")).body()).isEqualTo("# Specification\n\nRevised.\n");
    JsonNode newest = service.followJson(receipt.get("artefacts").get(2).get("_links").get("revisions")).get("items").get(0);
    assertThat(newest.get("revision").asString()).isEqualTo(revision);
    assertThat(newest.get("author").asString()).isEqualTo("A Performer");
    assertThat(newest.get("summary").asString()).isEqualTo("record what was agreed");
    assertThat(newest.get("change").asString()).isEqualTo("modified");
    assertThat(service.json("/undertakings/" + id + "/artefacts").get("source").get("revision").asString()).isEqualTo(revision);

    // One commit on top of the revision that was read, by the author given, with the service's trailer among the trailers.
    try (RevWalk walk = new RevWalk(git.repository())) {
      RevCommit commit = walk.parseCommit(ObjectId.fromString(revision));
      assertThat(commit.getParentCount()).isEqualTo(1);
      assertThat(commit.getParent(0).name()).isEqualTo(before);
      assertThat(commit.getAuthorIdent().getName()).isEqualTo("A Performer");
      assertThat(commit.getAuthorIdent().getEmailAddress()).isEqualTo("performer@example.invalid");
      assertThat(commit.getCommitterIdent().toExternalString()).isEqualTo(commit.getAuthorIdent().toExternalString());
      assertThat(commit.getFullMessage())
          .startsWith("record what was agreed\n\nWhy it was agreed.\n\nSigned-off-by: A Performer <performer@example.invalid>\nRecorded-By: undertaking-custody-api ")
          .endsWith("\n");
    }

    // Everything the request did not name is the object it was: the other entries of each tree on the way.
    for (String untouched : List.of("README.md", "kitty-specs/other", DIR + "meta.json", DIR + "notes", DIR + "mission-type", DIR + "linked")) {
      assertThat(idAt(revision, untouched)).as(untouched).isNotNull().isEqualTo(idAt(before, untouched));
    }
    assertThat(tip(MAIN)).isEqualTo(main);
    // No working place has the branch checked out: no working file was touched.
    assertThat(fingerprint(git.root, false)).isEqualTo(workingTree);
  }

  // (2) ---------------------------------------------------------------------------------------------------------------

  @Test
  void aWriteBasedOnARevisionTheBranchHasLeftIsRefusedWithTheCurrentOneAndChangesNothing() throws Exception {
    String read = seed();
    checkOutWork();
    String moved = git.commitFromOutside(WORK, Map.of(DIR + "spec.md", "someone else's revision\n"));
    Map<String, String> workingTree = fingerprint(git.root, false);
    start("--writes");

    JsonNode problem = refused(409, "revision_conflict", request(WORK, read, change("spec.md", "mine\n")));

    assertThat(problem.get("currentRevision").asString()).isEqualTo(moved);
    assertThat(tip(WORK)).isEqualTo(moved);
    assertThat(fingerprint(git.root, false)).isEqualTo(workingTree);
    assertThat(service.get("/undertakings/" + id + "/artefacts/content?artefact=spec.md&ref=" + RunningService.q(WORK)).body()).isEqualTo("someone else's revision\n");
  }

  // (3) ---------------------------------------------------------------------------------------------------------------

  @Test
  void ofTwoWritesThisServiceReceivesAtOnceFromTheSameRevisionExactlyOneIsRecorded() throws Exception {
    String base = seed();
    start("--writes");
    CountDownLatch together = new CountDownLatch(1);
    ExecutorService pool = Executors.newFixedThreadPool(2);
    try {
      List<Future<HttpResponse<String>>> answers = new ArrayList<>();
      for (String content : List.of("the first\n", "the second\n")) {
        answers.add(
            pool.submit(
                () -> {
                  together.await();
                  return record(request(WORK, base, change("spec.md", content)));
                }));
      }
      together.countDown();
      List<Integer> statuses = new ArrayList<>();
      String winner = null;
      for (Future<HttpResponse<String>> answer : answers) {
        HttpResponse<String> response = answer.get(60, TimeUnit.SECONDS);
        statuses.add(response.statusCode());
        JsonNode body = RunningService.JSON.readTree(response.body());
        if (response.statusCode() == 201) {
          winner = body.get("revision").asString();
        } else {
          assertThat(body.get("code").asString()).isEqualTo("revision_conflict");
        }
      }
      assertThat(statuses).containsExactlyInAnyOrder(201, 409);
      assertThat(tip(WORK)).isEqualTo(winner);
      try (RevWalk walk = new RevWalk(git.repository())) {
        assertThat(walk.parseCommit(ObjectId.fromString(winner)).getParent(0).name()).isEqualTo(base);
      }
    } finally {
      pool.shutdownNow();
    }
  }

  // (4) ---------------------------------------------------------------------------------------------------------------

  @Test
  void aCleanWorkingPlaceOnTheBranchHoldsTheNewRevisionAfterwardsAndIsStillClean() throws Exception {
    String before = seed();
    checkOutWork();
    start("--writes");

    JsonNode receipt = recorded(request(WORK, before, change("spec.md", "# Specification\n\nRevised.\n"), change("tasks/WP01.md", "the first work package\n")));

    assertThat(receipt.get("workingPlaces")).hasSize(1);
    assertThat(outcome(receipt, 0, "spec.md")).isEqualTo("updated");
    assertThat(outcome(receipt, 0, "tasks/WP01.md")).isEqualTo("updated");
    assertThat(Files.readString(git.root.resolve(DIR + "spec.md"))).isEqualTo("# Specification\n\nRevised.\n");
    assertThat(Files.readString(git.root.resolve(DIR + "tasks/WP01.md"))).isEqualTo("the first work package\n");
    assertThat(Files.readString(git.root.resolve(DIR + "notes/kept.md"))).isEqualTo("kept\n");
    try (Stream<Path> left = Files.list(git.root.resolve(DIR))) {
      assertThat(left.map(path -> path.getFileName().toString())).as("no temporary file is left").noneMatch(name -> name.startsWith(".custody-"));
    }
    assertClean(git.root, git.repository());
    // The index is given back last: whoever could take its lock earlier would find the new index beside the old file, and
    // a commit of everything there would silently revert the revision. A rename is what sets the change time.
    if (Files.getFileStore(git.root).supportsFileAttributeView("unix")) {
      FileTime index = (FileTime) Files.getAttribute(git.root.resolve(".git/index"), "unix:ctime");
      assertThat(index).isGreaterThanOrEqualTo((FileTime) Files.getAttribute(git.root.resolve(DIR + "spec.md"), "unix:ctime"));
      assertThat(index).isGreaterThanOrEqualTo((FileTime) Files.getAttribute(git.root.resolve(DIR + "tasks/WP01.md"), "unix:ctime"));
    }

    // A second revision on top: the index the first one wrote is one Git and this service read again.
    JsonNode second = recorded(request(WORK, receipt.get("revision").asString(), change("spec.md", "# Specification\n\nRevised twice.\n")));
    assertThat(outcome(second, 0, "spec.md")).isEqualTo("updated");
    assertClean(git.root, git.repository());
  }

  @Test
  void aLinkedWorkingPlaceOnTheBranchIsBroughtAlongAndPlacesOnOtherBranchesAreNotTouched() throws Exception {
    String before = seed();
    git.checkout(); // the main working tree stays on main
    Path linked = git.linkedWorktree(temp.resolve("lane"), "kitty/mission-work");
    Path admin = git.root.resolve(".git/worktrees/lane");
    try (Repository lane = new FileRepositoryBuilder().setGitDir(admin.toFile()).setWorkTree(linked.toFile()).build()) {
      try (Git porcelain = new Git(lane)) {
        porcelain.reset().setMode(ResetType.HARD).call(); // files and an index of its own, as `git worktree add` leaves them
      }
      assertThat(admin.resolve("index")).exists();
      Map<String, String> mainTree = fingerprint(git.root, false);
      String mainIndex = Files.getLastModifiedTime(git.root.resolve(".git/index")).toString();
      start("--writes");

      JsonNode receipt = recorded(request(WORK, before, change("spec.md", "revised in the lane's branch\n")));

      assertThat(receipt.get("workingPlaces")).hasSize(1);
      assertThat(outcome(receipt, 0, "spec.md")).isEqualTo("updated");
      assertThat(Files.readString(linked.resolve(DIR + "spec.md"))).isEqualTo("revised in the lane's branch\n");
      assertClean(linked, lane);
      assertThat(fingerprint(git.root, false)).as("the main working tree, on another branch").isEqualTo(mainTree);
      assertThat(Files.getLastModifiedTime(git.root.resolve(".git/index")).toString()).isEqualTo(mainIndex);

      // The same place, its HEAD naming the branch by another name for it.
      git.symbolicRef("refs/heads/another-name-for-work", WORK);
      Files.writeString(admin.resolve("HEAD"), "ref: refs/heads/another-name-for-work\n");
      JsonNode second = recorded(request(WORK, receipt.get("revision").asString(), change("spec.md", "revised once more\n")));
      assertThat(second.get("workingPlaces")).hasSize(1);
      assertThat(outcome(second, 0, "spec.md")).isEqualTo("updated");
      assertClean(linked, lane);
    }
  }

  // (5) ---------------------------------------------------------------------------------------------------------------

  @Test
  void aWorkingFileThatDiffersRefusesTheWriteUnlessTheConsumerKnowinglyLeavesIt() throws Exception {
    String before = seed();
    checkOutWork();
    Path spec = git.root.resolve(DIR + "spec.md");
    Files.writeString(spec, "someone's draft\n", StandardCharsets.UTF_8);
    Map<String, String> workingTree = fingerprint(git.root, false);
    start("--writes", "--working-drafts");
    String workspaceId = service.json("/undertakings/" + id + "/workspaces").get("workspaces").get(0).get("workspaceId").asString();

    // By default nothing is written, and the answer names where the drafts are.
    ObjectNode write = request(WORK, before, change("spec.md", "recorded through custody\n"), change("notes/kept.md", "kept, and revised\n"), change("plan.md", "# Plan\n"));
    JsonNode problem = refused(409, "draft_conflict", write);
    assertThat(problem.get("drafts")).hasSize(1);
    assertThat(problem.get("drafts").get(0).get("workspaceId").asString()).isEqualTo(workspaceId);
    List<String> drafts = new ArrayList<>();
    problem.get("drafts").get(0).get("artefacts").forEach(artefact -> drafts.add(artefact.asString()));
    assertThat(drafts).containsExactly("spec.md");
    assertThat(tip(WORK)).isEqualTo(before);
    assertThat(fingerprint(git.root, false)).isEqualTo(workingTree);
    assertThat(git.root.resolve(".git/index.lock")).doesNotExist();
    refused(409, "draft_conflict", write.deepCopy().put("onDraft", "refuse"));
    refused(400, "request_invalid", write.deepCopy().put("onDraft", "overwrite"));
    assertThat(tip(WORK)).isEqualTo(before);

    JsonNode receipt = recorded(request(WORK, before, change("spec.md", "recorded through custody\n")).put("onDraft", "leave"));
    String revision = receipt.get("revision").asString();

    assertThat(outcome(receipt, 0, "spec.md")).isEqualTo("left_as_draft");
    assertThat(Files.readString(spec)).isEqualTo("someone's draft\n");
    assertThat(tip(WORK)).isEqualTo(revision);
    JsonNode workspace = service.json("/undertakings/" + id + "/workspaces").get("workspaces").get(0);
    assertThat(workspace.get("revision").asString()).isEqualTo(revision);
    assertThat(workspace.get("drafts")).hasSize(1);
    assertThat(workspace.get("drafts").get(0).get("artefactId").asString()).isEqualTo("spec.md");
    assertThat(workspace.get("drafts").get(0).get("change").asString()).isEqualTo("modified");
    // Git says the same: the file is changed against the new revision, and nothing is staged.
    realGit(git.root, "status", "--porcelain").ifPresent(status -> assertThat(status).isEqualTo(" M " + DIR + "spec.md\n"));

    // The other way on from the refusal: publish the draft. The working place then holds what was recorded.
    ObjectNode publish = request(WORK, revision, fromWorkspace("spec.md"));
    publish.put("workspace", workspaceId);
    JsonNode published = recorded(publish);
    assertThat(outcome(published, 0, "spec.md")).isEqualTo("unchanged");
    assertThat(service.follow(published.get("artefacts").get(0).get("_links").get("content")).body()).isEqualTo("someone's draft\n");
    assertClean(git.root, git.repository());
  }

  // (6) ---------------------------------------------------------------------------------------------------------------

  @Test
  void aWorkingDraftIsRecordedAsItIsAndTheWorkingPlaceIsCleanAfterwards() throws Exception {
    String before = seed();
    checkOutWork();
    // What the index holds of the published files is older than they are: an earlier draft staged, a deletion staged, and a
    // new file only announced (git add -N). None of it may outlive the publication, or the next commit there undoes it.
    Files.writeString(git.root.resolve(DIR + "spec.md"), "an earlier draft\n", StandardCharsets.UTF_8);
    try (Git porcelain = new Git(git.repository())) {
      porcelain.add().addFilepattern(DIR + "spec.md").call();
      porcelain.rm().setCached(true).addFilepattern(DIR + "notes/kept.md").call();
    }
    Files.writeString(git.root.resolve(DIR + "spec.md"), "written in the working place\n", StandardCharsets.UTF_8);
    Files.writeString(git.root.resolve(DIR + "notes/kept.md"), "kept, and revised\n", StandardCharsets.UTF_8);
    Files.createDirectory(git.root.resolve(DIR + "tasks"));
    Files.writeString(git.root.resolve(DIR + "tasks/WP01.md"), "a new work package\n", StandardCharsets.UTF_8);
    realGit(git.root, "add", "-N", DIR + "tasks/WP01.md");
    start("--writes", "--working-drafts");
    String workspaceId = service.json("/undertakings/" + id + "/workspaces").get("workspaces").get(0).get("workspaceId").asString();

    // Without the working place named, a draft cannot be asked for; with one on another branch, neither.
    refused(400, "request_invalid", request(WORK, before, fromWorkspace("spec.md")));

    ObjectNode body = request(WORK, before, fromWorkspace("spec.md"), fromWorkspace("tasks/WP01.md"), fromWorkspace("notes/kept.md"));
    body.put("workspace", workspaceId);
    JsonNode receipt = recorded(body);

    assertThat(service.follow(receipt.get("artefacts").get(0).get("_links").get("content")).body()).isEqualTo("written in the working place\n");
    assertThat(service.follow(receipt.get("artefacts").get(1).get("_links").get("content")).body()).isEqualTo("a new work package\n");
    assertThat(receipt.get("workingPlaces").get(0).get("workspaceId").asString()).isEqualTo(workspaceId);
    assertThat(outcome(receipt, 0, "spec.md")).isEqualTo("unchanged");
    assertThat(outcome(receipt, 0, "tasks/WP01.md")).isEqualTo("unchanged");
    assertThat(outcome(receipt, 0, "notes/kept.md")).isEqualTo("unchanged");
    assertThat(service.json("/undertakings/" + id + "/workspaces").get("workspaces").get(0).get("drafts")).isEmpty();
    assertClean(git.root, git.repository());
  }

  @Test
  void aDraftThatIsNotTextOrIsTooLargeIsNotRecorded() throws Exception {
    String before = seed();
    checkOutWork();
    Files.write(git.root.resolve(DIR + "spec.md"), new byte[] {(byte) 0xff, (byte) 0xfe, 0x00});
    Files.write(git.root.resolve(DIR + "big.md"), new byte[2 * 1024 * 1024 + 1]);
    start("--writes", "--working-drafts");
    String workspaceId = service.json("/undertakings/" + id + "/workspaces").get("workspaces").get(0).get("workspaceId").asString();

    ObjectNode notText = request(WORK, before, fromWorkspace("spec.md"));
    notText.put("workspace", workspaceId);
    refused(415, "artefact_not_text", notText);
    ObjectNode tooLarge = request(WORK, before, fromWorkspace("big.md"));
    tooLarge.put("workspace", workspaceId);
    refused(413, "artefact_too_large", tooLarge);
    refused(413, "artefact_too_large", request(WORK, before, change("spec.md", "x".repeat(2 * 1024 * 1024 + 1))));
    refused(415, "artefact_not_text", request(WORK, before, change("spec.md", "a NUL \u0000 inside")));

    assertThat(tip(WORK)).isEqualTo(before);
  }

  // (7) ---------------------------------------------------------------------------------------------------------------

  @Test
  void aServiceStartedWithoutWritesRecordsNothingAndLinksToNoWayOfRecording() throws Exception {
    String before = seed();
    checkOutWork();
    Map<String, String> everything = fingerprint(git.root, true);
    start("--working-drafts");

    assertThat(service.json("").get("capabilities").get("writes").asBoolean()).isFalse();
    assertThat(service.endpoint.get("writes").asBoolean()).isFalse();
    refused(403, "writes_disabled", request(WORK, before, change("spec.md", "never\n")));
    // Refused whatever the request is, before anything of it is read.
    HttpResponse<String> notEvenJson =
        service.send(
            HttpRequest.newBuilder(URI.create(service.url("/undertakings/" + id + "/revisions")))
                .header("Authorization", "Bearer " + service.token)
                .header("Content-Type", "text/plain")
                .POST(HttpRequest.BodyPublishers.ofString("not a request"))
                .build());
    assertThat(notEvenJson.statusCode()).isEqualTo(403);
    assertThat(notEvenJson.body()).contains("writes_disabled");
    for (String answer : List.of("/undertakings", "/undertakings/" + id, "/undertakings/" + id + "/artefacts", "/undertakings/" + id + "/artefacts?ref=" + RunningService.q(WORK))) {
      assertThat(service.get(answer).body()).as(answer).doesNotContain("record-revision").doesNotContain("/revisions\"");
    }
    service.close();
    service = null;

    assertThat(fingerprint(git.root, true)).isEqualTo(everything);
  }

  @Test
  void theDefaultBranchAndTheBranchesTheLauncherProtectsAreNotWritten() throws Exception {
    String work = seed();
    String frozen = git.commit("refs/heads/kitty/frozen", work, Map.of(DIR + "spec.md", "frozen\n"));
    String main = git.commit(MAIN, null, Map.of(DIR + "meta.json", meta(id, "work", null, "main"), DIR + "spec.md", "landed\n"));
    git.remote("origin");
    git.ref("refs/remotes/origin/main", main);
    git.symbolicRef("refs/remotes/origin/HEAD", "refs/remotes/origin/main");
    git.symbolicRef("refs/heads/another-name-for-main", MAIN);
    start("--writes", "--protected-ref", "refs/heads/kitty/frozen");

    assertThat(service.json("").get("capabilities").get("writes").asBoolean()).isTrue();
    assertThat(service.endpoint.get("writes").asBoolean()).isTrue();
    refused(403, "ref_protected", request(MAIN, main, change("spec.md", "straight to main\n")));
    refused(403, "ref_protected", request("refs/heads/kitty/frozen", frozen, change("spec.md", "thawed\n")));
    refused(403, "ref_not_writable", request("refs/remotes/origin/main", main, change("spec.md", "the remote's\n")));
    // What protects a branch is its name, so a second name for it is not a way in.
    refused(403, "ref_not_writable", request("refs/heads/another-name-for-main", main, change("spec.md", "by another name\n")));
    assertThat(tip(MAIN)).isEqualTo(main);
    assertThat(tip("refs/heads/kitty/frozen")).isEqualTo(frozen);
    assertThat(tip("refs/remotes/origin/main")).isEqualTo(main);

    // The links say the same: a way to record only where it would not be refused outright.
    String artefacts = "/undertakings/" + id + "/artefacts";
    assertThat(service.json(artefacts + "?ref=" + RunningService.q(MAIN)).get("_links").has("record-revision")).isFalse();
    assertThat(service.json(artefacts + "?ref=" + RunningService.q("refs/heads/kitty/frozen")).get("_links").has("record-revision")).isFalse();
    assertThat(service.json(artefacts + "?ref=" + RunningService.q("refs/remotes/origin/main")).get("_links").has("record-revision")).isFalse();
    assertThat(service.json(artefacts + "?revision=" + work).get("_links").has("record-revision")).isFalse();
    assertThat(service.json(artefacts + "?ref=" + RunningService.q(WORK)).get("_links").has("record-revision")).isTrue();
    assertThat(service.json("/undertakings/" + id).get("source").get("ref").asString()).isEqualTo(MAIN);
    assertThat(service.json("/undertakings/" + id).get("_links").has("record-revision")).isFalse();

    recorded(request(WORK, work, change("spec.md", "on its own branch\n")));
  }

  @Test
  void theDefaultBranchIsWrittenOnlyWhenTheLauncherOpenedIt() throws Exception {
    seed();
    String main = git.commit(MAIN, null, Map.of(DIR + "meta.json", meta(id, "work", null, "main"), DIR + "spec.md", "landed\n"));
    git.remote("origin");
    git.ref("refs/remotes/origin/main", main);
    git.symbolicRef("refs/remotes/origin/HEAD", "refs/remotes/origin/main");
    start("--writes", "--write-default-branch");

    assertThat(service.json("/undertakings/" + id).get("_links").has("record-revision")).isTrue();
    JsonNode receipt = recorded(request(MAIN, main, change("spec.md", "landed, and revised\n")));

    assertThat(tip(MAIN)).isEqualTo(receipt.get("revision").asString());
    assertThat(tip("refs/remotes/origin/main")).isEqualTo(main);
  }

  @Test
  void whatIsNotAnArtefactToWriteIsRefusedAndNothingChanges() throws Exception {
    String before = seed();
    String elsewhere = git.commit("refs/heads/elsewhere", null, Map.of("README.md", "no undertaking here\n"));
    checkOutWork();
    Map<String, String> workingTree = fingerprint(git.root, false);
    start("--writes");

    assertThat(refused(403, "artefact_not_writable", request(WORK, before, change("meta.json", "{}\n"))).get("reason").asString()).isEqualTo("undertaking_record");
    assertThat(refused(403, "artefact_not_writable", request(WORK, before, change("META.JSON", "{}\n"))).get("reason").asString()).isEqualTo("undertaking_record");
    assertThat(refused(403, "artefact_not_writable", request(WORK, before, change("mission-type/software-dev.mission-type.yaml", "id: other\n"))).get("reason").asString())
        .isEqualTo("recorded_definition");
    assertThat(refused(403, "artefact_not_writable", request(WORK, before, change("mission-type/templates/new.md", "x\n"))).get("reason").asString()).isEqualTo("recorded_definition");
    assertThat(refused(403, "artefact_refused", request(WORK, before, change("keys/id_rsa", "x\n"))).get("reason").asString()).isEqualTo("credential_name");
    assertThat(refused(403, "artefact_refused", request(WORK, before, change(".hidden/x.md", "x\n"))).get("reason").asString()).isEqualTo("dot_segment");
    assertThat(refused(403, "artefact_refused", request(WORK, before, change("status.json", "{}\n"))).get("reason").asString()).isEqualTo("events_record");
    // Through a committed symbolic link, onto one, onto a folder, and below a file: none is a place for a file.
    assertThat(refused(403, "artefact_refused", request(WORK, before, change("linked/x.md", "x\n"))).get("reason").asString()).isEqualTo("symbolic_link");
    assertThat(refused(403, "artefact_refused", request(WORK, before, change("linked", "x\n"))).get("reason").asString()).isEqualTo("symbolic_link");
    assertThat(refused(403, "artefact_refused", request(WORK, before, change("notes", "x\n"))).get("reason").asString()).isEqualTo("not_a_file");
    assertThat(refused(403, "artefact_refused", request(WORK, before, change("spec.md/inside.md", "x\n"))).get("reason").asString()).isEqualTo("not_a_file");
    refused(400, "artefact_invalid", request(WORK, before, change("../other/keep.md", "x\n")));
    refused(400, "artefact_invalid", request(WORK, before, change("aux.md", "a name Windows keeps for a device\n")));
    refused(400, "artefact_invalid", request(WORK, before, change("notes/git~1/x.md", "another spelling of .git\n")));
    refused(404, "ref_not_found", request("refs/heads/elsewhere", elsewhere, change("spec.md", "x\n")));
    refused(404, "ref_not_found", request("refs/heads/no-such-branch", before, change("spec.md", "x\n")));
    refused(404, "undertaking_not_found", service.post("/undertakings/" + ulid(99) + "/revisions", request(WORK, before, change("spec.md", "x\n")).toString()));
    refused(409, "nothing_to_record", request(WORK, before, change("spec.md", SPEC), change("notes/kept.md", "kept\n")));

    assertThat(tip(WORK)).isEqualTo(before);
    assertThat(tip("refs/heads/elsewhere")).isEqualTo(elsewhere);
    assertThat(fingerprint(git.root, false)).isEqualTo(workingTree);
    assertClean(git.root, git.repository());
  }

  private JsonNode refused(int status, String code, HttpResponse<String> response) throws Exception {
    assertThat(response.statusCode()).as(response.body()).isEqualTo(status);
    JsonNode problem = RunningService.JSON.readTree(response.body());
    assertThat(problem.get("code").asString()).isEqualTo(code);
    return problem;
  }

  @Test
  void aWorkingPlaceSomeoneElseIsChangingRefusesTheWriteBeforeTheBranchMoves() throws Exception {
    String before = seed();
    checkOutWork();
    Path lock = Files.writeString(git.root.resolve(".git/index.lock"), "");
    Map<String, String> workingTree = fingerprint(git.root, false);
    start("--writes");

    refused(409, "working_place_busy", request(WORK, before, change("spec.md", "while a commit is under way\n")));

    assertThat(tip(WORK)).isEqualTo(before);
    assertThat(fingerprint(git.root, false)).isEqualTo(workingTree);
    assertThat(lock).as("the other process's lock is not this service's to remove").exists();

    // Nor while another working place's index is locked, whatever it has checked out now: this may be a switch to the
    // branch, which has read the branch and says so in HEAD only when it is done.
    Files.delete(lock);
    git.linkedWorktree(temp.resolve("lane"), "main");
    lock = Files.writeString(git.root.resolve(".git/worktrees/lane/index.lock"), "");
    refused(409, "working_place_busy", request(WORK, before, change("spec.md", "while a commit is under way\n")));
    assertThat(tip(WORK)).isEqualTo(before);
    assertThat(git.root.resolve(".git/index.lock")).doesNotExist();

    // When the other process is done, the same request is recorded.
    Files.delete(lock);
    recorded(request(WORK, before, change("spec.md", "while a commit is under way\n")));
    assertClean(git.root, git.repository());
  }

  @Test
  void whatIsStagedInAWorkingPlaceRefusesTheWriteAndIsNeverReplaced() throws Exception {
    String before = seed();
    checkOutWork();
    Path spec = git.root.resolve(DIR + "spec.md");
    Files.writeString(spec, "staged by its author\n", StandardCharsets.UTF_8);
    try (Git porcelain = new Git(git.repository())) {
      porcelain.add().addFilepattern(DIR + "spec.md").call();
    }
    start("--writes");

    JsonNode problem = refused(409, "draft_conflict", request(WORK, before, change("spec.md", "recorded through custody\n")));
    assertThat(problem.get("drafts").get(0).get("artefacts").get(0).asString()).isEqualTo("spec.md");
    assertThat(tip(WORK)).isEqualTo(before);

    JsonNode receipt = recorded(request(WORK, before, change("spec.md", "recorded through custody\n")).put("onDraft", "leave"));

    assertThat(outcome(receipt, 0, "spec.md")).isEqualTo("left_as_draft");
    assertThat(Files.readString(spec)).isEqualTo("staged by its author\n");
    // Still staged, now against the new revision.
    realGit(git.root, "status", "--porcelain").ifPresent(status -> assertThat(status).isEqualTo("M  " + DIR + "spec.md\n"));
    realGit(git.root, "show", ":" + DIR + "spec.md").ifPresent(staged -> assertThat(staged).isEqualTo("staged by its author\n"));
  }

  @Test
  void aBodyThatIsNotTheContractsFormIsRefusedAndNothingIsRecorded() throws Exception {
    String before = seed();
    start("--writes");
    String path = "/undertakings/" + id + "/revisions";
    String valid = request(WORK, before, change("spec.md", "x\n")).toString();

    ObjectNode unknown = request(WORK, before, change("spec.md", "x\n"));
    unknown.put("force", true);
    refused(400, "request_invalid", unknown);
    ObjectNode unknownInChange = request(WORK, before, change("spec.md", "x\n").put("mode", "755"));
    refused(400, "request_invalid", unknownInChange);
    ObjectNode noAuthor = request(WORK, before, change("spec.md", "x\n"));
    noAuthor.remove("author");
    refused(400, "request_invalid", noAuthor);
    ObjectNode twoLines = request(WORK, before, change("spec.md", "x\n"));
    twoLines.put("message", "a summary\nand a second line");
    refused(400, "request_invalid", twoLines);
    ObjectNode forgedAuthor = request(WORK, before, change("spec.md", "x\n"));
    ((ObjectNode) forgedAuthor.get("author")).put("name", "A <b@c> Performer");
    refused(400, "request_invalid", forgedAuthor);
    ObjectNode ownTrailer = request(WORK, before, change("spec.md", "x\n"));
    for (String forged : List.of("Recorded-By: someone else", " Recorded-By: someone else", "recorded-by : someone else", "signed off\n\n Recorded-By: someone else")) {
      ownTrailer.put("body", forged);
      refused(400, "request_invalid", ownTrailer);
    }
    refused(400, "request_invalid", request(WORK, before));
    refused(400, "request_invalid", request(WORK, before, change("spec.md", "x\n"), change("SPEC.md", "y\n")));
    refused(400, "request_invalid", request(WORK, before, change("spec.md", "x\n").put("fromWorkspace", true)));
    refused(400, "request_invalid", service.post(path, valid + " {}"));
    refused(400, "request_invalid", service.post(path, valid.replaceFirst("\\{", "{\"ref\":\"refs/heads/other\",")));
    refused(400, "request_invalid", service.post(path, "[" + valid + "]"));
    refused(400, "request_invalid", service.post(path, ""));
    // Far more changes than a request may hold: refused as it is read, before all of it is built.
    String empties = "{\"changes\":[" + "{},".repeat(2_700_000) + "{}]}";
    assertThat(refused(400, "request_invalid", service.post(path, empties)).get("detail").asString()).contains("at most 64");
    HttpRequest.Builder utf16 =
        HttpRequest.newBuilder(URI.create(service.url(path)))
            .header("Authorization", "Bearer " + service.token)
            .header("Content-Type", "application/json")
            .POST(HttpRequest.BodyPublishers.ofString(valid, StandardCharsets.UTF_16LE));
    refused(400, "request_invalid", service.send(utf16.build()));
    refused(400, "revision_invalid", request(WORK, "main", change("spec.md", "x\n")));
    refused(400, "ref_invalid", request("kitty/mission-work", before, change("spec.md", "x\n")));
    refused(400, "parameter_invalid", service.post(path + "?ref=" + RunningService.q(WORK), valid));
    HttpResponse<String> form =
        service.send(
            HttpRequest.newBuilder(URI.create(service.url(path)))
                .header("Authorization", "Bearer " + service.token)
                .header("Content-Type", "application/x-www-form-urlencoded")
                .POST(HttpRequest.BodyPublishers.ofString("ref=" + RunningService.q(WORK)))
                .build());
    refused(415, "bad_request", form);

    assertThat(tip(WORK)).isEqualTo(before);
  }

  // (9) ---------------------------------------------------------------------------------------------------------------

  @Test
  void aWriteIsGuardedAsAReadIs() throws Exception {
    String before = seed();
    start("--writes");
    String path = "/undertakings/" + id + "/revisions";
    String valid = request(WORK, before, change("spec.md", "from a page in a browser\n")).toString();

    HttpRequest.Builder withoutToken = HttpRequest.newBuilder(URI.create(service.url(path))).header("Content-Type", "application/json").POST(HttpRequest.BodyPublishers.ofString(valid));
    assertThat(service.send(withoutToken.build()).statusCode()).isEqualTo(401);
    for (String[] header : new String[][] {{"Origin", "http://127.0.0.1:" + service.port}, {"Origin", "https://example.org"}, {"Sec-Fetch-Site", "same-origin"}, {"Sec-Fetch-Site", "cross-site"}}) {
      refused(403, "request_refused", service.post(path, valid, header[0], header[1]));
    }

    assertThat(tip(WORK)).isEqualTo(before);
  }

  // (10) Protection that does not fail open ---------------------------------------------------------------------------

  @Test
  void whereNothingSaysWhichBranchIsTheDefaultEveryWriteIsRefusedAndNoWayOfRecordingIsOffered() throws Exception {
    String before = seedWithoutRemote();
    String main = git.commit(MAIN, null, Map.of(DIR + "meta.json", meta(id, "work", null, "main"), DIR + "spec.md", "landed\n"));
    start("--writes");

    // No remote at all.
    assertNothingIsWritten(main, before);
    // As after `git remote add` and `git push -u`: a remote, and no refs/remotes/origin/HEAD.
    git.remote("origin");
    git.ref("refs/remotes/origin/main", main);
    assertNothingIsWritten(main, before);
    // As after the remote renamed its default and `git fetch --prune`: HEAD names a branch that is gone.
    git.symbolicRef("refs/remotes/origin/HEAD", "refs/remotes/origin/master");
    assertNothingIsWritten(main, before);
    // Another remote whose HEAD is there does not say what the first one's default is now.
    git.remote("upstream");
    git.ref("refs/remotes/upstream/trunk", main);
    git.symbolicRef("refs/remotes/upstream/HEAD", "refs/remotes/upstream/trunk");
    assertNothingIsWritten(main, before);
    git.deleteRef("refs/remotes/upstream/HEAD");

    // Made known while the service runs, it is known to the next request; taken away again, so is that.
    git.symbolicRef("refs/remotes/origin/HEAD", "refs/remotes/origin/main");
    assertThat(service.json("/undertakings/" + id + "/artefacts?ref=" + RunningService.q(WORK)).get("_links").has("record-revision")).isTrue();
    String recorded = recorded(request(WORK, before, change("spec.md", "on its own branch\n"))).get("revision").asString();
    git.deleteRef("refs/remotes/origin/HEAD");
    assertNothingIsWritten(main, recorded);
  }

  private void assertNothingIsWritten(String main, String work) throws Exception {
    for (ObjectNode write : List.of(request(MAIN, main, change("spec.md", "straight to main\n")), request(WORK, work, change("spec.md", "once more\n")))) {
      JsonNode problem = refused(403, "ref_protected", write);
      assertThat(problem.get("detail").asString()).contains("--write-default-branch").contains("--protected-ref").contains("set-head");
    }
    assertThat(tip(MAIN)).isEqualTo(main);
    assertThat(tip(WORK)).isEqualTo(work);
    for (String answer : List.of("/undertakings", "/undertakings/" + id, "/undertakings/" + id + "/artefacts?ref=" + RunningService.q(MAIN), "/undertakings/" + id + "/artefacts?ref=" + RunningService.q(WORK))) {
      assertThat(service.get(answer).body()).as(answer).doesNotContain("record-revision");
    }
  }

  @Test
  void aLauncherThatOpensTheDefaultBranchNamesWhatIsProtectedItself() throws Exception {
    String before = seedWithoutRemote();
    String main = git.commit(MAIN, null, Map.of(DIR + "meta.json", meta(id, "work", null, "main"), DIR + "spec.md", "landed\n"));
    git.symbolicRef("refs/heads/another-name-for-work", WORK);
    git.ref("refs/heads/kitty/trunk", before);
    git.symbolicRef("refs/heads/kitty/release", "refs/heads/kitty/trunk");
    start("--writes", "--write-default-branch", "--protected-ref=refs/heads/main", "--protected-ref=refs/heads/kitty/release");

    refused(403, "ref_protected", request(MAIN, main, change("spec.md", "straight to main\n")));
    assertThat(tip(MAIN)).isEqualTo(main);
    // The branch behind a protected second name is protected with it: moving it would move what the name stands for.
    refused(403, "ref_protected", request("refs/heads/kitty/trunk", before, change("spec.md", "behind the name\n")));
    assertThat(service.json("/undertakings/" + id + "/artefacts?ref=" + RunningService.q(MAIN)).get("_links").has("record-revision")).isFalse();
    // Another name for a branch is never written, so no way of recording is offered from it either.
    assertThat(service.json("/undertakings/" + id + "/artefacts?ref=" + RunningService.q("refs/heads/another-name-for-work")).get("_links").has("record-revision")).isFalse();
    assertThat(service.json("/undertakings/" + id + "/artefacts?ref=" + RunningService.q(WORK)).get("_links").has("record-revision")).isTrue();
    JsonNode receipt = recorded(request(WORK, before, change("spec.md", "on its own branch\n")));
    assertThat(tip(WORK)).isEqualTo(receipt.get("revision").asString());
  }

  // (11) Working places: line endings, drafts, operations under way ---------------------------------------------------

  /** The {@code git} program's exit code and output, isolated from the machine's configuration. */
  private static Map.Entry<Integer, String> realGitResult(Path directory, String... arguments) throws Exception {
    List<String> command = new ArrayList<>(List.of("git", "-c", "user.name=Someone", "-c", "user.email=someone@example.invalid"));
    command.addAll(List.of(arguments));
    ProcessBuilder builder = new ProcessBuilder(command).directory(directory.toFile()).redirectErrorStream(true);
    builder.environment().put("GIT_CONFIG_GLOBAL", "/dev/null");
    builder.environment().put("GIT_CONFIG_NOSYSTEM", "1");
    Process process = builder.start();
    String output = new String(process.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
    assertThat(process.waitFor(30, TimeUnit.SECONDS)).isTrue();
    return Map.entry(process.exitValue(), output);
  }

  private void assumeGit() throws Exception {
    org.junit.jupiter.api.Assumptions.assumeTrue(realGit(git.root, "--version").isPresent(), "needs the git program");
  }

  @Test
  void aCheckoutThatConvertsLineEndingsIsBroughtAlongAndCommittingThereChangesNothing() throws Exception {
    String before = seed();
    assumeGit();
    realGit(git.root, "config", "core.autocrlf", "true");
    realGit(git.root, "checkout", "-f", "kitty/mission-work");
    Path spec = git.root.resolve(DIR + "spec.md");
    assertThat(Files.readString(spec)).as("the checkout wrote CR LF").isEqualTo(SPEC.replace("\n", "\r\n"));
    assertThat(realGit(git.root, "status", "--porcelain")).hasValue("");
    start("--writes");

    String revised = "# Specification\n\nRevised.\n";
    JsonNode receipt = recorded(request(WORK, before, change("spec.md", revised), change("tasks/WP01.md", "a new work package\n")));
    String revision = receipt.get("revision").asString();

    assertThat(outcome(receipt, 0, "spec.md")).isEqualTo("updated");
    assertThat(Files.readString(spec)).as("written as that checkout writes it").isEqualTo(revised.replace("\n", "\r\n"));
    assertThat(realGit(git.root, "status", "--porcelain")).hasValue("");
    // The silent revert this guards against: a commit of everything in the working place must find nothing to commit.
    Map.Entry<Integer, String> commit = realGitResult(git.root, "commit", "-am", "whatever is changed here");
    assertThat(commit.getKey()).as(commit.getValue()).isNotZero();
    assertThat(tip(WORK)).isEqualTo(revision);
    assertThat(realGit(git.root, "show", "HEAD:" + DIR + "spec.md")).hasValue(revised);

    // The file with its line endings converted and then edited is a draft like any other.
    Files.writeString(spec, "edited here\r\n", StandardCharsets.UTF_8);
    refused(409, "draft_conflict", request(WORK, revision, change("spec.md", "from elsewhere\n")));
    assertThat(Files.readString(spec)).isEqualTo("edited here\r\n");
  }

  @Test
  void aFileDeletedInAWorkingPlaceAndOneItDoesNotCheckOutButHoldsAreDraftsToo() throws Exception {
    String before = seed();
    assumeGit();
    checkOutWork();
    Files.delete(git.root.resolve(DIR + "notes/kept.md"));
    realGit(git.root, "update-index", "--skip-worktree", DIR + "spec.md");
    Files.writeString(git.root.resolve(DIR + "spec.md"), "kept aside, and edited\n", StandardCharsets.UTF_8);
    start("--writes");

    JsonNode problem = refused(409, "draft_conflict", request(WORK, before, change("spec.md", "recorded\n"), change("notes/kept.md", "kept, and revised\n")));
    List<String> drafts = new ArrayList<>();
    problem.get("drafts").get(0).get("artefacts").forEach(artefact -> drafts.add(artefact.asString()));
    assertThat(drafts).containsExactly("spec.md", "notes/kept.md");
    assertThat(tip(WORK)).isEqualTo(before);

    JsonNode receipt = recorded(request(WORK, before, change("spec.md", "recorded\n"), change("notes/kept.md", "kept, and revised\n")).put("onDraft", "leave"));
    assertThat(outcome(receipt, 0, "spec.md")).isEqualTo("left_as_draft");
    assertThat(outcome(receipt, 0, "notes/kept.md")).isEqualTo("left_as_draft");
    assertThat(Files.readString(git.root.resolve(DIR + "spec.md"))).isEqualTo("kept aside, and edited\n");
    assertThat(git.root.resolve(DIR + "notes/kept.md")).doesNotExist();
  }

  @Test
  void aLinkOnTheWayToAWorkingFileIsNeverWrittenThrough() throws Exception {
    String before = seed();
    checkOutWork();
    Path outside = Files.createDirectory(temp.resolve("outside"));
    Files.writeString(outside.resolve("kept.md"), "kept\n", StandardCharsets.UTF_8); // as the previous revision has notes/kept.md
    Path notes = git.root.resolve(DIR + "notes");
    Files.delete(notes.resolve("kept.md"));
    Files.delete(notes);
    Files.createSymbolicLink(notes, outside); // an existing folder, replaced by a link out of the working place
    Files.createSymbolicLink(git.root.resolve(DIR + "tasks"), outside); // a folder the revision creates, made a link beforehand
    Map<String, String> outsideBefore = fingerprint(outside, true);
    start("--writes");

    ObjectNode write = request(WORK, before, change("notes/kept.md", "through the link?\n"), change("tasks/WP01.md", "through the other?\n"));
    JsonNode problem = refused(409, "draft_conflict", write);
    assertThat(problem.get("drafts").get(0).get("artefacts")).hasSize(2);
    assertThat(fingerprint(outside, true)).isEqualTo(outsideBefore);

    JsonNode receipt = recorded(write.deepCopy().put("onDraft", "leave"));
    assertThat(outcome(receipt, 0, "notes/kept.md")).isEqualTo("left_as_draft");
    assertThat(outcome(receipt, 0, "tasks/WP01.md")).isEqualTo("left_as_draft");
    assertThat(fingerprint(outside, true)).as("nothing outside the working place was written").isEqualTo(outsideBefore);
    assertThat(Files.readString(outside.resolve("kept.md"))).isEqualTo("kept\n");
    assertThat(Files.isSymbolicLink(notes)).isTrue();
  }

  @Test
  void anUndertakingDirectoryThatIsALinkInAWorkingPlaceIsNeverWrittenThrough() throws Exception {
    String before = seed();
    checkOutWork();
    Path outside = Files.createDirectory(temp.resolve("outside"));
    Files.writeString(outside.resolve("spec.md"), SPEC, StandardCharsets.UTF_8); // clean, were it the working file
    Path directory = git.root.resolve("kitty-specs/work");
    try (Stream<Path> paths = Files.walk(directory)) {
      for (Path path : paths.sorted(java.util.Comparator.reverseOrder()).toList()) {
        Files.delete(path);
      }
    }
    Files.createSymbolicLink(directory, outside);
    Map<String, String> outsideBefore = fingerprint(outside, true);
    start("--writes");

    ObjectNode write = request(WORK, before, change("spec.md", "through the link?\n"), change("plan.md", "a new file there?\n"));
    refused(409, "draft_conflict", write);
    JsonNode receipt = recorded(write.deepCopy().put("onDraft", "leave"));

    assertThat(outcome(receipt, 0, "spec.md")).isEqualTo("left_as_draft");
    assertThat(outcome(receipt, 0, "plan.md")).isEqualTo("left_as_draft");
    assertThat(fingerprint(outside, true)).as("nothing outside the working place was written").isEqualTo(outsideBefore);
  }

  @Test
  void anOperationUnderWayInAWorkingPlaceRefusesTheWrite() throws Exception {
    String before = seed();
    checkOutWork();
    Map<String, String> workingTree = fingerprint(git.root, false);
    start("--writes");
    ObjectNode write = request(WORK, before, change("spec.md", "while something is under way\n"));

    for (String marker : List.of("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG")) {
      Path file = Files.writeString(git.root.resolve(".git/" + marker), tip(MAIN) + "\n");
      refused(409, "working_place_busy", write);
      Files.delete(file);
    }
    // A rebase of the branch, in any working place: its HEAD is detached while it runs, and it moves the branch when it ends.
    Path lane = git.linkedWorktree(temp.resolve("lane"), "main");
    Path admin = git.root.resolve(".git/worktrees/lane");
    Files.writeString(admin.resolve("HEAD"), tip(MAIN) + "\n");
    Files.createDirectory(admin.resolve("rebase-merge"));
    Path rebased = Files.writeString(admin.resolve("rebase-merge/head-name"), WORK + "\n");
    refused(409, "working_place_busy", write);
    assertThat(lane.resolve("kitty-specs")).doesNotExist();

    assertThat(tip(WORK)).isEqualTo(before);
    assertThat(fingerprint(git.root, false)).isEqualTo(workingTree);
    assertThat(git.root.resolve(".git/index.lock")).doesNotExist();

    // A rebase of another branch is nobody's business here.
    Files.writeString(rebased, "refs/heads/some-other-branch\n");
    recorded(write);
    assertClean(git.root, git.repository());
  }

  // (12) The store -----------------------------------------------------------------------------------------------------

  @Test
  void aBranchThatCannotBeLockedIsAnsweredAsBusyNotAsAConflict() throws Exception {
    String before = seed();
    checkOutWork();
    Map<String, String> workingTree = fingerprint(git.root, false);
    start("--writes");
    ObjectNode write = request(WORK, before, change("spec.md", "while the branch is locked\n"));

    Path lock = Files.writeString(git.root.resolve(".git/" + WORK + ".lock"), "");
    JsonNode problem = refused(409, "store_busy", write);
    assertThat(problem.has("currentRevision")).isFalse();
    assertThat(tip(WORK)).isEqualTo(before);
    assertThat(fingerprint(git.root, false)).isEqualTo(workingTree);
    assertThat(git.root.resolve(".git/index.lock")).as("the index lock taken for the write is given back").doesNotExist();
    assertThat(lock).exists();
    Files.delete(lock);

    // A directory of refs that cannot be written: the same answer, and nothing moved.
    Path directory = git.root.resolve(".git/" + WORK).getParent();
    if (directory.toFile().setWritable(false) && !Files.isWritable(directory)) {
      try {
        refused(409, "store_busy", write);
        assertThat(tip(WORK)).isEqualTo(before);
      } finally {
        directory.toFile().setWritable(true);
      }
    }
    // Nor does the branch move when a working file could not follow it.
    Path notes = git.root.resolve(DIR + "notes");
    if (notes.toFile().setWritable(false) && !Files.isWritable(notes)) {
      try {
        refused(409, "working_place_busy", request(WORK, before, change("spec.md", "revised\n"), change("notes/kept.md", "kept, and revised\n")));
        assertThat(tip(WORK)).isEqualTo(before);
      } finally {
        notes.toFile().setWritable(true);
      }
    }

    recorded(write);
    assertClean(git.root, git.repository());
  }

  @Test
  void anotherWriterOfTheBranchNeverLosesACommitToThisServiceNorThisServiceToIt() throws Exception {
    String base = seed();
    start("--writes");
    int each = 25;
    List<String> outside = new java.util.concurrent.CopyOnWriteArrayList<>();
    Map<String, String> parentOfRecorded = new java.util.concurrent.ConcurrentHashMap<>();
    CountDownLatch together = new CountDownLatch(1);
    long giveUp = System.nanoTime() + TimeUnit.SECONDS.toNanos(90);
    ExecutorService pool = Executors.newFixedThreadPool(2);
    try {
      // Another process that commits to the branch with care, as `git commit` does: compare-and-swap on the tip it read.
      // It goes on for as long as the consumer does, so that every write of the consumer has it to contend with.
      Future<?> other =
          pool.submit(
              () -> {
                together.await();
                while ((outside.size() < each || parentOfRecorded.size() < each) && System.nanoTime() < giveUp) {
                  git.commitFromOutsideIfAt(WORK, tip(WORK), Map.of(DIR + "outside/" + outside.size() + ".md", "from outside\n")).ifPresent(outside::add);
                }
                return null;
              });
      Future<?> consumer =
          pool.submit(
              () -> {
                together.await();
                while (parentOfRecorded.size() < each && System.nanoTime() < giveUp) {
                  String read = tip(WORK);
                  HttpResponse<String> response = record(request(WORK, read, change("inside/" + parentOfRecorded.size() + ".md", "through custody\n")));
                  JsonNode body = RunningService.JSON.readTree(response.body());
                  if (response.statusCode() == 201) {
                    assertThat(body.get("previousRevision").asString()).isEqualTo(read);
                    parentOfRecorded.put(body.get("revision").asString(), read);
                  } else {
                    assertThat(body.get("code").asString()).as(response.body()).isIn("revision_conflict", "store_busy");
                  }
                }
                return null;
              });
      together.countDown();
      consumer.get(120, TimeUnit.SECONDS);
      other.get(120, TimeUnit.SECONDS);
    } finally {
      pool.shutdownNow();
    }
    assertThat(parentOfRecorded).hasSize(each);
    assertThat(outside).hasSizeGreaterThanOrEqualTo(each);

    // One line of history from the tip back to where both started, holding every commit of both writers.
    List<String> history = new ArrayList<>();
    try (RevWalk walk = new RevWalk(git.repository())) {
      for (RevCommit commit = walk.parseCommit(ObjectId.fromString(tip(WORK))); !commit.name().equals(base); commit = walk.parseCommit(commit.getParent(0))) {
        assertThat(commit.getParentCount()).isEqualTo(1);
        history.add(commit.name());
        if (parentOfRecorded.containsKey(commit.name())) {
          assertThat(commit.getParent(0).name()).as("the parent of a recorded revision is the revision its request read").isEqualTo(parentOfRecorded.get(commit.name()));
        }
      }
    }
    assertThat(history).hasSize(outside.size() + each).containsAll(outside).containsAll(parentOfRecorded.keySet());
  }

  // (13) Names ----------------------------------------------------------------------------------------------------------

  @Test
  void aNewNameThatBreaksACheckoutOrIsAnotherSpellingOfAnExistingOrProtectedOneIsRefused() throws Exception {
    seed();
    String before = git.commit(WORK, null, Map.of(DIR + "notes/caf\u00e9.md", "composed\n"));
    start("--writes");

    // Longer than a file system takes: 255 bytes is the most, in UTF-8.
    refused(400, "artefact_invalid", request(WORK, before, change("x".repeat(253) + ".md", "too long a name\n")));
    refused(400, "artefact_invalid", request(WORK, before, change("\u00e9".repeat(127) + ".md", "257 bytes in 129 characters\n")));
    refused(400, "artefact_invalid", request(WORK, before, change("x".repeat(256) + "/a.md", "too long a folder name\n")));
    // One file with an existing entry on a file system that folds case or composes characters.
    refused(400, "artefact_invalid", request(WORK, before, change("SPEC.md", "another case\n")));
    refused(400, "artefact_invalid", request(WORK, before, change("Notes/other.md", "another case of a folder\n")));
    refused(400, "artefact_invalid", request(WORK, before, change("notes/cafe\u0301.md", "decomposed\n")));
    refused(400, "artefact_invalid", request(WORK, before, change("notes/KEPT.MD", "another case\n")));
    refused(400, "request_invalid", request(WORK, before, change("new.md", "x\n"), change("NEW.md", "y\n")));
    refused(400, "request_invalid", request(WORK, before, change("stra\u00dfe.md", "x\n"), change("STRASSE.md", "y\n")));
    // Another spelling of a name a rule protects is protected: the long s, a full-width letter, another case.
    assertThat(refused(403, "artefact_not_writable", request(WORK, before, change("mi\u017f\u017fion-type/x.md", "x\n"))).get("reason").asString()).isEqualTo("recorded_definition");
    assertThat(refused(403, "artefact_not_writable", request(WORK, before, change("meta.j\u017fon", "{}\n"))).get("reason").asString()).isEqualTo("undertaking_record");
    assertThat(refused(403, "artefact_not_writable", request(WORK, before, change("\uff2deta.json", "{}\n"))).get("reason").asString()).isEqualTo("undertaking_record");
    assertThat(refused(403, "artefact_refused", request(WORK, before, change("\u017ftatus.json", "{}\n"))).get("reason").asString()).isEqualTo("events_record");
    assertThat(refused(403, "artefact_refused", request(WORK, before, change("keys/id_r\u017fa", "x\n"))).get("reason").asString()).isEqualTo("credential_name");
    assertThat(refused(403, "artefact_refused", request(WORK, before, change("\uff0ehidden/x.md", "x\n"))).get("reason").asString()).isEqualTo("dot_segment");
    refused(400, "artefact_invalid", request(WORK, before, change("\uff0e\uff0e\uff0fother/keep.md", "x\n")));

    assertThat(tip(WORK)).isEqualTo(before);
    // A name of 255 bytes, and one that only resembles another, are names like any other.
    recorded(request(WORK, before, change("x".repeat(252) + ".md", "as long as a name may be\n"), change("notes/kept-2.md", "beside the other\n")));
  }

  // (14) The request ---------------------------------------------------------------------------------------------------

  @Test
  void whatCouldPassForAnotherLineOrAnotherAddressIsRefused() throws Exception {
    String before = seed();
    start("--writes");
    String path = "/undertakings/" + id + "/revisions";

    for (String hidden : List.of("\u2028", "\u2029", "\u0085", "\u200b", "\u202e", "\ufeff")) {
      ObjectNode summary = request(WORK, before, change("spec.md", "x\n"));
      summary.put("message", "a summary" + hidden + "and more");
      refused(400, "request_invalid", summary);
      ObjectNode name = request(WORK, before, change("spec.md", "x\n"));
      ((ObjectNode) name.get("author")).put("name", "A" + hidden + "Performer");
      refused(400, "request_invalid", name);
      ObjectNode email = request(WORK, before, change("spec.md", "x\n"));
      ((ObjectNode) email.get("author")).put("email", "performer" + hidden + "@example.invalid");
      refused(400, "request_invalid", email);
    }
    // A parameter written into the path is a parameter.
    refused(400, "parameter_invalid", service.post(path + ";ref=main", request(WORK, before, change("spec.md", "x\n")).toString()));

    assertThat(tip(WORK)).isEqualTo(before);
  }

  @Test
  void onlySoManyRevisionsAreReceivedAtOnce() throws Exception {
    String before = seed();
    start("--writes");
    String valid = request(WORK, before, change("spec.md", "after the others\n")).toString();
    String head =
        "POST /api/v1/undertakings/" + id + "/revisions HTTP/1.1\r\nHost: 127.0.0.1:" + service.port + "\r\nAuthorization: Bearer " + service.token
            + "\r\nContent-Type: application/json\r\nContent-Length: 4096\r\n\r\n{";
    List<java.net.Socket> slow = new ArrayList<>();
    try {
      // Two requests whose bodies do not arrive: each is being received, and holds its place.
      for (int i = 0; i < 2; i++) {
        java.net.Socket socket = new java.net.Socket("127.0.0.1", service.port);
        slow.add(socket);
        socket.getOutputStream().write(head.getBytes(StandardCharsets.US_ASCII));
        socket.getOutputStream().flush();
      }
      Thread.sleep(500);
      JsonNode problem = refused(429, "too_many_writes", record(RunningService.JSON.readTree(valid)));
      assertThat(problem.get("detail").asString()).contains("nothing was written");
      assertThat(tip(WORK)).isEqualTo(before);
    } finally {
      for (java.net.Socket socket : slow) {
        socket.close();
      }
    }
    // When they are gone the same request is received and recorded.
    recorded(RunningService.JSON.readTree(valid));
  }
}
