package org.openkitty.custody.adapter.in.http;

import static org.assertj.core.api.Assertions.assertThat;
import static org.openkitty.custody.testsupport.GitFixture.meta;
import static org.openkitty.custody.testsupport.GitFixture.ulid;

import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import org.eclipse.jgit.lib.Constants;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.openkitty.custody.testsupport.GitFixture;
import org.openkitty.custody.testsupport.RunningService;
import tools.jackson.databind.JsonNode;

/**
 * Which material is current (design disposition D9) in a repository that works by pull requests: a default branch
 * {@code main} with its remote-tracking branch, and branches that are landed on it by squash or are still in flight.
 */
class CurrentStateJourneysTest {

  private static final String MAIN = "refs/heads/main";
  private static final String ORIGIN_MAIN = "refs/remotes/origin/main";

  @TempDir Path temp;

  private GitFixture git;
  private RunningService service;
  private String base;

  @BeforeEach
  void repository() throws Exception {
    git = GitFixture.init(Files.createDirectory(temp.resolve("repo")));
    base = git.commit(MAIN, null, Map.of("README.md", "a repository\n"));
    git.symbolicRef("refs/remotes/origin/HEAD", ORIGIN_MAIN);
  }

  @AfterEach
  void stop() {
    if (service != null) {
      service.close();
      service = null;
    }
    git.close();
  }

  /** Publishes main as the remote has it and starts the service. */
  private void start() throws Exception {
    git.ref(ORIGIN_MAIN, git.repository().resolve(MAIN).name());
    service = RunningService.start(git.root, temp.resolve("state"));
  }

  private static List<String> revisionsOf(JsonNode page) {
    List<String> revisions = new ArrayList<>();
    page.get("items").forEach(item -> revisions.add(item.get("revision").asString()));
    return revisions;
  }

  @Test
  void aSquashLandedPullRequestBranchThatStillExistsDoesNotHideWhatMainHoldsNow() throws Exception {
    String id = ulid(701);
    String branch = "refs/remotes/origin/issue-701-landed";
    // The record names the pull-request branch itself as the target, as it did while the work was in flight.
    String metaJson = meta(id, "landed", null, "issue-701-landed");
    git.commit(branch, base, Map.of("kitty-specs/landed/meta.json", metaJson, "kitty-specs/landed/spec.md", "a first draft\n"));
    git.commit(branch, null, Map.of("kitty-specs/landed/spec.md", "as reviewed\n"));
    // Main moved before the landing, so the squash is no descendant of the branch and no merge base holds the material.
    git.commit(MAIN, null, Map.of("README.md", "main moved meanwhile\n"));
    String squash = git.commit(MAIN, null, Map.of("kitty-specs/landed/meta.json", metaJson, "kitty-specs/landed/spec.md", "as reviewed\n"));
    String later = git.commit(MAIN, null, Map.of("kitty-specs/landed/spec.md", "changed on main after landing\n"));
    start();

    JsonNode detail = service.json("/undertakings/" + id);
    assertThat(detail.get("resolution").asString()).isEqualTo("resolved");
    assertThat(detail.get("source").get("selection").asString()).isEqualTo("default-branch");
    assertThat(detail.get("source").get("ref").asString()).isEqualTo(MAIN);
    assertThat(detail.get("source").get("revision").asString()).isEqualTo(later);
    HttpResponse<String> spec = service.follow(specOf(service.followJson(detail.get("_links").get("artefacts"))).get("_links").get("content"));
    assertThat(spec.body()).isEqualTo("changed on main after landing\n");
    assertThat(service.get("/undertakings/" + id + "/artefacts/content?artefact=spec.md").headers().firstValue("Custody-Selection")).hasValue("default-branch");
    // The revisions are main's: the landing and the change after it.
    JsonNode revisions = service.followJson(specOf(service.followJson(detail.get("_links").get("artefacts"))).get("_links").get("revisions"));
    assertThat(revisionsOf(revisions)).containsExactly(later, squash);
    // The branch is still a holder, and still reads when it is named.
    assertThat(detail.get("holders")).hasSize(3);
    assertThat(service.get("/undertakings/" + id + "/artefacts/content?artefact=spec.md&ref=" + RunningService.q(branch)).body()).isEqualTo("as reviewed\n");
  }

