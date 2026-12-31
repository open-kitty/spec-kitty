package org.openkitty.custody.adapter.in.http;

import java.nio.charset.StandardCharsets;
import static org.assertj.core.api.Assertions.assertThat;
import static org.openkitty.custody.testsupport.GitFixture.meta;
import static org.openkitty.custody.testsupport.GitFixture.ulid;

import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.openkitty.custody.launch.BuildIdentity;
import org.openkitty.custody.testsupport.GitFixture;
import org.openkitty.custody.testsupport.RunningService;
import tools.jackson.databind.JsonNode;

/**
 * A consumer that knows one address, {@code GET /api/v1}, and from there only follows the links the service writes: every
 * request of the journey is the {@code href} of a link, used as given. The two exceptions are marked where they are made:
 * to see a {@code next} link on a small fixture the test asks for pages of one, which is a documented parameter and not a
 * step of the journey.
 */
class HypermediaJourneyTest {

  private static final String MAIN = "refs/heads/main";
  private static final Pattern LINK = Pattern.compile("<([^>]+)>; rel=\"([a-z]+)\"");

  @TempDir Path temp;

  private static JsonNode link(JsonNode resource, String relation) {
    assertThat(resource.get("_links").has(relation)).as("the relation " + relation + " of " + resource).isTrue();
    return resource.get("_links").get(relation);
  }

  private static JsonNode named(JsonNode items, String key, String value) {
    for (JsonNode item : items) {
      if (item.get(key).asString().equals(value)) {
        return item;
      }
    }
    throw new AssertionError("nothing with " + key + " " + value + " in " + items);
  }

  /** The targets of an RFC 8288 {@code Link} header by relation, each as a link a client follows. */
  private static Map<String, JsonNode> headerLinks(HttpResponse<String> response) {
    Map<String, JsonNode> links = new LinkedHashMap<>();
    Matcher matcher = LINK.matcher(response.headers().firstValue("Link").orElse(""));
    while (matcher.find()) {
      links.put(matcher.group(2), RunningService.JSON.createObjectNode().put("href", matcher.group(1)));
    }
    return links;
  }

