package org.openkitty.custody;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import org.junit.jupiter.api.Test;
import org.openkitty.custody.Arrangement.Located;
import org.openkitty.custody.Arrangement.UndertakingRecord;
import org.openkitty.custody.CurrentResolver.Outcome;
import org.openkitty.custody.CurrentResolver.State;
import org.openkitty.custody.Model.Selection;
import org.openkitty.custody.store.MaterialStore.RefTip;

/** The rule that says which state is current (design disposition D9), on histories described by their merge bases. */
class CurrentResolverTest {

  /** The material at the merge base of two commits, by "a|b" with a before b. */
  private final Map<String, Located> forkPoints = new HashMap<>();

  private static Located material(String tree, String recordedBranch, String recordedTarget) {
    return new Located("dir", tree, new UndertakingRecord("handle", null, null, null, recordedBranch, recordedTarget));
  }

  private static State state(Located located, String... refsAndCommits) {
    List<RefTip> holders = new java.util.ArrayList<>();
    for (int i = 0; i < refsAndCommits.length; i += 2) {
      holders.add(new RefTip(refsAndCommits[i], refsAndCommits[i + 1]));
    }
    holders.sort(CurrentResolver.PREFERENCE);
    return new State(located, holders);
  }

  private void forkPoint(String commitA, String commitB, Located material) {
    forkPoints.put(commitA.compareTo(commitB) < 0 ? commitA + "|" + commitB : commitB + "|" + commitA, material);
  }

  private Outcome resolve(State... states) {
    return CurrentResolver.resolve(List.of(states), (a, b) -> Optional.ofNullable(forkPoints.get(a.compareTo(b) < 0 ? a + "|" + b : b + "|" + a)));
  }

  @Test
  void oneStateIsCurrentAndALocalBranchIsReportedBeforeARemoteTrackingOne() {
    Located only = material("t1", null, null);
    Outcome outcome = resolve(state(only, "refs/remotes/origin/a", "c1", "refs/heads/z", "c2", "refs/heads/m", "c3"));
    assertThat(outcome.selection()).isEqualTo(Selection.ONLY);
    assertThat(outcome.ref()).isEqualTo(new RefTip("refs/heads/m", "c3"));
  }

  @Test
  void amongEqualHoldersTheBranchTheRecordNamesIsReported() {
    Located only = material("t1", null, "main");
    Outcome outcome = resolve(state(only, "refs/heads/a-fork", "c1", "refs/remotes/origin/main", "c2", "refs/heads/zzz", "c3"));
    assertThat(outcome.selection()).isEqualTo(Selection.ONLY);
    assertThat(outcome.ref()).isEqualTo(new RefTip("refs/remotes/origin/main", "c2"));
  }

  @Test
  void aStateUnchangedSinceTheForkIsSupersededByTheOneThatChanged() {
    Located old = material("old", null, null);
    Located changed = material("new", null, null);
    forkPoint("stale", "main", old);
    Outcome outcome = resolve(state(old, "refs/heads/stale", "stale"), state(changed, "refs/heads/main", "main"));
    assertThat(outcome.selection()).isEqualTo(Selection.SUPERSEDES);
    assertThat(outcome.current().located()).isEqualTo(changed);
    assertThat(outcome.ref().ref()).isEqualTo("refs/heads/main");
  }

  @Test
  void aChainOfStaleStatesLeavesTheNewest() {
    Located first = material("1", null, null);
    Located second = material("2", null, null);
    Located third = material("3", null, null);
    forkPoint("a", "b", first);
    forkPoint("a", "c", first);
    forkPoint("b", "c", second);
    Outcome outcome = resolve(state(first, "refs/heads/a", "a"), state(second, "refs/heads/b", "b"), state(third, "refs/remotes/origin/c", "c"));
    assertThat(outcome.selection()).isEqualTo(Selection.SUPERSEDES);
    assertThat(outcome.current().located()).isEqualTo(third);
  }

  @Test
  void ofStatesThatBothChangedTheOneOnItsRecordedBranchIsCurrent() {
    Located base = material("base", "mission", "main");
    Located mission = material("mission-tree", "mission", "main");
    Located lane = material("lane-tree", "mission", "main");
    forkPoint("l", "m", base);
    Outcome outcome = resolve(state(lane, "refs/heads/lane", "l"), state(mission, "refs/heads/mission", "m"));
    assertThat(outcome.selection()).isEqualTo(Selection.RECORDED_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(mission);
    assertThat(outcome.ref().ref()).isEqualTo("refs/heads/mission");
  }

  @Test
  void theRecordedTargetDecidesWhenNoStateIsOnItsRecordedBranch() {
    Located landed = material("landed", "gone", "main");
    Located lane = material("lane-tree", "gone", "main");
    Outcome outcome = resolve(state(lane, "refs/heads/lane", "l"), state(landed, "refs/remotes/origin/main", "m"));
    assertThat(outcome.selection()).isEqualTo(Selection.RECORDED_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(landed);
    assertThat(outcome.ref().ref()).isEqualTo("refs/remotes/origin/main");
  }

  @Test
  void statesThatBothChangedWithNoRecordedBranchAreAmbiguous() {
    Located one = material("one", null, null);
    Located two = material("two", null, "absent");
    Located stale = material("stale", null, null);
    forkPoint("s", "a", stale);
    Outcome outcome = resolve(state(one, "refs/heads/a", "a"), state(two, "refs/heads/b", "b"), state(stale, "refs/heads/s", "s"));
    assertThat(outcome.resolved()).isFalse();
    assertThat(outcome.candidates()).extracting(State::located).containsExactly(one, two);
  }

  @Test
  void twoStatesThatEachNameTheirOwnBranchAreAmbiguous() {
    Located one = material("one", "a", null);
    Located two = material("two", "b", null);
    Outcome outcome = resolve(state(one, "refs/heads/a", "a"), state(two, "refs/heads/b", "b"));
    assertThat(outcome.resolved()).isFalse();
  }
}