  @Test
  void aBranchLandedBySquashAndNotChangedSinceIsNamedAsMain() throws Exception {
    String id = ulid(702);
    String branch = "refs/remotes/origin/issue-702-same";
    String metaJson = meta(id, "same", null, "issue-702-same");
    git.commit(branch, base, Map.of("kitty-specs/same/meta.json", metaJson, "kitty-specs/same/spec.md", "as reviewed\n"));
    git.commit(MAIN, null, Map.of("README.md", "main moved meanwhile\n"));
    String squash = git.commit(MAIN, null, Map.of("kitty-specs/same/meta.json", metaJson, "kitty-specs/same/spec.md", "as reviewed\n"));
    start();

    JsonNode detail = service.json("/undertakings/" + id);
    assertThat(detail.get("source").get("selection").asString()).isEqualTo("only");
    assertThat(detail.get("source").get("ref").asString()).as("the same material: the name, and the history shown, are main's").isEqualTo(MAIN);
    JsonNode revisions = service.followJson(specOf(service.followJson(detail.get("_links").get("artefacts"))).get("_links").get("revisions"));
    assertThat(revisionsOf(revisions)).containsExactly(squash);
  }

  @Test
  void aTargetBranchInFlightAheadOfMainIsCurrent() throws Exception {
    String id = ulid(703);
    String target = "refs/heads/release-703";
    String onMain = git.commit(MAIN, null, Map.of("kitty-specs/flight/meta.json", meta(id, "flight", null, "release-703"), "kitty-specs/flight/spec.md", "as planned\n"));
    String ahead = git.commit(target, onMain, Map.of("kitty-specs/flight/spec.md", "worked on since\n"));
    git.commit(MAIN, null, Map.of("README.md", "main moved, the material did not\n"));
    // A branch nobody declared edited the material too.
    git.commit("refs/heads/aaa-someone", onMain, Map.of("kitty-specs/flight/spec.md", "someone's snapshot\n"));
    start();

    JsonNode detail = service.json("/undertakings/" + id);
    assertThat(detail.get("resolution").asString()).isEqualTo("resolved");
    assertThat(detail.get("source").get("selection").asString()).isEqualTo("recorded-branch");
    assertThat(detail.get("source").get("ref").asString()).isEqualTo(target);
    assertThat(detail.get("source").get("revision").asString()).isEqualTo(ahead);
    assertThat(service.follow(specOf(service.followJson(detail.get("_links").get("artefacts"))).get("_links").get("content")).body()).isEqualTo("worked on since\n");
  }

  @Test
  void aTargetBranchAndMainThatBothChangedTheMaterialAreRefusedWithBothAsCandidates() throws Exception {
    String id = ulid(704);
    String target = "refs/heads/release-704";
    String fork = git.commit(MAIN, null, Map.of("kitty-specs/torn/meta.json", meta(id, "torn", null, "release-704"), "kitty-specs/torn/spec.md", "at the fork\n"));
    git.commit(target, fork, Map.of("kitty-specs/torn/spec.md", "the target's\n"));
    String onMain = git.commit(MAIN, null, Map.of("kitty-specs/torn/spec.md", "main's\n"));
    // A branch cut from main since holds main's state and sorts before it: the candidate is still named as main.
    git.ref("refs/heads/aaa-cut-from-main", onMain);
    git.commit("refs/heads/stale-704", fork, Map.of("README.md", "unrelated\n"));
    start();

    assertThat(service.json("/undertakings/" + id).get("resolution").asString()).isEqualTo("ambiguous");
    JsonNode refusal = service.problem(409, "/undertakings/" + id + "/artefacts");
    assertThat(refusal.get("code").asString()).isEqualTo("undertaking_source_ambiguous");
    List<String> candidates = new ArrayList<>();
    refusal.get("candidates").forEach(candidate -> candidates.add(candidate.get("ref").asString()));
    assertThat(candidates).as("one candidate for each state").containsExactlyInAnyOrder(MAIN, target);
  }

  // Evidence that disagrees ----------------------------------------------------------------------------------------------

  private List<String> candidatesOf(String id) throws Exception {
    JsonNode refusal = service.problem(409, "/undertakings/" + id + "/artefacts");
    assertThat(refusal.get("code").asString()).isEqualTo("undertaking_source_ambiguous");
    List<String> candidates = new ArrayList<>();
    refusal.get("candidates").forEach(candidate -> candidates.add(candidate.get("ref").asString()));
    return candidates;
  }

