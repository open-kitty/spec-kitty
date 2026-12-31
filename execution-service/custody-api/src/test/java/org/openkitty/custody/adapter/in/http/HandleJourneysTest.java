package org.openkitty.custody.adapter.in.http;

import static org.assertj.core.api.Assertions.assertThat;
import static org.openkitty.custody.testsupport.GitFixture.meta;
import static org.openkitty.custody.testsupport.RunningService.q;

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
 * Someone holds what a person calls an undertaking, not its identity, and asks the service which undertaking that is. Every
 * answer is checked against the contract by {@link RunningService}.
 */
class HandleJourneysTest {

  private static final String MAIN = "refs/heads/main";

  /** Identities with distinct starts, oldest first. */
  private static final String NUMBERED = "01KAAAAAAA0000000000000001";
  private static final String CARRIES_OWN_START = "01KBBBBBBB0000000000000002";
  private static final String SAME_NUMBER = "01KCCCCCCC0000000000000003";
  private static final String RENAMED = "01KDDDDDDD0000000000000004";
  private static final String SHAPED_LIKE_A_START = "01KEEEEEEE0000000000000005";
  private static final String TWIN_OLD = "01KFFFFF000000000000000006";
  private static final String TWIN_NEW = "01KFFFFF000000000000000007";
  private static final String DIRECTORY_NAMED_OTHERWISE = "01KGGGGGGG0000000000000008";

  @TempDir Path temp;
  private GitFixture git;
  private RunningService service;

  @BeforeEach
  void aRepositoryWithUndertakingsNamedInEveryWay() throws Exception {
    Path root = Files.createDirectory(temp.resolve("repo"));
    git = GitFixture.init(root);
    String base = git.commit(MAIN, null, Map.of("README.md", "a repository\n"));
    git.commit(MAIN, null, Map.of(
        "kitty-specs/012-ledger-repair/meta.json", meta(NUMBERED, "012-ledger-repair", null, "main"),
        "kitty-specs/outbox-01KBBBBB/meta.json", meta(CARRIES_OWN_START, "outbox-01KBBBBB", null, "main"),
        "kitty-specs/012-status-door/meta.json", meta(SAME_NUMBER, "012-status-door", null, "main"),
        "kitty-specs/new-name/meta.json", meta(RENAMED, "new-name", null, "main"),
        "kitty-specs/ABCDEFGH/meta.json", meta(SHAPED_LIKE_A_START, "ABCDEFGH", null, "main"),
        "kitty-specs/twin-a/meta.json", meta(TWIN_OLD, "twin-a", null, "main"),
        "kitty-specs/twin-b/meta.json", meta(TWIN_NEW, "twin-b", null, "main"),
        // Its directory was numbered and its record was not, as some of Core's own Missions are.
        "kitty-specs/034-kept-apart/meta.json", meta(DIRECTORY_NAMED_OTHERWISE, "kept-apart", null, "main")));
    // A branch that still holds the renamed undertaking under its earlier name.
    git.commit("refs/heads/before-rename", base, Map.of("kitty-specs/old-name/meta.json", meta(RENAMED, "old-name", null, "main")));
    service = RunningService.start(root, temp.resolve("state"));
  }

  @AfterEach
  void stop() throws Exception {
    service.close();
    git.close();
  }

  private JsonNode ask(String handle) throws Exception {
    return service.json("/undertakings?handle=" + q(handle));
  }

  private static List<String> identities(JsonNode page) {
    List<String> ids = new ArrayList<>();
    page.get("items").forEach(item -> ids.add(item.get("undertakingId").asString()));
    return ids;
  }

  private static void assertAnswer(JsonNode page, String given, String level, String... ids) {
    assertThat(page.get("handle").get("given").asString()).isEqualTo(given);
    assertThat(page.get("handle").get("matchedBy").asString()).isEqualTo(level);
    assertThat(identities(page)).containsExactly(ids);
  }

  @Test
  void theRootSaysHowToAskAndTheAnswerLeadsToTheUndertaking() throws Exception {
    JsonNode byHandle = service.json("").get("_links").get("undertakings-by-handle");
    assertThat(byHandle.get("templated").asBoolean()).isTrue();
    String template = byHandle.get("href").asString();
    assertThat(template).endsWith("{?handle}");

    // RFC 6570 form-style query expansion of the one variable.
    String expanded = template.replace("{?handle}", "?handle=" + q("012-ledger-repair"));
    JsonNode page = service.followJson(RunningService.JSON.createObjectNode().put("href", expanded));
    assertAnswer(page, "012-ledger-repair", "handle", NUMBERED);

    JsonNode undertaking = service.followJson(page.get("items").get(0).get("_links").get("self"));
    assertThat(undertaking.get("undertakingId").asString()).isEqualTo(NUMBERED);
    assertThat(undertaking.get("handle").asString()).isEqualTo("012-ledger-repair");
    assertThat(service.followJson(page.get("_links").get("self"))).isEqualTo(page);
  }

  @Test
  void anUndertakingAnswersToItsIdentityAndToTheStartOfIt() throws Exception {
    assertAnswer(ask(NUMBERED), NUMBERED, "identity", NUMBERED);
    assertAnswer(ask("01KAAAAA"), "01KAAAAA", "identity-prefix", NUMBERED);
    assertAnswer(ask("01KAAAAAAA00"), "01KAAAAAAA00", "identity-prefix", NUMBERED);
  }

