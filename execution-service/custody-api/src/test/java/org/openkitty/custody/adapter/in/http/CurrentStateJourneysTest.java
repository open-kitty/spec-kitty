package org.openkitty.custody.adapter.in.http;

import static org.assertj.core.api.Assertions.assertThat;
import static org.openkitty.custody.testsupport.GitFixture.meta;
import static org.openkitty.custody.testsupport.GitFixture.ulid;

import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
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

  private static JsonNode specOf(JsonNode listing) {
    for (JsonNode artefact : listing.get("artefacts")) {
      if (artefact.get("artefactId").asString().equals("spec.md")) {
        return artefact;
      }
    }
    throw new AssertionError("no spec.md in " + listing);
  }
}