  @Test
  void aCrissCrossMergeIsRefusedHoweverDeepEitherSideIs() throws Exception {
    // Main and the Mission branch each merged the other and kept its own material. There are two merge bases, one with
    // each state. Which side has more commits must not decide it.
    List<String> ids = new ArrayList<>();
    for (int variant = 0; variant < 3; variant++) {
      String id = ulid(710 + variant);
      ids.add(id);
      String dir = "kitty-specs/cross" + variant;
      String feat = "refs/heads/feat-" + variant;
      String start = git.commit(MAIN, null, Map.of(dir + "/meta.json", meta(id, "cross" + variant, "feat-" + variant, "main"), dir + "/spec.md", "M0\n"));
      git.ref(feat, start);
      if (variant == 1) {
        git.commit(feat, null, Map.of("unrelated-f.txt", "one\n"));
        git.commit(feat, null, Map.of("unrelated-f.txt", "two\n"));
      }
      if (variant == 2) {
        git.commit(MAIN, null, Map.of("unrelated-m.txt", "one\n"));
        git.commit(MAIN, null, Map.of("unrelated-m.txt", "two\n"));
      }
      String a = git.commit(MAIN, null, Map.of(dir + "/spec.md", "A\n"));
      String b = git.commit(feat, null, Map.of(dir + "/spec.md", "B\n"));
      git.merge(MAIN, b, Map.of());
      git.merge(feat, a, Map.of());
    }
    start();

    for (int variant = 0; variant < 3; variant++) {
      assertThat(candidatesOf(ids.get(variant))).as("variant " + variant).containsExactlyInAnyOrder(MAIN, "refs/heads/feat-" + variant);
    }
  }

  @Test
  void theSameHistoryWithOtherCommitIdsHasTheSameAnswer() throws Exception {
    // Main merged the Mission branch and then went back to what it had. The stale origin/main and the local main hold
    // the same material at two commits: seen from the stale one the branch is ahead, seen from the local one it was
    // merged and undone. Whichever commit id sorts first, the answer is the same refusal.
    stop();
    List<Boolean> staleSortsFirst = new ArrayList<>();
    for (String salt : List.of("", " one", " two", " three", " four", " five")) {
      Path directory = Files.createDirectory(temp.resolve("trial" + staleSortsFirst.size()));
      git = GitFixture.init(Files.createDirectory(directory.resolve("repo")));
      git.salt = salt;
      String id = ulid(720);
      String stale = git.commit(MAIN, null, Map.of("kitty-specs/undone/meta.json", meta(id, "undone", "feat", "main"), "kitty-specs/undone/spec.md", "M0\n"));
      git.ref(ORIGIN_MAIN, stale);
      git.symbolicRef("refs/remotes/origin/HEAD", ORIGIN_MAIN);
      String feat = git.commit("refs/heads/feat", stale, Map.of("kitty-specs/undone/spec.md", "B\n"));
      git.merge(MAIN, feat, Map.of("kitty-specs/undone/spec.md", "B\n"));
      String local = git.commit(MAIN, null, Map.of("kitty-specs/undone/spec.md", "M0\n"));
      staleSortsFirst.add(stale.compareTo(local) < 0);
      service = RunningService.start(git.root, directory.resolve("state"));

      assertThat(service.json("/undertakings/" + id).get("resolution").asString()).as("salt '" + salt + "'").isEqualTo("ambiguous");
      assertThat(candidatesOf(id)).as("salt '" + salt + "'").containsExactlyInAnyOrder(MAIN, "refs/heads/feat");
      stop();
    }
    service = null;
    assertThat(staleSortsFirst).as("the trials cover both orders of the two commit ids").contains(true, false);
  }

  // Who is on the declared line -----------------------------------------------------------------------------------------

  @Test
  void aBranchThatNamesItselfInItsOwnCopyOfTheRecordIsNotOnTheLine() throws Exception {
    String id = ulid(730);
    String onMain = git.commit(MAIN, null, Map.of("kitty-specs/own/meta.json", meta(id, "own", null, "main"), "kitty-specs/own/spec.md", "main's\n"));
    git.commit("refs/heads/evil", onMain, Map.of("kitty-specs/own/meta.json", meta(id, "own", null, "evil"), "kitty-specs/own/spec.md", "the branch's\n"));
    start();

    JsonNode detail = service.json("/undertakings/" + id);
    assertThat(detail.get("resolution").asString()).isEqualTo("resolved");
    assertThat(detail.get("source").get("ref").asString()).isEqualTo(MAIN);
    assertThat(detail.get("source").get("selection").asString()).isEqualTo("default-branch");
    assertThat(service.get("/undertakings/" + id + "/artefacts/content?artefact=spec.md").body()).isEqualTo("main's\n");
    // It is still a holder, and reads when it is named.
    assertThat(service.get("/undertakings/" + id + "/artefacts/content?artefact=spec.md&ref=refs/heads/evil").body()).isEqualTo("the branch's\n");
  }

