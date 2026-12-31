package org.openkitty.custody.domain;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import org.junit.jupiter.api.Test;
import org.openkitty.custody.domain.HandleLadder.Answer;
import org.openkitty.custody.domain.HandleLadder.Level;

/**
 * Which undertakings a handle names. The levels and their order are those of Core's resolver
 * ({@code specify_cli.context.mission_resolver}): a consumer that asks here must get what Core would answer from the same
 * records, except that several matches are an answer here and a refusal there.
 */
class HandleLadderTest {

  private static final String SMOKE = "01M6BTQXAAAAAAAAAAAAAAAAAA";
  private static final String OTHER = "01ZZZZZZBBBBBBBBBBBBBBBBBB";
  private static final String LEGACY = "01KAAAAACCCCCCCCCCCCCCCCCC";

  private final Map<String, Set<String>> held = new LinkedHashMap<>();

  private Answer ask(String given) {
    return HandleLadder.ask(given, held);
  }

  private static Answer answer(Level level, String... identities) {
    return new Answer(Optional.of(level), List.of(identities));
  }

  @Test
  void aFullIdentityNamesThatUndertakingAndNoOther() {
    held.put(SMOKE, Set.of("smoke-test-01M6BTQX"));
    held.put(OTHER, Set.of(SMOKE)); // a handle that spells another's identity does not answer to it

    assertThat(ask(SMOKE)).isEqualTo(answer(Level.IDENTITY, SMOKE));
  }

  @Test
  void aFullIdentityNobodyHoldsNamesNothingAndIsNotTriedAsAHandle() {
    held.put(OTHER, Set.of(SMOKE));

    assertThat(ask(SMOKE)).isEqualTo(HandleLadder.NOTHING);
  }

  @Test
  void theFirstEightCharactersOfAnIdentityNameEveryUndertakingThatStartsSoNewestFirst() {
    held.put(SMOKE, Set.of("smoke-test-01M6BTQX"));
    held.put("01M6BTQXZZZZZZZZZZZZZZZZZZ", Set.of("twin"));
    held.put(OTHER, Set.of("other"));

    assertThat(ask("01M6BTQX")).isEqualTo(answer(Level.IDENTITY_PREFIX, "01M6BTQXZZZZZZZZZZZZZZZZZZ", SMOKE));
  }

  @Test
  void aLongerPrefixIsTheSameQuestionAskedMorePrecisely() {
    held.put(SMOKE, Set.of("smoke-test-01M6BTQX"));
    held.put("01M6BTQXZZZZZZZZZZZZZZZZZZ", Set.of("twin"));

    assertThat(ask("01M6BTQXA")).isEqualTo(answer(Level.IDENTITY_PREFIX, SMOKE));
  }

  @Test
  void eightUppercaseCharactersAreAPrefixQuestionEvenWhenAHandleIsSpelledSo() {
    held.put(OTHER, Set.of("RELEASE1"));

    assertThat(ask("RELEASE1")).isEqualTo(HandleLadder.NOTHING);
  }

  @Test
  void aRecordedHandleNamesItsUndertakingBeforeAnyPlainForm() {
    held.put(SMOKE, Set.of("foo-bar"));
    held.put(LEGACY, Set.of("001-foo-bar"));

    assertThat(ask("foo-bar")).isEqualTo(answer(Level.HANDLE, SMOKE));
  }

  @Test
  void anUndertakingAnswersToEveryHandleItsBranchesRecord() {
    held.put(SMOKE, Set.of("old-name", "new-name"));

    assertThat(ask("old-name")).isEqualTo(answer(Level.HANDLE, SMOKE));
    assertThat(ask("new-name")).isEqualTo(answer(Level.HANDLE, SMOKE));
  }

  @Test
  void aHandleWithoutItsOwnIdentityTailOrItsNumberNamesItsUndertaking() {
    held.put(SMOKE, Set.of("smoke-test-01M6BTQX"));
    held.put(LEGACY, Set.of("083-legacy-thing"));

    assertThat(ask("smoke-test")).isEqualTo(answer(Level.PLAIN_HANDLE, SMOKE));
    assertThat(ask("legacy-thing")).isEqualTo(answer(Level.PLAIN_HANDLE, LEGACY));
  }

  @Test
  void aNumberedHandleWithItsOwnIdentityTailAnswersToBothShorterForms() {
    held.put(SMOKE, Set.of("083-smoke-test-01M6BTQX"));

    assertThat(ask("smoke-test-01M6BTQX")).isEqualTo(answer(Level.PLAIN_HANDLE, SMOKE));
    assertThat(ask("smoke-test")).isEqualTo(answer(Level.PLAIN_HANDLE, SMOKE));
  }

  @Test
  void anIdentityTailThatIsNotTheUndertakingsOwnIsPartOfItsName() {
    held.put(OTHER, Set.of("smoke-test-01M6BTQX"));

    assertThat(ask("smoke-test")).isEqualTo(HandleLadder.NOTHING);
  }

  @Test
  void everyUndertakingThatSharesAPlainHandleIsNamedNewestIdentityFirst() {
    held.put(LEGACY, Set.of("001-foo-bar"));
    held.put(SMOKE, Set.of("foo-bar-01M6BTQX"));

    assertThat(ask("foo-bar")).isEqualTo(answer(Level.PLAIN_HANDLE, SMOKE, LEGACY));
  }

  @Test
  void aNumberAloneNamesTheHandlesNumberedSo() {
    held.put(LEGACY, Set.of("083-legacy-thing"));
    held.put(SMOKE, Set.of("083-smoke-test-01M6BTQX"));
    held.put(OTHER, Set.of("0830-not-three-digits", "83"));

    assertThat(ask("083")).isEqualTo(answer(Level.NUMBER, SMOKE, LEGACY));
  }

  @Test
  void onlyThreeDigitsAndAHyphenAreANumber() {
    held.put(OTHER, Set.of("0830-longer", "83-shorter"));

    assertThat(ask("0830")).isEqualTo(HandleLadder.NOTHING);
    assertThat(ask("83")).isEqualTo(HandleLadder.NOTHING);
    // Not a number, so nothing to take off: the name has no shorter form.
    assertThat(ask("longer")).isEqualTo(HandleLadder.NOTHING);
    assertThat(ask("shorter")).isEqualTo(HandleLadder.NOTHING);
  }

  @Test
  void nineToTwentyFiveIdentityCharactersAreAPrefixQuestionToo() {
    // Where this ladder leaves Core's: Core asks only eight such characters as a prefix and would find this name.
    held.put(OTHER, Set.of("RELEASE2026"));

    assertThat(ask("RELEASE2026")).isEqualTo(HandleLadder.NOTHING);
  }

  @Test
  void aHandleSpelledAsANumberIsFoundAsAHandleFirst() {
    held.put(OTHER, Set.of("83"));
    held.put(LEGACY, Set.of("083-legacy-thing"));

    assertThat(ask("83")).isEqualTo(answer(Level.HANDLE, OTHER));
  }

  @Test
  void aHandleNothingAnswersToNamesNothing() {
    held.put(SMOKE, Set.of("smoke-test-01M6BTQX"));

    assertThat(ask("smoke")).isEqualTo(HandleLadder.NOTHING);
    assertThat(ask("084")).isEqualTo(HandleLadder.NOTHING);
  }
}
