package org.openkitty.custody.domain;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.atomic.AtomicInteger;
import org.assertj.core.api.InstanceOfAssertFactories;
import org.junit.jupiter.api.Test;
import org.openkitty.custody.domain.CurrentResolver.Ambiguous;
import org.openkitty.custody.domain.CurrentResolver.Outcome;
import org.openkitty.custody.domain.CurrentResolver.Resolved;
import org.openkitty.custody.domain.CurrentResolver.State;
import org.openkitty.custody.domain.Model.Selection;

/** The rule that says which state is current (design disposition D9), on histories described by their merge bases. */
class CurrentResolverTest {

  private static final List<String> DEFAULT_MAIN = List.of("refs/heads/main", "refs/remotes/origin/main");

  /** The material at the merge base of two commits, by "a|b" with a before b. */
  private final Map<String, Located> forkPoints = new HashMap<>();

  /** The trees the material had along the history of a commit, by that commit. */
  private final Map<String, List<String>> pasts = new HashMap<>();

  private final AtomicInteger mergeBasesAsked = new AtomicInteger();
  private final AtomicInteger historiesAsked = new AtomicInteger();

  private static Located material(String tree, String recordedBranch, String recordedTarget) {
    return new Located("dir", tree, new UndertakingRecord("handle", Optional.empty(), Optional.empty(), Optional.empty(), Optional.ofNullable(recordedBranch), Optional.ofNullable(recordedTarget)));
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

  private void past(String commit, String... trees) {
    pasts.put(commit, List.of(trees));
  }

  private Resolved resolve(List<String> defaultBranchRefs, State... states) {
    return assertThat(outcome(defaultBranchRefs, states)).asInstanceOf(InstanceOfAssertFactories.type(Resolved.class)).actual();
  }

  private Ambiguous undecided(List<String> defaultBranchRefs, State... states) {
    return assertThat(outcome(defaultBranchRefs, states)).asInstanceOf(InstanceOfAssertFactories.type(Ambiguous.class)).actual();
  }

  private Outcome outcome(List<String> defaultBranchRefs, State... states) {
    return CurrentResolver.resolve(
        List.of(states),
        defaultBranchRefs,
        (a, b) -> {
          mergeBasesAsked.incrementAndGet();
          return Optional.ofNullable(forkPoints.get(a.compareTo(b) < 0 ? a + "|" + b : b + "|" + a));
        },
        (tip, state) -> {
          historiesAsked.incrementAndGet();
          return pasts.getOrDefault(tip, List.of()).contains(state.treeId());
        });
  }

  @Test
  void oneStateIsCurrentAndNamedByTheDefaultBranchThenItsRecordedTargetThenItsOwnBranch() {
    String[] holders = {"refs/heads/a", "c1", "refs/heads/kitty/mission", "c2", "refs/heads/main", "c3", "refs/remotes/origin/release", "c4", "refs/remotes/origin/trunk", "c5", "refs/heads/trunk", "c6"};
    Resolved onDefault = resolve(List.of("refs/remotes/origin/trunk", "refs/heads/trunk"), state(material("t", "kitty/mission", "release"), holders));
    assertThat(onDefault.selection()).isEqualTo(Selection.ONLY);
    assertThat(onDefault.ref().ref()).as("within one name, the local branch").isEqualTo("refs/heads/trunk");
    assertThat(resolve(List.of(), state(material("t", "kitty/mission", "release"), holders)).ref().ref()).isEqualTo("refs/remotes/origin/release");
    assertThat(resolve(List.of(), state(material("t", "kitty/mission", "gone"), holders)).ref().ref()).isEqualTo("refs/heads/kitty/mission");
    assertThat(resolve(List.of(), state(material("t", null, null), holders)).ref().ref()).isEqualTo("refs/heads/a");
    assertThat(mergeBasesAsked.get() + historiesAsked.get()).isZero();
  }

  @Test
  void theSameMaterialOnTheDefaultBranchAndOnAPullRequestBranchIsNamedByTheDefaultBranch() {
    // The record names the pull-request branch as its target; the branch was squash-landed and main did not change it since.
    State only = state(material("landed", null, "issue-1"), "refs/remotes/origin/issue-1", "p", "refs/heads/main", "m", "refs/remotes/origin/main", "m");
    Resolved outcome = resolve(DEFAULT_MAIN, only);
    assertThat(outcome.selection()).isEqualTo(Selection.ONLY);
    assertThat(outcome.ref()).isEqualTo(new RefTip("refs/heads/main", "m"));
  }

  @Test
  void aSquashLandedBranchThatStillExistsIsSupersededByTheDefaultBranchThatMovedOn() {
    // The record names the pull-request branch itself as the target. No merge base orders the two: the branch forked
    // before the material existed. Main's history holds the branch's exact state (the squash) and a later change.
    Located branch = material("as-landed", null, "issue-1");
    Located main = material("later", null, "issue-1");
    past("m", "later", "as-landed");
    past("p", "as-landed", "earlier-draft");
    Resolved outcome = resolve(DEFAULT_MAIN, state(branch, "refs/remotes/origin/issue-1", "p"), state(main, "refs/heads/main", "m", "refs/remotes/origin/main", "m"));
    assertThat(outcome.selection()).isEqualTo(Selection.DEFAULT_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(main);
    assertThat(outcome.ref().ref()).isEqualTo("refs/heads/main");
  }

  @Test
  void aTargetBranchAheadOfTheDefaultBranchIsCurrent() {
    // In flight: the default branch's copy is as it was when the target branch forked.
    Located onMain = material("at-fork", "kitty/mission", "release");
    Located ahead = material("ahead", "kitty/mission", "release");
    forkPoint("m", "r", onMain);
    Resolved outcome = resolve(DEFAULT_MAIN, state(onMain, "refs/heads/main", "m"), state(ahead, "refs/heads/release", "r"));
    assertThat(outcome.selection()).isEqualTo(Selection.RECORDED_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(ahead);
    assertThat(outcome.ref().ref()).isEqualTo("refs/heads/release");
    assertThat(historiesAsked).as("the merge base of the first witnesses settled it").hasValue(0);
  }

  @Test
  void aTargetBranchAndTheDefaultBranchThatBothChangedAreAmbiguous() {
    Located onMain = material("main-tree", null, "release");
    Located onTarget = material("target-tree", null, "release");
    Located fork = material("at-fork", null, "release");
    forkPoint("m", "r", fork);
    past("m", "main-tree", "at-fork");
    past("r", "target-tree", "at-fork");
    Ambiguous outcome = undecided(DEFAULT_MAIN, state(onMain, "refs/heads/main", "m"), state(onTarget, "refs/heads/release", "r"), state(fork, "refs/heads/stale", "s"));
    assertThat(outcome.candidates()).extracting(State::located).containsExactly(onMain, onTarget);
  }

  @Test
  void anUndeclaredBranchThatEditedTheMaterialDoesNotMatterWhenTheDeclaredLineHoldsIt() {
    Located landed = material("landed", "kitty/mission", "main");
    Located wip = material("wip-tree", "kitty/mission", "main");
    forkPoint("m", "w", landed); // main did not change it since the WIP branch forked: by history alone the WIP branch is newer
    past("w", "wip-tree", "landed");
    Resolved outcome = resolve(List.of(), state(wip, "refs/heads/a-wip", "w"), state(landed, "refs/heads/main", "m", "refs/remotes/origin/main", "m"));
    assertThat(outcome.selection()).isEqualTo(Selection.RECORDED_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(landed);
    assertThat(outcome.ref().ref()).isEqualTo("refs/heads/main");
    assertThat(mergeBasesAsked.get() + historiesAsked.get()).isZero();
  }

  @Test
  void aMissionBranchLeftBehindWithOtherContentThanItsTargetIsNotGuessedAway() {
    // Squash-landed with a tree the Mission branch never had, or edited after landing: nothing orders the two.
    Located landed = material("landed", "kitty/mission", "main");
    Located missionBranch = material("mission-tree", "kitty/mission", "main");
    Ambiguous outcome = undecided(DEFAULT_MAIN, state(missionBranch, "refs/heads/kitty/mission", "k"), state(landed, "refs/heads/main", "m"));
    assertThat(outcome.candidates()).extracting(State::located).containsExactly(missionBranch, landed);
  }

  @Test
  void statesThatEachAppearInTheOthersHistoryAreAmbiguous() {
    Located one = material("one", null, "main");
    Located two = material("two", null, "main");
    past("a", "one", "two");
    past("b", "two", "one");
    Ambiguous outcome = undecided(List.of(), state(one, "refs/heads/main", "a"), state(two, "refs/remotes/origin/main", "b"));
    assertThat(outcome.candidates()).extracting(State::located).containsExactly(one, two);
  }

  @Test
  void aLocalAndARemoteTargetThatDifferByAFastForwardResolveToTheNewer() {
    Located older = material("older", null, "main");
    Located newer = material("newer", null, "main");
    forkPoint("local", "remote", older); // origin/main is an ancestor of local main
    Resolved outcome = resolve(List.of(), state(older, "refs/remotes/origin/main", "remote", "refs/heads/zzz-stale", "s"), state(newer, "refs/heads/main", "local"));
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
    Ambiguous outcome = undecided(List.of(), state(lane, "refs/heads/lane", "l"), state(local, "refs/heads/main", "a"), state(remote, "refs/remotes/origin/main", "b"));
    assertThat(outcome.candidates()).extracting(State::located).containsExactly(local, remote);
  }

  @Test
  void theUndertakingsOwnBranchDecidesWhenNoStateIsOnItsTarget() {
    Located mission = material("mission-tree", "kitty/mission", "main");
    Located lane = material("lane-tree", "kitty/mission", "main");
    Resolved outcome = resolve(DEFAULT_MAIN, state(lane, "refs/heads/lane", "l"), state(mission, "refs/remotes/origin/kitty/mission", "m"));
    assertThat(outcome.selection()).isEqualTo(Selection.RECORDED_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(mission);
    assertThat(outcome.ref().ref()).isEqualTo("refs/remotes/origin/kitty/mission");
  }

  @Test
  void theDefaultBranchDecidesWhenTheRecordedBranchesAreGone() {
    Located onMain = material("main-tree", "deleted-mission", "deleted-target");
    Located elsewhere = material("other-tree", "deleted-mission", "deleted-target");
    Resolved outcome = resolve(DEFAULT_MAIN, state(elsewhere, "refs/heads/a-branch", "a"), state(onMain, "refs/remotes/origin/main", "m", "refs/heads/b-branch", "b"));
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
    Resolved outcome = resolve(List.of(), state(first, "refs/heads/a", "a"), state(second, "refs/heads/b", "b"), state(third, "refs/remotes/origin/c", "c"));
    assertThat(outcome.selection()).isEqualTo(Selection.SUPERSEDES);
    assertThat(outcome.current().located()).isEqualTo(third);
  }

  @Test
  void statesThatBothChangedWithNoBranchToGoByAreAmbiguous() {
    Located one = material("one", null, "absent");
    Located two = material("two", null, null);
    Located stale = material("stale", null, null);
    forkPoint("s", "a", stale);
    Ambiguous outcome = undecided(List.of(), state(one, "refs/heads/a", "a"), state(two, "refs/heads/b", "b"), state(stale, "refs/heads/s", "s"));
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
      Resolved outcome = resolve(List.of(), state(old, holders.toArray(String[]::new)), state(changed, "refs/heads/m", "n"));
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
    Ambiguous outcome = undecided(List.of(), state(material("one", null, null), many), state(material("two", null, null), more));
    assertThat(outcome.candidates()).hasSize(2);
    assertThat(mergeBasesAsked.get()).isLessThanOrEqualTo(CurrentResolver.MERGE_BASE_BUDGET);
    assertThat(historiesAsked.get()).isLessThanOrEqualTo(CurrentResolver.HISTORY_BUDGET);
  }
}