  @Test
  void aBranchOfAnotherRemoteIsAHolderAndNeverCurrent() throws Exception {
    String id = ulid(731);
    String upstream = git.commit(MAIN, null, Map.of("kitty-specs/forked/meta.json", meta(id, "forked", null, "main"), "kitty-specs/forked/spec.md", "upstream\n"));
    String fork = "refs/remotes/fork/main";
    git.commit(fork, upstream, Map.of("kitty-specs/forked/spec.md", "FORK-CONTENT\n"));
    start();

    JsonNode detail = service.json("/undertakings/" + id);
    assertThat(detail.get("source").get("ref").asString()).isEqualTo(MAIN);
    assertThat(detail.get("source").get("selection").asString()).isEqualTo("default-branch");
    assertThat(service.get("/undertakings/" + id + "/artefacts/content?artefact=spec.md").body()).isEqualTo("upstream\n");
    assertThat(detail.get("holders")).hasSize(3);
    assertThat(service.get("/undertakings/" + id + "/artefacts/content?artefact=spec.md&ref=" + RunningService.q(fork)).body()).isEqualTo("FORK-CONTENT\n");
  }

  @Test
  void theOnlyRemoteStandsForARecordedBranchAndWithTwoRemotesAndNoDefaultNoneDoes() throws Exception {
    // No remote says which its default branch is. The record names main; the remote's main is ahead of the local one.
    String id = ulid(732);
    String local = git.commit(MAIN, null, Map.of("kitty-specs/remote/meta.json", meta(id, "remote", null, "main"), "kitty-specs/remote/spec.md", "local\n"));
    String ahead = git.commit(ORIGIN_MAIN, local, Map.of("kitty-specs/remote/spec.md", "fetched\n"));
    git.deleteRef("refs/remotes/origin/HEAD");
    service = RunningService.start(git.root, temp.resolve("state"));

    JsonNode one = service.json("/undertakings/" + id).get("source");
    assertThat(one.get("ref").asString()).as("one remote: its main is the recorded main, and it is ahead").isEqualTo(ORIGIN_MAIN);
    assertThat(one.get("revision").asString()).isEqualTo(ahead);
    assertThat(one.get("selection").asString()).isEqualTo("recorded-branch");

    // A second remote appears, with yet other content on its main. Refs are read on every request.
    git.commit("refs/remotes/other/main", local, Map.of("kitty-specs/remote/spec.md", "someone else's\n"));
    JsonNode two = service.json("/undertakings/" + id).get("source");
    assertThat(two.get("ref").asString()).as("two remotes and no default: only the local branch is on the line").isEqualTo(MAIN);
    assertThat(two.get("revision").asString()).isEqualTo(local);
    assertThat(two.get("selection").asString()).isEqualTo("recorded-branch");
  }

  // A shallow repository ------------------------------------------------------------------------------------------------

  @Test
  void aShallowRepositoryIsAnsweredAgainFromItsWholeHistoryOnceItIsDeepened() throws Exception {
    String id = ulid(740);
    String start = git.commit(MAIN, null, Map.of("kitty-specs/deep/meta.json", meta(id, "deep", "feat", "main"), "kitty-specs/deep/spec.md", "M0\n"));
    String feat = git.commit("refs/heads/feat", start, Map.of("kitty-specs/deep/spec.md", "B\n"));
    git.commit(MAIN, null, Map.of("u.txt", "1\n"));
    git.merge(MAIN, feat, Map.of("kitty-specs/deep/spec.md", "B\n"));
    git.commit(MAIN, null, Map.of("kitty-specs/deep/spec.md", "C\n"));
    String tip = git.commit(MAIN, null, Map.of("u.txt", "2\n"));
    git.shallowAt(tip, feat);
    start();

    // Cut off at both tips, nothing orders main's material and the branch's.
    assertThat(service.json("/undertakings/" + id).get("resolution").asString()).isEqualTo("ambiguous");
    assertThat(candidatesOf(id)).containsExactlyInAnyOrder(MAIN, "refs/heads/feat");

    git.unshallow();
    // No ref moved. The history that arrived shows that main merged the branch and changed the material since.
    JsonNode source = service.json("/undertakings/" + id).get("source");
    assertThat(source.get("ref").asString()).isEqualTo(MAIN);
    assertThat(source.get("selection").asString()).isEqualTo("default-branch");
    assertThat(service.get("/undertakings/" + id + "/artefacts/content?artefact=spec.md").body()).isEqualTo("C\n");
    assertThat(service.json("/undertakings/" + id + "/artefacts/revisions?artefact=spec.md").get("items")).hasSize(3);
  }

