package org.openkitty.custody;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import org.openkitty.custody.Arrangement.Located;
import org.openkitty.custody.Arrangement.UndertakingRecord;
import org.openkitty.custody.CurrentResolver.Outcome;
import org.openkitty.custody.CurrentResolver.State;
import org.openkitty.custody.Model.Selection;
import org.openkitty.custody.store.MaterialStore.RefTip;

/** The rule that says which state is current (design disposition D9), on histories described by their merge bases. */
class CurrentResolverTest {

  private static final List<String> DEFAULT_MAIN = List.of("refs/heads/main", "refs/remotes/origin/main");

  /** The material at the merge base of two commits, by "a|b" with a before b. */
  private final Map<String, Located> forkPoints = new HashMap<>();

  private final AtomicInteger mergeBasesAsked = new AtomicInteger();

  private static Located material(String tree, String recordedBranch, String recordedTarget) {
    return new Located("dir", tree, new UndertakingRecord("handle", null, null, null, recordedBranch, recordedTarget));
  }

  private static State state(Located located, String... refsAndCommits) {
    List<RefTip> holders = new ArrayList<>();
    for (int i = 0; i < refsAndCommits.length; i += 2) {
      holders.add(new RefTip(refsAndCommits[i], refsAndCommits[i + 1]));
    }
    holders.sort(CurrentResolver.PREFERENCE);
    return new State(located, holders);
  }

  private void forkPoint(String commitA, String commitB, Located material) {
    forkPoints.put(commitA.compareTo(commitB) < 0 ? commitA + "|" + commitB : commitB + "|" + commitA, material);
  }

  private Outcome resolve(List<String> defaultBranchRefs, State... states) {
    return CurrentResolver.resolve(
        List.of(states),
        defaultBranchRefs,
        (a, b) -> {
          mergeBasesAsked.incrementAndGet();
          return Optional.ofNullable(forkPoints.get(a.compareTo(b) < 0 ? a + "|" + b : b + "|" + a));
        });
  }

  @Test
  void oneStateIsCurrentAndNamedByItsRecordedTargetThenItsOwnBranchThenTheDefaultBranch() {
    String[] holders = {"refs/heads/a", "c1", "refs/heads/kitty/mission", "c2", "refs/heads/main", "c3", "refs/remotes/origin/release", "c4", "refs/heads/trunk", "c5"};
    Outcome target = resolve(List.of("refs/heads/trunk"), state(material("t", "kitty/mission", "release"), holders));
    assertThat(target.selection()).isEqualTo(Selection.ONLY);
    assertThat(target.ref().ref()).isEqualTo("refs/remotes/origin/release");
    assertThat(resolve(List.of("refs/heads/trunk"), state(material("t", "kitty/mission", "gone"), holders)).ref().ref()).isEqualTo("refs/heads/kitty/mission");
    assertThat(resolve(List.of("refs/heads/trunk"), state(material("t", null, null), holders)).ref().ref()).isEqualTo("refs/heads/trunk");
    assertThat(resolve(List.of(), state(material("t", null, null), holders)).ref().ref()).isEqualTo("refs/heads/a");
  }

