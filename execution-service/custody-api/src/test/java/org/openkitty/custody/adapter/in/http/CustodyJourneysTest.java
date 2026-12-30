package org.openkitty.custody.adapter.in.http;

import org.openkitty.custody.testsupport.GitFixture;
import org.openkitty.custody.testsupport.RunningService;

import static org.assertj.core.api.Assertions.assertThat;
import static org.openkitty.custody.testsupport.GitFixture.meta;
import static org.openkitty.custody.testsupport.GitFixture.ulid;
import static org.openkitty.custody.testsupport.RunningService.q;

import java.io.InputStream;
import java.io.OutputStream;
import java.net.Socket;
import java.net.URI;
import java.net.http.HttpRequest;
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
import tools.jackson.databind.JsonNode;

/**
 * The consumer journeys of the commission, against the running service and a real Git repository. Each test lands its own
 * undertaking while the service runs: nothing is restarted, so every test also shows that refs are read again per request.
 */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class CustodyJourneysTest {

  private static final int OVER_THE_CAP = 2 * 1024 * 1024 + 1;
  private static final String MAIN = "refs/heads/main";

  private Path temp;

  private GitFixture git;
  private RunningService service;
  private String base;

  @BeforeAll
  void start(@TempDir Path directory) throws Exception {
    temp = directory;
    git = GitFixture.init(Files.createDirectory(temp.resolve("repo")));
    base = git.commit(MAIN, null, Map.of("README.md", "a repository\n"));
    git.checkout();
    service = RunningService.start(git.root, temp.resolve("state"), "--working-drafts");
  }

  @AfterAll
  void stop() {
    service.close();
    git.close();
  }

  private static Map<String, Object> files(Object... pathsAndContents) {
    Map<String, Object> files = new LinkedHashMap<>();
    for (int i = 0; i < pathsAndContents.length; i += 2) {
      files.put((String) pathsAndContents[i], pathsAndContents[i + 1]);
    }
    return files;
  }

  private static List<String> artefactIds(JsonNode listing) {
    List<String> ids = new ArrayList<>();
    listing.get("artefacts").forEach(artefact -> ids.add(artefact.get("artefactId").asString()));
    return ids;
  }

  private static JsonNode artefact(JsonNode listing, String id) {
    for (JsonNode artefact : listing.get("artefacts")) {
      if (artefact.get("artefactId").asString().equals(id)) {
        return artefact;
      }
    }
    throw new AssertionError("no artefact " + id + " in " + listing);
  }

  private JsonNode listed(String undertakingId) throws Exception {
    for (JsonNode item : service.json("/undertakings?pageSize=200").get("items")) {
      if (item.get("undertakingId").asString().equals(undertakingId)) {
        return item;
      }
    }
    throw new AssertionError("undertaking " + undertakingId + " is not listed");
  }

  private String content(String undertakingId, String artefact, String more) throws Exception {
    return "/undertakings/" + undertakingId + "/artefacts/content?artefact=" + q(artefact) + more;
  }

  // (1) ---------------------------------------------------------------------------------------------------------------

  @Test
  void anUndertakingWhoseBranchIsNotCheckedOutIsListedAndRead() throws Exception {
    String id = ulid(101);
    String branch = "refs/heads/kitty/mission-alpha";
    String definition =
        "id: software-dev\nsteps:\n- id: specify\n  expected_output_artifacts:\n  - artifact_key: input.spec.main\n    path_pattern: spec.md\n"
            + "- id: tasks\n  expected_output_artifacts:\n  - artifact_key: output.tasks.per_wp\n    path_pattern: tasks/WP*.md\n";
    String tip =
        git.commit(
            branch,
            base,
            files(
                "kitty-specs/alpha/meta.json", meta(id, "alpha", "kitty/mission-alpha", "main"),
                "kitty-specs/alpha/spec.md", "# Alpha\n",
                "kitty-specs/alpha/notes.txt", "plain\n",
                "kitty-specs/alpha/tasks/WP01-token-refresh.md", "# WP01\n",
                "kitty-specs/alpha/mission-type/software-dev.mission-type.yaml", definition));
    assertThat(git.root.resolve("kitty-specs/alpha")).doesNotExist();

    JsonNode summary = listed(id);
    assertThat(summary.get("arrangement").asString()).isEqualTo("mission");
    assertThat(summary.get("handle").asString()).isEqualTo("alpha");
    assertThat(summary.get("title").asString()).isEqualTo("alpha title");
    assertThat(summary.get("type").asString()).isEqualTo("software-dev");
    assertThat(summary.get("createdAt").asString()).isEqualTo("2026-11-30T09:00:00+00:00");
    assertThat(summary.get("resolution").asString()).isEqualTo("resolved");
    assertThat(summary.get("source").get("state").asString()).isEqualTo("committed");
    assertThat(summary.get("source").get("ref").asString()).isEqualTo(branch);
    assertThat(summary.get("source").get("revision").asString()).isEqualTo(tip);
    assertThat(summary.get("source").get("selection").asString()).isEqualTo("only");
    assertThat(summary.get("source").has("workspace")).isFalse();

    JsonNode detail = service.json("/undertakings/" + id);
    assertThat(detail.get("holders")).hasSize(1);
    assertThat(detail.get("holders").get(0).get("ref").asString()).isEqualTo(branch);
    assertThat(detail.get("holders").get(0).get("current").asBoolean()).isTrue();

    JsonNode listing = service.json("/undertakings/" + id + "/artefacts");
    assertThat(artefactIds(listing))
        .containsExactlyInAnyOrder("meta.json", "spec.md", "notes.txt", "tasks/WP01-token-refresh.md", "mission-type/software-dev.mission-type.yaml");
    JsonNode spec = artefact(listing, "spec.md");
    assertThat(spec.get("kind").asString()).isEqualTo("input.spec.main");
    assertThat(spec.get("mediaType").asString()).isEqualTo("text/markdown");
    assertThat(spec.get("size").asInt()).isEqualTo(8);
    assertThat(spec.get("readable").asBoolean()).isTrue();
    assertThat(spec.has("draft")).isFalse();
    assertThat(artefact(listing, "tasks/WP01-token-refresh.md").get("kind").asString()).isEqualTo("output.tasks.per_wp");
    assertThat(artefact(listing, "notes.txt").get("kind").isNull()).isTrue();
    assertThat(artefact(listing, "meta.json").get("mediaType").asString()).isEqualTo("application/json");

    HttpResponse<String> read = service.get(content(id, "spec.md", ""));
    assertThat(read.statusCode()).isEqualTo(200);
    assertThat(read.body()).isEqualTo("# Alpha\n");
    assertThat(read.headers().firstValue("Content-Type")).hasValue("text/markdown;charset=utf-8");
    assertThat(read.headers().firstValue("Custody-State")).hasValue("committed");
    assertThat(read.headers().firstValue("Custody-Revision")).hasValue(tip);
    assertThat(read.headers().firstValue("Custody-Ref")).hasValue(branch);
    assertThat(read.headers().firstValue("Custody-Selection")).hasValue("only");
    assertThat(read.headers().firstValue("Custody-Content-Hash")).hasValue(spec.get("contentHash").asString());
    assertThat(read.headers().firstValue("Custody-Workspace")).isEmpty();
    String etag = read.headers().firstValue("ETag").orElseThrow();
    assertThat(etag).isEqualTo("\"" + spec.get("contentHash").asString() + "\"");
    assertThat(service.get(content(id, "spec.md", ""), "If-None-Match", etag).statusCode()).isEqualTo(304);

    // No answer carries a path of the host.
    assertThat(detail.toString() + listing + summary).doesNotContain(temp.toString()).doesNotContain("kitty-specs");
  }

  // (2) and (3) -------------------------------------------------------------------------------------------------------

  @Test
  void anEarlierRevisionReadsAndTheCurrentAnswerFollowsANewCommitWithoutARestart() throws Exception {
    String id = ulid(102);
    String branch = "refs/heads/kitty/mission-beta";
    String first = git.commit(branch, base, files("kitty-specs/beta/meta.json", meta(id, "beta", null, null), "kitty-specs/beta/spec.md", "first\n"));
    String second = git.commit(branch, null, files("kitty-specs/beta/spec.md", "second\n", "kitty-specs/beta/plan.md", "plan\n"));

    JsonNode revisions = service.json("/undertakings/" + id + "/artefacts/revisions?artefact=spec.md");
    assertThat(revisions.get("items")).hasSize(2);
    assertThat(revisions.get("items").get(0).get("revision").asString()).isEqualTo(second);
    assertThat(revisions.get("items").get(0).get("change").asString()).isEqualTo("modified");
    assertThat(revisions.get("items").get(1).get("revision").asString()).isEqualTo(first);
    assertThat(revisions.get("items").get(1).get("change").asString()).isEqualTo("added");
    assertThat(revisions.get("items").get(1).get("author").asString()).isEqualTo("Test Author");
    assertThat(revisions.get("items").get(1).get("summary").asString()).startsWith("change ");
    assertThat(revisions.get("items").get(1).get("size").asInt()).isEqualTo(6);
    assertThat(revisions.get("next").isNull()).isTrue();
    assertThat(revisions.toString()).doesNotContain("example.invalid");

    JsonNode paged = service.json("/undertakings/" + id + "/artefacts/revisions?artefact=spec.md&limit=1");
    assertThat(paged.get("items")).hasSize(1);
    assertThat(paged.get("next").asString()).isEqualTo(second);
    JsonNode older = service.json("/undertakings/" + id + "/artefacts/revisions?artefact=spec.md&limit=1&after=" + second);
    assertThat(older.get("items").get(0).get("revision").asString()).isEqualTo(first);
    assertThat(older.get("next").isNull()).isTrue();

    HttpResponse<String> now = service.get(content(id, "spec.md", ""));
    HttpResponse<String> then = service.get(content(id, "spec.md", "&revision=" + first));
    assertThat(now.body()).isEqualTo("second\n");
    assertThat(then.body()).isEqualTo("first\n");
    assertThat(then.headers().firstValue("Custody-Revision")).hasValue(first);
    assertThat(then.headers().firstValue("Custody-Selection")).hasValue("requested");
    assertThat(then.headers().firstValue("Custody-State")).hasValue("committed");
    assertThat(then.headers().firstValue("Custody-Ref")).isEmpty();
    assertThat(then.headers().firstValue("Custody-Content-Hash")).isNotEqualTo(now.headers().firstValue("Custody-Content-Hash"));
    JsonNode historical = service.json("/undertakings/" + id + "/artefacts?revision=" + first);
    assertThat(artefactIds(historical)).containsExactlyInAnyOrder("meta.json", "spec.md");
    assertThat(historical.get("source").get("ref").isNull()).isTrue();
    assertThat(historical.get("source").get("selection").asString()).isEqualTo("requested");

    // Another process lands a commit on the branch. The next request answers from it; the old revisions still read.
    String third = git.commitFromOutside(branch, files("kitty-specs/beta/spec.md", "third\n"));
    HttpResponse<String> after = service.get(content(id, "spec.md", ""));
    assertThat(after.body()).isEqualTo("third\n");
    assertThat(after.headers().firstValue("Custody-Revision")).hasValue(third);
    assertThat(listed(id).get("source").get("revision").asString()).isEqualTo(third);
    assertThat(service.get(content(id, "spec.md", "&revision=" + second)).body()).isEqualTo("second\n");
    assertThat(service.get(content(id, "spec.md", "&revision=" + first)).body()).isEqualTo("first\n");
    assertThat(service.json("/undertakings/" + id + "/artefacts/revisions?artefact=spec.md").get("items")).hasSize(3);
  }

  // (4) ---------------------------------------------------------------------------------------------------------------

  @Test
  void aBranchThatDidNotChangeTheMaterialSinceItForkedIsSuperseded() throws Exception {
    String id = ulid(103);
    String trunk = "refs/heads/trunk-gamma";
    String fork = git.commit(trunk, base, files("kitty-specs/gamma/meta.json", meta(id, "gamma", null, null), "kitty-specs/gamma/spec.md", "old\n"));
    git.commit("refs/heads/stale-gamma", fork, files("unrelated.txt", "work elsewhere\n"));
    git.ref("refs/remotes/origin/also-stale-gamma", fork);
    String tip = git.commit(trunk, null, files("kitty-specs/gamma/spec.md", "new\n"));

    JsonNode detail = service.json("/undertakings/" + id);
    assertThat(detail.get("resolution").asString()).isEqualTo("resolved");
    assertThat(detail.get("source").get("selection").asString()).isEqualTo("supersedes");
    assertThat(detail.get("source").get("ref").asString()).isEqualTo(trunk);
    assertThat(detail.get("source").get("revision").asString()).isEqualTo(tip);
    assertThat(detail.get("holders")).hasSize(3);
    for (JsonNode holder : detail.get("holders")) {
      assertThat(holder.get("current").asBoolean()).isEqualTo(holder.get("ref").asString().equals(trunk));
    }
    assertThat(service.get(content(id, "spec.md", "")).body()).isEqualTo("new\n");
    // The stale state still reads when its ref is named.
    HttpResponse<String> stale = service.get(content(id, "spec.md", "&ref=" + q("refs/heads/stale-gamma")));
    assertThat(stale.body()).isEqualTo("old\n");
    assertThat(stale.headers().firstValue("Custody-Selection")).hasValue("requested");
  }

  @Test
  void ofSeveralChangedStatesTheOneOnTheRecordedBranchIsCurrent() throws Exception {
    String id = ulid(104);
    String recorded = "refs/heads/kitty/mission-delta";
    String fork = git.commit("refs/heads/fork-delta", base, files("kitty-specs/delta/meta.json", meta(id, "delta", "kitty/mission-delta", "main"), "kitty-specs/delta/spec.md", "start\n"));
    String tip = git.commit(recorded, fork, files("kitty-specs/delta/spec.md", "the mission branch\n"));
    git.commit("refs/heads/lane-delta", fork, files("kitty-specs/delta/spec.md", "a lane\n"));

    JsonNode detail = service.json("/undertakings/" + id);
    assertThat(detail.get("source").get("selection").asString()).isEqualTo("recorded-branch");
    assertThat(detail.get("source").get("ref").asString()).isEqualTo(recorded);
    assertThat(detail.get("source").get("revision").asString()).isEqualTo(tip);
    assertThat(service.get(content(id, "spec.md", "")).body()).isEqualTo("the mission branch\n");
  }

  @Test
  void severalChangedStatesWithNoRecordedBranchAreRefusedUntilARefIsNamed() throws Exception {
    String id = ulid(105);
    String fork = git.commit("refs/heads/fork-epsilon", base, files("kitty-specs/epsilon/meta.json", meta(id, "epsilon", null, "no-such-branch"), "kitty-specs/epsilon/spec.md", "start\n"));
    String one = git.commit("refs/heads/one-epsilon", fork, files("kitty-specs/epsilon/spec.md", "one\n"));
    String two = git.commit("refs/remotes/origin/two-epsilon", fork, files("kitty-specs/epsilon/spec.md", "two\n"));

    JsonNode summary = listed(id);
    assertThat(summary.get("resolution").asString()).isEqualTo("ambiguous");
    assertThat(summary.get("source").isNull()).isTrue();
    assertThat(summary.get("handle").asString()).isEqualTo("epsilon");

    for (String route : List.of("/artefacts", "/artefacts/content?artefact=spec.md", "/artefacts/revisions?artefact=spec.md")) {
      JsonNode problem = service.problem(409, "/undertakings/" + id + route);
      assertThat(problem.get("code").asString()).isEqualTo("undertaking_source_ambiguous");
      List<String> candidates = new ArrayList<>();
      problem.get("candidates").forEach(candidate -> candidates.add(candidate.get("ref").asString() + "@" + candidate.get("revision").asString()));
      assertThat(candidates).containsExactly("refs/heads/one-epsilon@" + one, "refs/remotes/origin/two-epsilon@" + two);
    }
    HttpResponse<String> named = service.get(content(id, "spec.md", "&ref=" + q("refs/remotes/origin/two-epsilon")));
    assertThat(named.statusCode()).isEqualTo(200);
    assertThat(named.body()).isEqualTo("two\n");
    assertThat(named.headers().firstValue("Custody-Selection")).hasValue("requested");
    assertThat(named.headers().firstValue("Custody-Ref")).hasValue("refs/remotes/origin/two-epsilon");
    assertThat(service.json("/undertakings/" + id + "/artefacts?ref=" + q("refs/heads/one-epsilon")).get("source").get("revision").asString()).isEqualTo(one);
    assertThat(service.problem(404, "/undertakings/" + id + "/artefacts?ref=" + q(MAIN)).get("code").asString()).isEqualTo("ref_not_found");
    assertThat(service.problem(400, "/undertakings/" + id + "/artefacts?ref=main").get("code").asString()).isEqualTo("ref_invalid");
  }

  // (5) ---------------------------------------------------------------------------------------------------------------

  @Test
  void invalidAndIneligibleReadsAreRefusedWithTheContractsCodes() throws Exception {
    String id = ulid(106);
    byte[] binary = {(byte) 0x89, 'P', 'N', 'G', 0, 1, 2, (byte) 0xff};
    String branch = "refs/heads/kitty/mission-zeta";
    String tip =
        git.commit(
            branch,
            base,
            files(
                "kitty-specs/zeta/meta.json", meta(id, "zeta", null, null),
                "kitty-specs/zeta/spec.md", "spec\n",
                "kitty-specs/zeta/diagram.png", binary,
                "kitty-specs/zeta/huge.md", "x".repeat(2 * 1024 * 1024 + 1),
                "kitty-specs/zeta/linked.md", new GitFixture.Link("../../README.md"),
                "kitty-specs/zeta/.hidden/note.md", "hidden\n",
                "kitty-specs/zeta/deploy.pem", "-----BEGIN\n",
                "kitty-specs/zeta/api-token.txt", "t0ken\n",
                "kitty-specs/zeta/status.json", "{}\n",
                "kitty-specs/zeta/status.events.jsonl", "{}\n"));
    String unreachable = git.commit(null, tip, files("kitty-specs/zeta/spec.md", "never on a branch\n"));
    String withoutIt = base;
    String root = "/undertakings/" + id;

    JsonNode listing = service.json(root + "/artefacts");
    assertThat(artefactIds(listing)).containsExactlyInAnyOrder("meta.json", "spec.md", "diagram.png", "huge.md");
    assertThat(artefact(listing, "diagram.png").get("readable").asBoolean()).isFalse();
    assertThat(artefact(listing, "diagram.png").get("unreadableReason").asString()).isEqualTo("artefact_not_text");
    assertThat(artefact(listing, "diagram.png").get("contentHash").isNull()).isTrue();
    assertThat(artefact(listing, "huge.md").get("unreadableReason").asString()).isEqualTo("artefact_too_large");
    assertThat(artefact(listing, "spec.md").get("unreadableReason").isNull()).isTrue();

    assertThat(service.problem(404, "/undertakings/" + ulid(999)).get("code").asString()).isEqualTo("undertaking_not_found");
    assertThat(service.problem(404, "/undertakings/not-an-id/artefacts").get("code").asString()).isEqualTo("undertaking_not_found");
    assertThat(service.problem(404, root + "/artefacts/content?artefact=absent.md").get("code").asString()).isEqualTo("artefact_not_found");
    assertThat(service.problem(404, root + "/artefacts/revisions?artefact=absent.md").get("code").asString()).isEqualTo("artefact_not_found");

    assertRefused(root, ".hidden/note.md", "dot_segment");
    assertRefused(root, "deploy.pem", "credential_name");
    assertRefused(root, "api-token.txt", "credential_name");
    assertRefused(root, "status.json", "events_record");
    assertRefused(root, "status.events.jsonl", "events_record");
    assertRefused(root, "linked.md", "symbolic_link");
    assertThat(service.problem(403, root + "/artefacts/revisions?artefact=status.json").get("reason").asString()).isEqualTo("events_record");

    for (String invalid : List.of("../zeta/spec.md", "/etc/passwd", "a//b.md", "a\\b.md", "./spec.md", "")) {
      assertThat(service.problem(400, root + "/artefacts/content?artefact=" + q(invalid)).get("code").asString()).as(invalid).isEqualTo("artefact_invalid");
    }
    assertThat(service.problem(400, root + "/artefacts/content").get("code").asString()).isEqualTo("artefact_invalid");

    assertThat(service.problem(415, root + "/artefacts/content?artefact=diagram.png").get("code").asString()).isEqualTo("artefact_not_text");
    assertThat(service.problem(413, root + "/artefacts/content?artefact=huge.md").get("code").asString()).isEqualTo("artefact_too_large");

    assertThat(service.problem(400, root + "/artefacts?revision=abc").get("code").asString()).isEqualTo("revision_invalid");
    assertThat(service.problem(400, root + "/artefacts?revision=" + tip.toUpperCase()).get("code").asString()).isEqualTo("revision_invalid");
    assertThat(service.problem(404, root + "/artefacts?revision=" + "0".repeat(40)).get("code").asString()).isEqualTo("revision_unavailable");
    assertThat(service.problem(404, root + "/artefacts?revision=" + unreachable).get("code").asString()).isEqualTo("revision_unavailable");
    assertThat(service.problem(404, root + "/artefacts/content?artefact=spec.md&revision=" + withoutIt).get("code").asString()).isEqualTo("revision_unavailable");

    assertThat(service.problem(400, root + "/artefacts?revision=" + tip + "&ref=" + q(branch)).get("code").asString()).isEqualTo("selector_conflict");
    assertThat(service.problem(400, root + "/artefacts/content?artefact=spec.md&workspace=0123456789abcdef&revision=" + tip).get("code").asString())
        .isEqualTo("selector_conflict");
    assertThat(service.problem(404, root + "/artefacts?workspace=0123456789abcdef").get("code").asString()).isEqualTo("workspace_not_found");

    assertThat(service.problem(400, root + "/artefacts/revisions?artefact=spec.md&after=" + "1".repeat(40)).get("code").asString()).isEqualTo("revision_invalid");
    assertThat(service.problem(400, root + "/artefacts/revisions?artefact=spec.md&after=" + withoutIt).get("code").asString()).isEqualTo("revision_invalid");
    assertThat(service.problem(404, root + "/artefacts/revisions?artefact=absent.md&after=" + tip).get("code").asString()).isEqualTo("artefact_not_found");
    assertThat(service.json(root + "/artefacts/revisions?artefact=spec.md&revision=" + tip).get("source").get("selection").asString()).isEqualTo("requested");
    assertThat(service.problem(400, root + "/artefacts/revisions?artefact=spec.md&revision=" + tip + "&ref=" + q(branch)).get("code").asString()).isEqualTo("selector_conflict");
    assertThat(service.problem(400, root + "/artefacts/revisions?artefact=spec.md&workspace=0123456789abcdef").get("code").asString()).isEqualTo("selector_conflict");
    assertThat(service.problem(400, root + "/artefacts/content?artefact=spec.md&artefact=meta.json").get("code").asString()).isEqualTo("parameter_invalid");
    assertThat(service.problem(400, root + "/artefacts?ref=" + q(branch) + "&ref=" + q(branch)).get("code").asString()).isEqualTo("parameter_invalid");
    assertRefused(root, "STATUS.JSON", "events_record");
    assertRefused(root, "Deploy.PEM", "credential_name");

    assertThat(service.problem(400, "/undertakings?pageCursor=nonsense").get("code").asString()).isEqualTo("page_cursor_invalid");
    assertThat(service.problem(400, "/undertakings?pageSize=0").get("code").asString()).isEqualTo("parameter_invalid");
    assertThat(service.problem(404, "/nowhere").get("code").asString()).isEqualTo("not_found");
  }

  private void assertRefused(String root, String artefact, String reason) throws Exception {
    JsonNode problem = service.problem(403, root + "/artefacts/content?artefact=" + q(artefact));
    assertThat(problem.get("code").asString()).as(artefact).isEqualTo("artefact_refused");
    assertThat(problem.get("reason").asString()).as(artefact).isEqualTo(reason);
  }

  // (6) ---------------------------------------------------------------------------------------------------------------

  @Test
  void aRequestWithoutTheTokenOrFromABrowserOrAForeignHostIsRefused() throws Exception {
    URI undertakings = URI.create(service.url("/undertakings"));
    HttpResponse<String> noToken = service.send(HttpRequest.newBuilder(undertakings).build());
    assertThat(noToken.statusCode()).isEqualTo(401);
    assertThat(RunningService.JSON.readTree(noToken.body()).get("code").asString()).isEqualTo("token_invalid");
    assertThat(noToken.headers().firstValue("Content-Type").orElse("")).startsWith("application/problem+json");
    HttpResponse<String> wrongToken = service.send(HttpRequest.newBuilder(undertakings).header("Authorization", "Bearer " + "x".repeat(43)).build());
    assertThat(wrongToken.statusCode()).isEqualTo(401);
    assertThat(service.send(HttpRequest.newBuilder(URI.create(service.url("/handshake"))).build()).statusCode()).isEqualTo(401);
    assertThat(service.send(HttpRequest.newBuilder(URI.create(service.url("/nowhere"))).build()).statusCode()).isEqualTo(401);

    // The guard answers before the token is looked at: with or without the right token, 403.
    for (String[] header : new String[][] {{"Origin", "http://127.0.0.1:" + service.port}, {"Origin", "https://example.org"}, {"Sec-Fetch-Site", "same-origin"}, {"Sec-Fetch-Site", "cross-site"}}) {
      HttpResponse<String> withToken = service.get("/undertakings", header[0], header[1]);
      assertThat(withToken.statusCode()).as(header[0] + ": " + header[1]).isEqualTo(403);
      assertThat(RunningService.JSON.readTree(withToken.body()).get("code").asString()).isEqualTo("request_refused");
      assertThat(service.send(HttpRequest.newBuilder(undertakings).header(header[0], header[1]).build()).statusCode()).isEqualTo(403);
    }
    assertThat(service.get("/undertakings", "Sec-Fetch-Site", "none").statusCode()).isEqualTo(200);

    assertThat(rawGet("/api/v1/undertakings", "evil.example:" + service.port)).startsWith("HTTP/1.1 403");
    assertThat(rawGet("/api/v1/undertakings", "127.0.0.1")).startsWith("HTTP/1.1 403");
    assertThat(rawGet("/api/v1/undertakings", "localhost:" + service.port)).startsWith("HTTP/1.1 200");
  }

  /** A GET with the right token and a chosen Host header, over a plain socket. */
  private String rawGet(String path, String host) throws Exception {
    try (Socket socket = new Socket("127.0.0.1", service.port)) {
      OutputStream out = socket.getOutputStream();
      out.write(("GET " + path + " HTTP/1.1\r\nHost: " + host + "\r\nAuthorization: Bearer " + service.token + "\r\nConnection: close\r\n\r\n").getBytes(StandardCharsets.US_ASCII));
      out.flush();
      try (InputStream in = socket.getInputStream()) {
        return new String(in.readAllBytes(), StandardCharsets.UTF_8);
      }
    }
  }

  // (7) ---------------------------------------------------------------------------------------------------------------

  @Test
  void aWorkingDraftIsServedOnlyWhenItsWorkspaceIsNamedAndIsMarked() throws Exception {
    String id = ulid(107);
    String head =
        git.commit(
            MAIN,
            null,
            files(
                "kitty-specs/eta/meta.json", meta(id, "eta", null, "main"),
                "kitty-specs/eta/spec.md", "committed\n",
                "kitty-specs/eta/plan.md", "plan\n",
                "kitty-specs/eta/gone.md", "gone\n",
                "kitty-specs/eta/big-kept.md", "k".repeat(OVER_THE_CAP),
                "kitty-specs/eta/big-rewritten.md", "r".repeat(OVER_THE_CAP),
                "kitty-specs/eta/grown.md", "small\n"));
    git.checkout();
    Path directory = git.root.resolve("kitty-specs/eta");
    // Files over the read cap: one as committed, one rewritten to another size, one that grew past the cap, one new.
    Files.writeString(directory.resolve("big-rewritten.md"), "R".repeat(OVER_THE_CAP + 7), StandardCharsets.UTF_8);
    Files.writeString(directory.resolve("grown.md"), "g".repeat(OVER_THE_CAP), StandardCharsets.UTF_8);
    Files.writeString(directory.resolve("big-new.md"), "n".repeat(OVER_THE_CAP), StandardCharsets.UTF_8);
    Files.writeString(directory.resolve("spec.md"), "a draft\n", StandardCharsets.UTF_8);
    Files.writeString(directory.resolve("notes.md"), "new notes\n", StandardCharsets.UTF_8);
    Files.writeString(directory.resolve("api-token.txt"), "t0ken\n", StandardCharsets.UTF_8);
    Files.delete(directory.resolve("gone.md"));
    Files.createSymbolicLink(directory.resolve("escape.md"), temp.resolve("repo/README.md"));
    String root = "/undertakings/" + id;

    JsonNode workspaces = service.json(root + "/workspaces");
    assertThat(workspaces.get("workspaces")).hasSize(1);
    JsonNode workspace = workspaces.get("workspaces").get(0);
    String workspaceId = workspace.get("workspaceId").asString();
    assertThat(workspaceId).matches("[0-9a-f]{16}");
    assertThat(workspace.get("ref").asString()).isEqualTo(MAIN);
    assertThat(workspace.get("revision").asString()).isEqualTo(head);
    Map<String, String> drafts = new LinkedHashMap<>();
    workspace.get("drafts").forEach(draft -> drafts.put(draft.get("artefactId").asString(), draft.get("change").asString()));
    assertThat(drafts)
        .containsExactly(
            Map.entry("big-new.md", "added"),
            Map.entry("big-rewritten.md", "modified"),
            Map.entry("gone.md", "deleted"),
            Map.entry("grown.md", "modified"),
            Map.entry("notes.md", "added"),
            Map.entry("spec.md", "modified"));
    assertThat(workspaces.toString()).doesNotContain(temp.toString()).doesNotContain("kitty-specs");

    // The default answer stays the committed material.
    HttpResponse<String> committed = service.get(content(id, "spec.md", ""));
    assertThat(committed.body()).isEqualTo("committed\n");
    assertThat(committed.headers().firstValue("Custody-State")).hasValue("committed");
    assertThat(artefactIds(service.json(root + "/artefacts"))).containsExactlyInAnyOrder("meta.json", "spec.md", "plan.md", "gone.md", "big-kept.md", "big-rewritten.md", "grown.md");
    assertThat(service.problem(404, root + "/artefacts/content?artefact=notes.md").get("code").asString()).isEqualTo("artefact_not_found");

    JsonNode working = service.json(root + "/artefacts?workspace=" + workspaceId);
    assertThat(working.get("source").get("state").asString()).isEqualTo("working");
    assertThat(working.get("source").get("workspace").asString()).isEqualTo(workspaceId);
    assertThat(working.get("source").get("revision").asString()).isEqualTo(head);
    assertThat(working.get("source").get("selection").asString()).isEqualTo("requested");
    assertThat(artefactIds(working)).containsExactlyInAnyOrder("meta.json", "spec.md", "plan.md", "notes.md", "big-kept.md", "big-rewritten.md", "grown.md", "big-new.md");
    // A working file over the cap is not read: it is unreadable, has no content hash, and its change is told by its size.
    for (String big : List.of("big-kept.md", "big-rewritten.md", "grown.md", "big-new.md")) {
      assertThat(artefact(working, big).get("unreadableReason").asString()).as(big).isEqualTo("artefact_too_large");
      assertThat(artefact(working, big).get("contentHash").isNull()).as(big).isTrue();
      assertThat(service.problem(413, root + "/artefacts/content?artefact=" + big + "&workspace=" + workspaceId).get("code").asString()).as(big).isEqualTo("artefact_too_large");
    }
    assertThat(artefact(working, "big-kept.md").get("draft").isNull()).isTrue();
    assertThat(artefact(working, "big-rewritten.md").get("draft").asString()).isEqualTo("modified");
    assertThat(artefact(working, "grown.md").get("draft").asString()).isEqualTo("modified");
    assertThat(artefact(working, "big-new.md").get("draft").asString()).isEqualTo("added");
    assertThat(artefact(working, "spec.md").get("draft").asString()).isEqualTo("modified");
    assertThat(artefact(working, "notes.md").get("draft").asString()).isEqualTo("added");
    assertThat(artefact(working, "plan.md").get("draft").isNull()).isTrue();

    HttpResponse<String> draft = service.get(content(id, "spec.md", "&workspace=" + workspaceId));
    assertThat(draft.body()).isEqualTo("a draft\n");
    assertThat(draft.headers().firstValue("Custody-State")).hasValue("working");
    assertThat(draft.headers().firstValue("Custody-Workspace")).hasValue(workspaceId);
    assertThat(draft.headers().firstValue("Custody-Revision")).hasValue(head);
    assertThat(draft.headers().firstValue("Custody-Selection")).hasValue("requested");
    assertThat(service.get(content(id, "notes.md", "&workspace=" + workspaceId)).body()).isEqualTo("new notes\n");
    assertThat(service.problem(404, root + "/artefacts/content?artefact=gone.md&workspace=" + workspaceId).get("code").asString()).isEqualTo("artefact_not_found");
    assertThat(service.problem(403, root + "/artefacts/content?artefact=escape.md&workspace=" + workspaceId).get("reason").asString()).isEqualTo("symbolic_link");
    assertThat(service.problem(403, root + "/artefacts/content?artefact=api-token.txt&workspace=" + workspaceId).get("reason").asString()).isEqualTo("credential_name");

    // A working file changes without a revision: the next read answers the new bytes.
    Files.writeString(directory.resolve("spec.md"), "a later draft\n", StandardCharsets.UTF_8);
    assertThat(service.get(content(id, "spec.md", "&workspace=" + workspaceId)).body()).isEqualTo("a later draft\n");
  }

  // (8) ---------------------------------------------------------------------------------------------------------------

  @Test
  void anUndertakingOnlyARemoteTrackingBranchHoldsIsServed() throws Exception {
    String id = ulid(108);
    String remote = "refs/remotes/origin/kitty/mission-theta";
    String tip = git.commit(remote, base, files("kitty-specs/theta/meta.json", meta(id, "theta", "kitty/mission-theta", "main"), "kitty-specs/theta/spec.md", "from the remote\n"));

    JsonNode summary = listed(id);
    assertThat(summary.get("source").get("ref").asString()).isEqualTo(remote);
    assertThat(summary.get("source").get("revision").asString()).isEqualTo(tip);
    HttpResponse<String> read = service.get(content(id, "spec.md", ""));
    assertThat(read.body()).isEqualTo("from the remote\n");
    assertThat(read.headers().firstValue("Custody-Ref")).hasValue(remote);
  }

  // D9, revised --------------------------------------------------------------------------------------------------------

  @Test
  void aSquashLandedMissionIsReadFromItsTargetNotFromItsSurvivingBranchOrABranchThatEditedIt() throws Exception {
    String id = ulid(110);
    String target = "refs/heads/target-iota";
    String metaJson = meta(id, "iota", "kitty/mission-iota", "target-iota");
    String trunk = git.commit(target, base, files("unrelated.txt", "trunk\n"));
    // The Mission branch holds the work in two commits; the target holds the squash of it, then a later change.
    git.commit("refs/heads/kitty/mission-iota", trunk, files("kitty-specs/iota/meta.json", metaJson, "kitty-specs/iota/spec.md", "a first draft\n"));
    git.commit("refs/heads/kitty/mission-iota", null, files("kitty-specs/iota/spec.md", "as authored\n"));
    git.commit(target, null, files("unrelated.txt", "the target moved meanwhile\n"));
    String squash = git.commit(target, null, files("kitty-specs/iota/meta.json", metaJson, "kitty-specs/iota/spec.md", "as authored\n"));
    String landed = git.commit(target, null, files("kitty-specs/iota/spec.md", "changed after landing\n"));
    // A later branch off the target edits the material: no record names it, so it does not matter.
    git.commit("refs/heads/aaa-wip-iota", landed, files("kitty-specs/iota/spec.md", "someone's snapshot\n"));

    JsonNode detail = service.json("/undertakings/" + id);
    assertThat(detail.get("source").get("selection").asString()).isEqualTo("recorded-branch");
    assertThat(detail.get("source").get("ref").asString()).isEqualTo(target);
    assertThat(detail.get("source").get("revision").asString()).isEqualTo(landed);
    assertThat(service.get(content(id, "spec.md", "")).body()).isEqualTo("changed after landing\n");
    assertThat(detail.get("holders")).hasSize(3);
    // The history is the target's: the squash and the change after it, not the Mission branch's two commits.
    JsonNode revisions = service.json("/undertakings/" + id + "/artefacts/revisions?artefact=spec.md").get("items");
    assertThat(revisions).hasSize(2);
    assertThat(revisions.get(1).get("revision").asString()).isEqualTo(squash);
  }

  @Test
  void whenTheRecordedBranchesAreGoneTheDefaultBranchHoldsTheCurrentState() throws Exception {
    String id = ulid(111);
    String metaJson = meta(id, "kappa", "deleted-mission-kappa", "deleted-target-kappa");
    String originMain = "refs/remotes/origin/main";
    String onDefault = git.commit(originMain, base, files("kitty-specs/kappa/meta.json", metaJson, "kitty-specs/kappa/spec.md", "on the default branch\n"));
    git.commit("refs/heads/aaa-other-kappa", base, files("kitty-specs/kappa/meta.json", metaJson, "kitty-specs/kappa/spec.md", "elsewhere\n"));
    // Without a default branch nothing tells the two apart.
    assertThat(listed(id).get("resolution").asString()).isEqualTo("ambiguous");

    git.symbolicRef("refs/remotes/origin/HEAD", originMain);
    JsonNode summary = listed(id);
    assertThat(summary.get("resolution").asString()).isEqualTo("resolved");
    assertThat(summary.get("source").get("selection").asString()).isEqualTo("default-branch");
    assertThat(summary.get("source").get("ref").asString()).isEqualTo(originMain);
    assertThat(summary.get("source").get("revision").asString()).isEqualTo(onDefault);
    HttpResponse<String> read = service.get(content(id, "spec.md", ""));
    assertThat(read.body()).isEqualTo("on the default branch\n");
    assertThat(read.headers().firstValue("Custody-Selection")).hasValue("default-branch");
  }

  @Test
  void aLocalTargetAheadOfItsRemoteTrackingBranchIsTheCurrentState() throws Exception {
    String id = ulid(112);
    String metaJson = meta(id, "lambda", null, "target-lambda");
    String behind = git.commit("refs/remotes/origin/target-lambda", base, files("kitty-specs/lambda/meta.json", metaJson, "kitty-specs/lambda/spec.md", "pushed\n"));
    String ahead = git.commit("refs/heads/target-lambda", behind, files("kitty-specs/lambda/spec.md", "committed locally since\n"));

    JsonNode detail = service.json("/undertakings/" + id);
    assertThat(detail.get("source").get("selection").asString()).isEqualTo("recorded-branch");
    assertThat(detail.get("source").get("ref").asString()).isEqualTo("refs/heads/target-lambda");
    assertThat(detail.get("source").get("revision").asString()).isEqualTo(ahead);
    assertThat(service.get(content(id, "spec.md", "")).body()).isEqualTo("committed locally since\n");
  }

  // Damaged and unusual repositories ------------------------------------------------------------------------------------

  @Test
  void aBranchWhoseTipCannotBeReadOrNamesNoAuthorDoesNotBreakTheOthers() throws Exception {
    String id = ulid(113);
    String withAuthor = git.commit(null, base, files("kitty-specs/mu/meta.json", meta(id, "mu", null, null), "kitty-specs/mu/spec.md", "mu\n"));
    String tree = git.repository().parseCommit(org.eclipse.jgit.lib.ObjectId.fromString(withAuthor)).getTree().name();
    String noAuthor = git.raw(org.eclipse.jgit.lib.Constants.OBJ_COMMIT, ("tree " + tree + "\ncommitter C <c@example.invalid> 1767000000 +0000\n\nno author line\n").getBytes(StandardCharsets.UTF_8));
    git.ref("refs/heads/no-author-mu", noAuthor);
    String missingTree = git.raw(org.eclipse.jgit.lib.Constants.OBJ_COMMIT, ("tree " + "1234567890".repeat(4) + "\nauthor A <a@example.invalid> 1 +0000\ncommitter A <a@example.invalid> 1 +0000\n\nno tree\n").getBytes(StandardCharsets.UTF_8));
    git.ref("refs/heads/missing-tree-mu", missingTree);
    String notACommit = git.raw(org.eclipse.jgit.lib.Constants.OBJ_BLOB, "a blob\n".getBytes(StandardCharsets.UTF_8));
    git.ref("refs/heads/blob-mu", notACommit);

    assertThat(listed(id).get("source").get("revision").asString()).isEqualTo(noAuthor);
    assertThat(listed(ulid(101)).get("resolution").asString()).isEqualTo("resolved");
    JsonNode revisions = service.json("/undertakings/" + id + "/artefacts/revisions?artefact=spec.md");
    assertThat(revisions.get("items")).hasSize(1);
    assertThat(revisions.get("items").get(0).has("author")).isFalse();
    assertThat(revisions.get("items").get(0).has("authoredAt")).isFalse();
    assertThat(revisions.get("items").get(0).get("summary").asString()).isEqualTo("no author line");
    assertThat(service.get(content(id, "spec.md", "")).body()).isEqualTo("mu\n");
  }

  @Test
  void aRefNameOutsideAsciiIsPercentEncodedInTheHeaderAndPlainInTheBody() throws Exception {
    String id = ulid(114);
    String ref = "refs/heads/kitty/übung nu";
    git.commit(ref.replace(" ", "-"), base, files("kitty-specs/nu/meta.json", meta(id, "nu", null, null), "kitty-specs/nu/spec.md", "nu\n"));
    assertThat(listed(id).get("source").get("ref").asString()).isEqualTo("refs/heads/kitty/übung-nu");
    assertThat(service.get(content(id, "spec.md", "")).headers().firstValue("Custody-Ref")).hasValue("refs/heads/kitty/%C3%BCbung-nu");
  }

  @Test
  void theListIsPagedNewestIdentityFirst() throws Exception {
    git.commit("refs/heads/paging", base, files("kitty-specs/p1/meta.json", meta(ulid(901), "p1", null, null), "kitty-specs/p2/meta.json", meta(ulid(902), "p2", null, null), "kitty-specs/p3/meta.json", meta(ulid(903), "p3", null, null)));
    JsonNode first = service.json("/undertakings?pageSize=2");
    assertThat(first.get("items").get(0).get("undertakingId").asString()).isEqualTo(ulid(903));
    assertThat(first.get("items").get(1).get("undertakingId").asString()).isEqualTo(ulid(902));
    JsonNode second = service.json("/undertakings?pageSize=1&pageCursor=" + first.get("next").asString());
    assertThat(second.get("items").get(0).get("undertakingId").asString()).isEqualTo(ulid(901));
    List<String> all = new ArrayList<>();
    for (String cursor = ""; cursor != null; ) {
      JsonNode page = service.json("/undertakings?pageSize=3" + cursor);
      page.get("items").forEach(item -> all.add(item.get("undertakingId").asString()));
      cursor = page.get("next").isNull() ? null : "&pageCursor=" + page.get("next").asString();
    }
    assertThat(all).doesNotHaveDuplicates().isSortedAccordingTo(java.util.Comparator.reverseOrder()).contains(ulid(901), ulid(902), ulid(903));
  }
}