  private static JsonNode specOf(JsonNode listing) {
    for (JsonNode artefact : listing.get("artefacts")) {
      if (artefact.get("artefactId").asString().equals("spec.md")) {
        return artefact;
      }
    }
    throw new AssertionError("no spec.md in " + listing);
  }

  // Material that cannot be read ---------------------------------------------------------------------------------------

  /** A commit whose tree, or whose parent, the repository names and does not have. */
  private String damaged(String tree, String parent) throws Exception {
    String text = "tree " + tree + "\n" + (parent == null ? "" : "parent " + parent + "\n") + "author A <a@example.invalid> 1 +0000\ncommitter A <a@example.invalid> 1 +0000\n\ndamaged\n";
    return git.raw(Constants.OBJ_COMMIT, text.getBytes(StandardCharsets.UTF_8));
  }

  private static final String NO_SUCH_OBJECT = "1234567890".repeat(4);

  @Test
  void aDefaultBranchThatCannotBeReadIsNotAnsweredFromAnotherBranch() throws Exception {
    String id = ulid(720);
    String fork = git.commit(MAIN, null, Map.of("kitty-specs/dark/meta.json", meta(id, "dark", null, "main"), "kitty-specs/dark/spec.md", "stale\n"));
    git.ref("refs/heads/feature", fork);
    String now = git.commit(MAIN, null, Map.of("kitty-specs/dark/spec.md", "what main says\n"));
    git.ref(MAIN, damaged(NO_SUCH_OBJECT, now));
    start();

    String root = "/undertakings/" + id;
    assertThat(service.json("/undertakings").get("items").get(0).get("resolution").asString()).isEqualTo("ambiguous");
    JsonNode refused = service.problem(409, root + "/artefacts/content?artefact=spec.md");
    assertThat(refused.get("code").asString()).isEqualTo("undertaking_source_ambiguous");
    assertThat(refused.get("candidates")).hasSize(1);
    assertThat(service.get(root + "/artefacts/content?artefact=spec.md&ref=refs/heads/feature").body()).isEqualTo("stale\n");
    assertThat(service.problem(503, root + "/artefacts?ref=" + MAIN).get("code").asString()).isEqualTo("content_inaccessible");
    assertThat(service.problem(503, "/undertakings/" + ulid(721)).get("code").asString()).isEqualTo("content_inaccessible");

    git.ref(MAIN, now);
    git.ref(ORIGIN_MAIN, now);
    assertThat(service.get(root + "/artefacts/content?artefact=spec.md").body()).isEqualTo("what main says\n");
  }

  @Test
  void aHistoryThatCannotBeReadProvesNothing() throws Exception {
    // The target's past holds main's exact state, so main looks superseded; whether main moved on from the target cannot be read.
    String id = ulid(722);
    git.commit("refs/heads/release", base, Map.of("kitty-specs/cut/meta.json", meta(id, "cut", null, "release"), "kitty-specs/cut/spec.md", "one\n"));
    String tree = git.repository().parseCommit(git.repository().resolve("refs/heads/release")).getTree().name();
    git.commit("refs/heads/release", null, Map.of("kitty-specs/cut/spec.md", "two\n"));
    git.ref(MAIN, damaged(tree, NO_SUCH_OBJECT));
    start();

    assertThat(service.problem(409, "/undertakings/" + id + "/artefacts").get("candidates")).hasSize(2);
  }