  @Test
  void theRecordedTargetHoldsTheCurrentStateWhateverOtherBranchesDid() {
    // A Mission squash-landed on main; its Mission branch survives with other content, and a WIP branch edited the material.
    Located landed = material("landed", "kitty/mission", "main");
    Located missionBranch = material("mission-tree", "kitty/mission", "main");
    Located wip = material("wip-tree", "kitty/mission", "main");
    forkPoint("m", "w", landed); // main did not change it since the WIP branch forked: the old rule let the WIP branch win
    Outcome outcome =
        resolve(List.of(), state(wip, "refs/heads/a-wip", "w"), state(missionBranch, "refs/heads/kitty/mission", "k"), state(landed, "refs/heads/main", "m", "refs/remotes/origin/main", "m"));
    assertThat(outcome.selection()).isEqualTo(Selection.RECORDED_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(landed);
    assertThat(outcome.ref().ref()).isEqualTo("refs/heads/main");
    assertThat(mergeBasesAsked).hasValue(0);
  }

  @Test
  void aLocalAndARemoteTargetThatDifferByAFastForwardResolveToTheNewer() {
    Located older = material("older", null, "main");
    Located newer = material("newer", null, "main");
    forkPoint("local", "remote", older); // origin/main is an ancestor of local main
    Outcome outcome = resolve(List.of(), state(older, "refs/remotes/origin/main", "remote", "refs/heads/zzz-stale", "s"), state(newer, "refs/heads/main", "local"));
    assertThat(outcome.selection()).isEqualTo(Selection.RECORDED_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(newer);
    assertThat(outcome.ref().ref()).isEqualTo("refs/heads/main");
    assertThat(mergeBasesAsked).hasValue(1);
  }

  @Test
  void aLocalAndARemoteTargetThatBothChangedAreAmbiguousBetweenThoseTwoOnly() {
    Located local = material("local", null, "main");
    Located remote = material("remote", null, "main");
    Located lane = material("lane", null, "main");
    Outcome outcome = resolve(List.of(), state(lane, "refs/heads/lane", "l"), state(local, "refs/heads/main", "a"), state(remote, "refs/remotes/origin/main", "b"));
    assertThat(outcome.resolved()).isFalse();
    assertThat(outcome.candidates()).extracting(State::located).containsExactly(local, remote);
  }

  @Test
  void theUndertakingsOwnBranchDecidesWhenNoStateIsOnItsTarget() {
    Located mission = material("mission-tree", "kitty/mission", "main");
    Located lane = material("lane-tree", "kitty/mission", "main");
    Outcome outcome = resolve(DEFAULT_MAIN, state(lane, "refs/heads/lane", "l"), state(mission, "refs/remotes/origin/kitty/mission", "m"));
    assertThat(outcome.selection()).isEqualTo(Selection.RECORDED_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(mission);
    assertThat(outcome.ref().ref()).isEqualTo("refs/remotes/origin/kitty/mission");
  }

  @Test
  void theDefaultBranchDecidesWhenTheRecordedBranchesAreGone() {
    Located onMain = material("main-tree", "deleted-mission", "deleted-target");
    Located elsewhere = material("other-tree", "deleted-mission", "deleted-target");
    Outcome outcome = resolve(DEFAULT_MAIN, state(elsewhere, "refs/heads/a-branch", "a"), state(onMain, "refs/remotes/origin/main", "m", "refs/heads/b-branch", "b"));
    assertThat(outcome.selection()).isEqualTo(Selection.DEFAULT_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(onMain);
    assertThat(outcome.ref().ref()).isEqualTo("refs/remotes/origin/main");
  }

  @Test
  void withNoBranchToGoByAStateUnchangedSinceTheForkIsSuperseded() {
    Located first = material("1", null, null);
    Located second = material("2", null, null);
    Located third = material("3", null, null);
    forkPoint("a", "b", first);
    forkPoint("a", "c", first);
    forkPoint("b", "c", second);
    Outcome outcome = resolve(List.of(), state(first, "refs/heads/a", "a"), state(second, "refs/heads/b", "b"), state(third, "refs/remotes/origin/c", "c"));
    assertThat(outcome.selection()).isEqualTo(Selection.SUPERSEDES);
    assertThat(outcome.current().located()).isEqualTo(third);
  }

  @Test
  void statesThatBothChangedWithNoBranchToGoByAreAmbiguous() {
    Located one = material("one", null, "absent");
    Located two = material("two", null, null);
    Located stale = material("stale", null, null);
    forkPoint("s", "a", stale);
    Outcome outcome = resolve(List.of(), state(one, "refs/heads/a", "a"), state(two, "refs/heads/b", "b"), state(stale, "refs/heads/s", "s"));
    assertThat(outcome.resolved()).isFalse();
    assertThat(outcome.candidates()).extracting(State::located).containsExactly(one, two);
  }

  @Test
  void aSupersessionOnlyALateHolderProvesIsFoundWhateverTheBranchesAreCalled() {
    // Ten refs hold the old state; only the one with the last tip forked from where the material was still old.
    Located old = material("old", null, null);
    Located changed = material("new", null, null);
    forkPoint("c9", "n", old);
    for (String prefix : List.of("refs/heads/a", "refs/heads/z")) {
      List<String> holders = new ArrayList<>();
      for (int i = 0; i < 10; i++) {
        // Under one prefix the proving ref sorts first by name, under the other last.
        holders.add(prefix + (prefix.endsWith("a") ? 9 - i : i));
        holders.add("c" + i);
      }
      Outcome outcome = resolve(List.of(), state(old, holders.toArray(String[]::new)), state(changed, "refs/heads/m", "n"));
      assertThat(outcome.selection()).as(prefix).isEqualTo(Selection.SUPERSEDES);
      assertThat(outcome.current().located()).isEqualTo(changed);
    }
  }

  @Test
  void oneResolutionAsksForABoundedNumberOfMergeBases() {
    String[] many = new String[400];
    String[] more = new String[400];
    for (int i = 0; i < 200; i++) {
      many[2 * i] = "refs/heads/a" + i;
      many[2 * i + 1] = "a" + i;
      more[2 * i] = "refs/heads/b" + i;
      more[2 * i + 1] = "b" + i;
    }
    Outcome outcome = resolve(List.of(), state(material("one", null, null), many), state(material("two", null, null), more));
    assertThat(outcome.resolved()).isFalse();
    assertThat(mergeBasesAsked.get()).isLessThanOrEqualTo(CurrentResolver.MERGE_BASE_BUDGET);
  }
}