  @Test
  void anUndertakingAnswersToItsHandleWithoutTheNumberOrItsOwnIdentityPart() throws Exception {
    assertAnswer(ask("ledger-repair"), "ledger-repair", "plain-handle", NUMBERED);
    assertAnswer(ask("outbox"), "outbox", "plain-handle", CARRIES_OWN_START);
    assertAnswer(ask("outbox-01KBBBBB"), "outbox-01KBBBBB", "handle", CARRIES_OWN_START);
  }

  @Test
  void aHandleSeveralAnswerToGivesThemAllNewestFirstAndTheServiceDoesNotChoose() throws Exception {
    assertAnswer(ask("012"), "012", "number", SAME_NUMBER, NUMBERED);
    assertAnswer(ask("01KFFFFF"), "01KFFFFF", "identity-prefix", TWIN_NEW, TWIN_OLD);
  }

  @Test
  void anAmbiguousAnswerIsPagedLikeTheListingAndKeepsTheQuestion() throws Exception {
    JsonNode first = service.json("/undertakings?pageSize=1&handle=012");
    assertAnswer(first, "012", "number", SAME_NUMBER);
    JsonNode second = service.followJson(first.get("_links").get("next"));
    assertAnswer(second, "012", "number", NUMBERED);
    assertThat(second.get("_links").has("next")).isFalse();
  }

  @Test
  void nobodyAnsweringIsAnEmptyAnswerNotAnError() throws Exception {
    JsonNode unknown = ask("no-such-undertaking");
    assertThat(unknown.get("handle").get("given").asString()).isEqualTo("no-such-undertaking");
    assertThat(unknown.get("handle").get("matchedBy").isNull()).isTrue();
    assertThat(unknown.get("items")).isEmpty();
    assertThat(unknown.get("incompleteRefs")).isEmpty();

    // A full identity nobody holds: empty here, 404 on the undertaking's own route.
    JsonNode nobody = ask("01KZZZZZZZ0000000000000009");
    assertThat(nobody.get("handle").get("matchedBy").isNull()).isTrue();
    assertThat(nobody.get("items")).isEmpty();
    service.problem(404, "/undertakings/01KZZZZZZZ0000000000000009");
  }

  @Test
  void aTextShapedLikeTheStartOfAnIdentityIsNeverReadAsAHandle() throws Exception {
    // An undertaking has exactly this handle, yet the text is identity-shaped and no identity starts with it.
    JsonNode page = ask("ABCDEFGH");
    assertThat(page.get("handle").get("matchedBy").isNull()).isTrue();
    assertThat(page.get("items")).isEmpty();
    // It is still found by its identity.
    assertAnswer(ask("01KEEEEE"), "01KEEEEE", "identity-prefix", SHAPED_LIKE_A_START);
  }

  @Test
  void aRenamedUndertakingAnswersToBothNamesWhileABranchHoldsTheOldOne() throws Exception {
    assertAnswer(ask("new-name"), "new-name", "handle", RENAMED);
    assertAnswer(ask("old-name"), "old-name", "handle", RENAMED);
    // What it is called now is what its current source says.
    assertThat(ask("old-name").get("items").get(0).get("handle").asString()).isEqualTo("new-name");
  }

  @Test
  void anUndertakingAnswersToTheNameOfItsDirectoryAsToItsRecordedHandle() throws Exception {
    // Core's resolver reads the directory's name; a consumer moving from it must find the same undertaking.
    assertAnswer(ask("034-kept-apart"), "034-kept-apart", "handle", DIRECTORY_NAMED_OTHERWISE);
    assertAnswer(ask("034"), "034", "number", DIRECTORY_NAMED_OTHERWISE);
    assertAnswer(ask("kept-apart"), "kept-apart", "handle", DIRECTORY_NAMED_OTHERWISE);
    assertThat(ask("034").get("items").get(0).get("handle").asString()).isEqualTo("kept-apart");
  }

  @Test
  void aHandleWithCharactersAnAddressReservesComesBackAsGivenAndItsLinksAskTheSame() throws Exception {
    String given = "Ledger Repair & more=1+1?#%";
    JsonNode page = ask(given);
    assertThat(page.get("handle").get("given").asString()).isEqualTo(given);
    assertThat(page.get("handle").get("matchedBy").isNull()).isTrue();
    assertThat(service.followJson(page.get("_links").get("self"))).isEqualTo(page);
  }

  @Test
  void theListingWithoutAQuestionSaysSo() throws Exception {
    JsonNode page = service.json("/undertakings");
    assertThat(page.has("handle")).isTrue();
    assertThat(page.get("handle").isNull()).isTrue();
    assertThat(page.get("items")).hasSize(8);
  }

  @Test
  void aHandleThatCannotBeOneIsRefused() throws Exception {
    assertThat(service.problem(400, "/undertakings?handle=").get("code").asString()).isEqualTo("parameter_invalid");
    assertThat(service.problem(400, "/undertakings?handle=" + "a".repeat(129)).get("code").asString()).isEqualTo("parameter_invalid");
    assertThat(service.problem(400, "/undertakings?handle=a%01b").get("code").asString()).isEqualTo("parameter_invalid");
    assertThat(ask("a".repeat(128)).get("items")).isEmpty();
  }
}