  @Test
  void twoDirectoriesThatClaimOneIdentityAreNotChosenBetween() throws Exception {
    String id = ulid(723);
    String fork = git.commit(MAIN, null, Map.of("kitty-specs/b-first/meta.json", meta(id, "first", null, "main")));
    git.ref("refs/heads/feature", fork);
    String twice = git.commit(MAIN, null, Map.of("kitty-specs/a-copy/meta.json", meta(id, "copy", null, "main")));
    start();

    String artefacts = "/undertakings/" + id + "/artefacts";
    JsonNode refused = service.problem(409, artefacts);
    assertThat(refused.get("candidates")).hasSize(1);
    assertThat(refused.get("candidates").get(0).get("ref").asString()).isEqualTo("refs/heads/feature");
    assertThat(service.problem(409, artefacts + "?ref=" + MAIN).get("candidates")).isEmpty();
    assertThat(service.problem(409, artefacts + "?revision=" + twice).get("candidates")).isEmpty();
    assertThat(service.json(artefacts + "?ref=refs/heads/feature").get("artefacts")).hasSize(1);
  }

  @Test
  void aRevisionFromBeforeTheDirectoryHadAnIdentityHasNoLinkThatWouldNotAnswer() throws Exception {
    String id = ulid(724);
    git.commit(MAIN, null, Map.of("kitty-specs/late/meta.json", "{}", "kitty-specs/late/spec.md", "before\n"));
    git.commit(MAIN, null, Map.of("kitty-specs/late/meta.json", meta(id, "late", null, "main"), "kitty-specs/late/spec.md", "after\n"));
    start();

    JsonNode items = service.json("/undertakings/" + id + "/artefacts/revisions?artefact=spec.md").get("items");
    assertThat(items).hasSize(2);
    assertThat(items.get(0).get("_links").get("content").get("href").asString()).isNotEmpty();
    assertThat(items.get(1).get("_links")).isEmpty();
    assertThat(items.get(1).get("contentHash").asString()).isNotEmpty();
  }

  private JsonNode incompleteRefs() throws Exception {
    return service.json("/undertakings").get("incompleteRefs");
  }

  @Test
  void aDefaultBranchRenamedAtTheRemoteIsNotAnsweredFromTheLocalBranchLeftBehind() throws Exception {
    String id = ulid(725);
    String stale = git.commit(MAIN, null, Map.of("kitty-specs/left/meta.json", meta(id, "left", null, null), "kitty-specs/left/spec.md", "stale\n"));
    git.ref("refs/remotes/origin/trunk", stale);
    git.commit("refs/remotes/origin/trunk", null, Map.of("kitty-specs/left/spec.md", "newer\n"));
    git.remote("origin");
    service = RunningService.start(git.root, temp.resolve("state"), "--working-drafts"); // origin/HEAD still names origin/main, which is gone

    assertThat(service.problem(409, "/undertakings/" + id + "/artefacts").get("candidates")).hasSize(2);
    assertThat(service.problem(503, "/undertakings/" + ulid(726)).get("code").asString()).isEqualTo("content_inaccessible");
    assertThat(service.problem(503, "/undertakings/" + ulid(726) + "/workspaces").get("code").asString()).isEqualTo("content_inaccessible");
    assertThat(incompleteRefs()).extracting(JsonNode::asString).containsExactly(ORIGIN_MAIN);
    git.symbolicRef("refs/remotes/origin/HEAD", "refs/remotes/origin/trunk");
    assertThat(service.get("/undertakings/" + id + "/artefacts/content?artefact=spec.md").body()).isEqualTo("newer\n");
  }

  @Test
  void aRemoteWhoseDefaultBranchIsGoneDoesNotTakeAwayTheDefaultBranchOfAnother() throws Exception {
    String id = ulid(731);
    String onMain = git.commit(MAIN, null, Map.of("kitty-specs/two/meta.json", meta(id, "two", null, null), "kitty-specs/two/spec.md", "on main\n"));
    git.ref("refs/heads/f2", onMain);
    git.commit("refs/heads/f2", null, Map.of("kitty-specs/two/meta.json", meta(id, "two", null, "f2"), "kitty-specs/two/spec.md", "names itself\n"));
    git.remote("fork");
    git.symbolicRef("refs/remotes/fork/HEAD", "refs/remotes/fork/main");
    start();

    assertThat(service.get("/undertakings/" + id + "/artefacts/content?artefact=spec.md").body()).isEqualTo("on main\n");
  }