  @Test
  void everyJourneyIsCompletedFromTheRootByFollowingLinksOnly() throws Exception {
    String id = ulid(501);
    String ambiguousId = ulid(502);
    Path root = Files.createDirectory(temp.resolve("repo"));
    try (GitFixture git = GitFixture.init(root)) {
      String base = git.commit(MAIN, null, Map.of("README.md", "a repository\n"));
      String first = git.commit(MAIN, null, Map.of("kitty-specs/linked/meta.json", meta(id, "linked", null, "main"), "kitty-specs/linked/spec.md", "first\n", "kitty-specs/linked/old.md", "old\n"));
      git.commit(MAIN, null, Map.of("kitty-specs/linked/spec.md", "second\n"));
      git.commit("refs/heads/one", base, Map.of("kitty-specs/torn/meta.json", meta(ambiguousId, "torn", null, null), "kitty-specs/torn/spec.md", "one\n"));
      git.commit("refs/heads/two", base, Map.of("kitty-specs/torn/meta.json", meta(ambiguousId, "torn", null, null), "kitty-specs/torn/spec.md", "two\n"));
      git.checkout();
      Files.writeString(root.resolve("kitty-specs/linked/spec.md"), "a draft\n", StandardCharsets.UTF_8);
      Files.writeString(root.resolve("kitty-specs/linked/notes.md"), "never committed\n", StandardCharsets.UTF_8);
      Files.delete(root.resolve("kitty-specs/linked/old.md"));

      try (RunningService service = RunningService.start(root, temp.resolve("state"), "--working-drafts")) {
        // The one address a consumer knows.
        JsonNode api = service.json("");
        assertThat(service.json("/")).isEqualTo(api);
        assertThat(api.get("_links").propertyNames()).containsExactly("self", "undertakings", "undertakings-by-handle", "handshake", "health", "build", "service-desc");
        assertThat(service.followJson(link(api, "self"))).isEqualTo(api);
        assertThat(api.get("capabilities").get("workingDrafts").asBoolean()).isTrue();
        assertThat(service.endpoint.get("working_drafts").asBoolean()).isTrue();

        // Which build runs: the root says it, the build route says the same, and the handshake's version is the build's.
        BuildIdentity build = BuildIdentity.packaged();
        assertThat(api.get("build").get("version").asString()).isEqualTo(build.version());
        assertThat(api.get("build").get("commit_sha").asString()).isEqualTo(build.commitSha());
        assertThat(api.get("build").get("build_date").asString()).isEqualTo(build.buildDate());
        assertThat(service.followJson(link(api, "build"))).isEqualTo(api.get("build"));
        assertThat(service.followJson(link(api, "handshake")).get("serviceVersion").asString()).isEqualTo(build.version());
        assertThat(service.followJson(link(api, "health")).get("status").asString()).isEqualTo("ready");

        // The contract document describes itself; a client that holds it is not sent it again.
        HttpResponse<String> contract = service.follow(link(api, "service-desc"));
        assertThat(contract.statusCode()).isEqualTo(200);
        assertThat(contract.body()).startsWith("openapi: 3.1.0").doesNotContain("$ref");
        String tag = contract.headers().firstValue("ETag").orElseThrow();
        assertThat(tag).matches("\"sha256:[0-9a-f]{64}\"");
        String contractPath = link(api, "service-desc").get("href").asString().substring("/api/v1".length());
        HttpResponse<String> unchanged = service.get(contractPath, "If-None-Match", tag);
        assertThat(unchanged.statusCode()).isEqualTo(304);
        assertThat(unchanged.body()).isEmpty();
        assertThat(unchanged.headers().firstValue("ETag")).hasValue(tag);
        assertThat(service.get(contractPath, "If-None-Match", "W/" + tag + ", \"other\"").statusCode()).isEqualTo(304);
        assertThat(service.get(contractPath, "If-None-Match", "\"other\"").statusCode()).isEqualTo(200);

        // List the undertakings, page by page.
        JsonNode page = service.followJson(link(api, "undertakings"));
        assertThat(page.get("items")).hasSize(2);
        JsonNode firstPage = service.json("/undertakings?pageSize=1"); // not a link: a page size chosen to see `next`
        assertThat(firstPage.get("items")).hasSize(1);
        JsonNode secondPage = service.followJson(link(firstPage, "next"));
        assertThat(secondPage.get("items")).hasSize(1);
        assertThat(secondPage.get("_links").has("next")).isFalse();
        assertThat(service.followJson(link(firstPage, "self"))).isEqualTo(firstPage);

        // Open one, list its artefacts, read one.
        JsonNode undertaking = service.followJson(link(named(page.get("items"), "undertakingId", id), "self"));
        assertThat(undertaking.get("handle").asString()).isEqualTo("linked");
        JsonNode listing = service.followJson(link(undertaking, "artefacts"));
        assertThat(service.followJson(link(listing, "self"))).isEqualTo(listing);
        assertThat(service.followJson(link(listing, "undertaking"))).isEqualTo(undertaking);
        JsonNode spec = named(listing.get("artefacts"), "artefactId", "spec.md");
        HttpResponse<String> now = service.follow(link(spec, "content"));
        assertThat(now.body()).isEqualTo("second\n");

        // The bytes carry their links in a header: back to the listing they belong to, on to the revisions.
        Map<String, JsonNode> fromContent = headerLinks(now);
        assertThat(fromContent.keySet()).containsExactly("up", "revisions");
        assertThat(service.followJson(fromContent.get("up")).get("source").get("revision")).isEqualTo(listing.get("source").get("revision"));

        // List its revisions, page through them, read the old one, and see the undertaking as it was then.
        JsonNode revisions = service.followJson(link(spec, "revisions"));
        assertThat(service.followJson(fromContent.get("revisions")).get("items")).isEqualTo(revisions.get("items"));
        assertThat(revisions.get("items")).hasSize(2);
        assertThat(service.followJson(link(revisions, "up")).get("artefacts")).isEqualTo(listing.get("artefacts"));
        JsonNode oldest = revisions.get("items").get(1);
        assertThat(oldest.get("revision").asString()).isEqualTo(first);
        assertThat(service.follow(link(oldest, "content")).body()).isEqualTo("first\n");
        JsonNode then = service.followJson(link(oldest, "artefacts"));
        assertThat(then.get("source").get("revision").asString()).isEqualTo(first);
        assertThat(service.follow(link(named(then.get("artefacts"), "artefactId", "spec.md"), "content")).body()).isEqualTo("first\n");
        // The history as of that revision holds that revision only.
        assertThat(service.followJson(link(named(then.get("artefacts"), "artefactId", "spec.md"), "revisions")).get("items")).hasSize(1);
        // Not a link as given: a limit added to it, to see `next`.
        JsonNode pagedRevisions = service.json(link(spec, "revisions").get("href").asString().substring("/api/v1".length()) + "&limit=1");
        JsonNode olderPage = service.followJson(link(pagedRevisions, "next"));
        assertThat(olderPage.get("items").get(0).get("revision").asString()).isEqualTo(first);
        assertThat(olderPage.get("_links").has("next")).isFalse();

        // See the drafts: the working places, the files as they stand there, and a draft's bytes.
        JsonNode workspaces = service.followJson(link(undertaking, "workspaces"));
        assertThat(service.followJson(link(workspaces, "undertaking"))).isEqualTo(undertaking);
        JsonNode workspace = workspaces.get("workspaces").get(0);
        assertThat(service.follow(link(named(workspace.get("drafts"), "artefactId", "spec.md"), "content")).body()).isEqualTo("a draft\n");
        assertThat(named(workspace.get("drafts"), "artefactId", "old.md").get("_links").has("content")).as("a deleted draft has no content").isFalse();
        JsonNode working = service.followJson(link(workspace, "artefacts"));
        assertThat(working.get("source").get("state").asString()).isEqualTo("working");
        HttpResponse<String> draft = service.follow(link(named(working.get("artefacts"), "artefactId", "spec.md"), "content"));
        assertThat(draft.body()).isEqualTo("a draft\n");
        assertThat(headerLinks(draft).keySet()).containsExactly("up");
        assertThat(service.followJson(headerLinks(draft).get("up")).get("source").get("state").asString()).isEqualTo("working");
        // A working file's history is that of the commit checked out; a file never committed has none to link to.
        assertThat(service.followJson(link(named(working.get("artefacts"), "artefactId", "spec.md"), "revisions")).get("items")).hasSize(2);
        assertThat(named(working.get("artefacts"), "artefactId", "notes.md").get("_links").has("revisions")).isFalse();

        // An ambiguous undertaking has no current artefacts; its holders, and the refusal's candidates, lead on.
        JsonNode torn = service.followJson(link(named(page.get("items"), "undertakingId", ambiguousId), "self"));
        assertThat(torn.get("resolution").asString()).isEqualTo("ambiguous");
        assertThat(torn.get("_links").has("artefacts")).isFalse();
        JsonNode one = service.followJson(link(named(torn.get("holders"), "ref", "refs/heads/one"), "artefacts"));
        assertThat(service.follow(link(named(one.get("artefacts"), "artefactId", "spec.md"), "content")).body()).isEqualTo("one\n");
        JsonNode refusal = service.problem(409, "/undertakings/" + ambiguousId + "/artefacts");
        JsonNode two = service.followJson(link(named(refusal.get("candidates"), "ref", "refs/heads/two"), "artefacts"));
        assertThat(service.follow(link(named(two.get("artefacts"), "artefactId", "spec.md"), "content")).body()).isEqualTo("two\n");
      }
    }
  }
}