  @Test
  void aDamagedBranchFileIsABranchThatCannotBeRead() throws Exception {
    String id = ulid(732);
    git.commit(MAIN, null, Map.of("kitty-specs/cut/meta.json", meta(id, "cut", "kitty/m", null), "kitty-specs/cut/spec.md", "older\n"));
    git.commit("refs/heads/kitty/m", MAIN, Map.of("kitty-specs/cut/spec.md", "current\n"));
    String lone = ulid(733);
    git.commit("refs/heads/lone", base, Map.of("kitty-specs/lone/meta.json", meta(lone, "lone", null, null)));
    for (String branch : List.of("kitty/m", "lone")) {
      Files.writeString(git.root.resolve(".git/refs/heads/" + branch), ""); // what a crash leaves
    }
    start();

    assertThat(service.problem(409, "/undertakings/" + id + "/artefacts").get("code").asString()).isEqualTo("undertaking_source_ambiguous");
    assertThat(service.problem(503, "/undertakings/" + lone + "/artefacts?ref=refs/heads/lone").get("code").asString()).isEqualTo("content_inaccessible");
    assertThat(incompleteRefs()).extracting(JsonNode::asString).containsExactly("refs/heads/kitty/m", "refs/heads/lone");
  }

  @Test
  void aDefaultBranchThatIsAnotherNameForABranchIsThatBranch() throws Exception {
    String id = ulid(727);
    git.commit("refs/heads/feature", base, Map.of("kitty-specs/alias/meta.json", meta(id, "alias", null, "feature"), "kitty-specs/alias/spec.md", "stray\n"));
    git.commit("refs/remotes/origin/trunk", base, Map.of("kitty-specs/alias/meta.json", meta(id, "alias", null, "trunk"), "kitty-specs/alias/spec.md", "trunk\n"));
    git.symbolicRef(ORIGIN_MAIN, "refs/remotes/origin/trunk");
    service = RunningService.start(git.root, temp.resolve("state"));

    assertThat(service.get("/undertakings/" + id + "/artefacts/content?artefact=spec.md").body()).isEqualTo("trunk\n");
    assertThat(incompleteRefs()).isEmpty();
  }

  @Test
  void aRecordThatCannotBeUnderstoodIsNotAnsweredFromAnotherBranchAndTheOthersAre() throws Exception {
    String id = ulid(728);
    String whole = ulid(729);
    String fork = git.commit(MAIN, null, Map.of("kitty-specs/torn/meta.json", meta(id, "torn", null, "main"), "kitty-specs/whole/meta.json", meta(whole, "whole", null, "main"), "kitty-specs/old/meta.json", "{}"));
    git.ref("refs/heads/feature", fork);
    String torn = git.commit(MAIN, null, Map.of("kitty-specs/torn/meta.json", "<<<<<<< HEAD\n{}\n"));
    start();

    String artefacts = "/undertakings/" + id + "/artefacts";
    assertThat(service.problem(409, artefacts).get("candidates").get(0).get("ref").asString()).isEqualTo("refs/heads/feature");
    assertThat(service.problem(503, artefacts + "?ref=" + MAIN).get("code").asString()).isEqualTo("content_inaccessible");
    assertThat(service.problem(503, artefacts + "?revision=" + torn).get("code").asString()).isEqualTo("content_inaccessible");
    assertThat(service.json("/undertakings/" + whole).get("resolution").asString()).isEqualTo("resolved");
    assertThat(incompleteRefs()).extracting(JsonNode::asString).containsExactly(MAIN, ORIGIN_MAIN);
  }

  @Test
  void aBranchThatWouldRefuseIsNeitherACandidateNorLinkedWhereACleanOneHoldsTheSame() throws Exception {
    String id = ulid(730);
    String clean = git.commit("refs/heads/z-clean", base, Map.of("kitty-specs/a/meta.json", meta(id, "a", null, null)));
    git.ref("refs/heads/a-twice", clean);
    git.commit("refs/heads/a-twice", null, Map.of("kitty-specs/b/meta.json", meta(id, "b", null, null)));
    start();

    JsonNode candidates = service.problem(409, "/undertakings/" + id + "/artefacts").get("candidates");
    assertThat(candidates).extracting(candidate -> candidate.get("ref").asString()).containsExactly("refs/heads/z-clean");
    JsonNode holders = service.json("/undertakings/" + id).get("holders");
    assertThat(holders.get(0).get("_links")).isEmpty();
    assertThat(holders.get(1).get("_links").get("artefacts")).isNotNull();
  }
}
