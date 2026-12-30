package org.openkitty.custody.domain;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Random;
import java.util.concurrent.atomic.AtomicInteger;
import org.assertj.core.api.InstanceOfAssertFactories;
import org.junit.jupiter.api.Test;
import org.openkitty.custody.domain.CurrentResolver.Ambiguous;
import org.openkitty.custody.domain.CurrentResolver.Outcome;
import org.openkitty.custody.domain.CurrentResolver.Resolved;
import org.openkitty.custody.domain.CurrentResolver.Standing;
import org.openkitty.custody.domain.CurrentResolver.State;
import org.openkitty.custody.domain.Model.Selection;

/**
 * The rule that says which state is current (design disposition D9), on histories described by what their merge bases
 * and their pasts hold. Commits are named by any text: the rule may not depend on how the names sort.
 */
class CurrentResolverTest {

  private static final List<String> DEFAULT_MAIN = List.of("refs/heads/main", "refs/remotes/origin/main");
  private static final Standing ORIGIN_MAIN = new Standing(DEFAULT_MAIN, Optional.of("origin"));
  /** One remote that names no default branch, as after {@code git remote add} and a fetch. */
  private static final Standing ORIGIN_ONLY = new Standing(List.of(), Optional.of("origin"));

  /** The material at each merge base of two commits, by "a|b" with a before b. */
  private final Map<String, List<Optional<Located>>> forks = new HashMap<>();

  /** The trees the material had along the history of a commit, by that commit. */
  private final Map<String, List<String>> pasts = new HashMap<>();

  /** The refs whose material is not known, and the commits whose history cannot be read. */
  private List<String> unknown = List.of();

  /** The refs that have the identity twice, or a record of it that cannot be understood. */
  private List<String> doubtful = List.of();

  private List<String> unreadableHistories = List.of();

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

  private static String pair(String commitA, String commitB) {
    return commitA.compareTo(commitB) < 0 ? commitA + "|" + commitB : commitB + "|" + commitA;
  }

  /** The two commits have these merge bases, each holding this material (null: the base does not hold the undertaking). */
  private void fork(String commitA, String commitB, Located... materialAtEachBase) {
    List<Optional<Located>> atBases = new ArrayList<>();
    for (Located material : materialAtEachBase) {
      atBases.add(Optional.ofNullable(material));
    }
    forks.put(pair(commitA, commitB), atBases);
  }

  private void past(String commit, String... trees) {
    pasts.put(commit, List.of(trees));
  }

  private Resolved resolve(Standing standing, State... states) {
    return assertThat(outcome(standing, states)).asInstanceOf(InstanceOfAssertFactories.type(Resolved.class)).actual();
  }

  private Ambiguous undecided(Standing standing, State... states) {
    return assertThat(outcome(standing, states)).asInstanceOf(InstanceOfAssertFactories.type(Ambiguous.class)).actual();
  }

  private Outcome outcome(Standing standing, State... states) {
    return CurrentResolver.resolve(
        List.of(states),
        unknown,
        doubtful,
        standing,
        (a, b) -> {
          mergeBasesAsked.incrementAndGet();
          return forks.getOrDefault(pair(a, b), List.of());
        },
        (tip, state) -> {
          historiesAsked.incrementAndGet();
          if (unreadableHistories.contains(tip)) {
            throw new CurrentResolver.EvidenceUnreadable(null);
          }
          return pasts.getOrDefault(tip, List.of()).contains(state.treeId());
        });
  }

  // One state ---------------------------------------------------------------------------------------------------------

  @Test
  void oneStateIsCurrentAndNamedByTheDefaultBranchThenItsRecordedTargetThenItsOwnBranch() {
    String[] holders = {"refs/heads/a", "c1", "refs/heads/kitty/mission", "c2", "refs/heads/main", "c3", "refs/remotes/origin/release", "c4", "refs/remotes/origin/trunk", "c5", "refs/heads/trunk", "c6"};
    Resolved onDefault = resolve(new Standing(List.of("refs/remotes/origin/trunk", "refs/heads/trunk"), Optional.of("origin")), state(material("t", "kitty/mission", "release"), holders));
    assertThat(onDefault.selection()).isEqualTo(Selection.ONLY);
    assertThat(onDefault.ref().ref()).as("within one name, the local branch").isEqualTo("refs/heads/trunk");
    assertThat(resolve(ORIGIN_ONLY, state(material("t", "kitty/mission", "release"), holders)).ref().ref()).isEqualTo("refs/remotes/origin/release");
    assertThat(resolve(ORIGIN_ONLY, state(material("t", "kitty/mission", "gone"), holders)).ref().ref()).isEqualTo("refs/heads/kitty/mission");
    assertThat(resolve(ORIGIN_ONLY, state(material("t", null, null), holders)).ref().ref()).isEqualTo("refs/heads/a");
    assertThat(mergeBasesAsked.get() + historiesAsked.get()).isZero();
  }

  @Test
  void theSameMaterialOnTheDefaultBranchAndOnAPullRequestBranchIsNamedByTheDefaultBranch() {
    // The record names the pull-request branch as its target; the branch was squash-landed and main did not change it since.
    State only = state(material("landed", null, "issue-1"), "refs/remotes/origin/issue-1", "p", "refs/heads/main", "m", "refs/remotes/origin/main", "m");
    Resolved outcome = resolve(ORIGIN_MAIN, only);
    assertThat(outcome.selection()).isEqualTo(Selection.ONLY);
    assertThat(outcome.ref()).isEqualTo(new RefTip("refs/heads/main", "m"));
  }

  @Test
  void withNoLineADoubtfulBranchLeavesEvenOneStateUndecidedAndAnUnreadableOneDoesNot() {
    State only = state(material("t", null, null), "refs/heads/twice", "c1");
    unknown = List.of("refs/heads/dark");
    assertThat(resolve(ORIGIN_MAIN, only).selection()).isEqualTo(Selection.ONLY);
    doubtful = List.of("refs/heads/twice");
    undecided(ORIGIN_MAIN, only);
  }

  // The declared line -------------------------------------------------------------------------------------------------

  @Test
  void aSquashLandedBranchThatStillExistsIsSupersededByTheDefaultBranchThatMovedOn() {
    // The record names the pull-request branch itself as the target. No merge base orders the two: the branch forked
    // before the material existed. Main's history holds the branch's exact state (the squash) and a later change.
    Located branch = material("as-landed", null, "issue-1");
    Located main = material("later", null, "issue-1");
    fork("m", "p", (Located) null);
    past("m", "later", "as-landed");
    past("p", "as-landed", "earlier-draft");
    Resolved outcome = resolve(ORIGIN_MAIN, state(branch, "refs/remotes/origin/issue-1", "p"), state(main, "refs/heads/main", "m", "refs/remotes/origin/main", "m"));
    assertThat(outcome.selection()).isEqualTo(Selection.DEFAULT_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(main);
    assertThat(outcome.ref().ref()).isEqualTo("refs/heads/main");
  }

  @Test
  void aTargetBranchAheadOfTheDefaultBranchIsCurrent() {
    // In flight: the default branch's copy is as it was when the target branch forked.
    Located onMain = material("at-fork", "kitty/mission", "release");
    Located ahead = material("ahead", "kitty/mission", "release");
    fork("m", "r", onMain);
    past("r", "ahead", "at-fork");
    past("m", "at-fork");
    Resolved outcome = resolve(ORIGIN_MAIN, state(onMain, "refs/heads/main", "m"), state(ahead, "refs/heads/release", "r"));
    assertThat(outcome.selection()).isEqualTo(Selection.RECORDED_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(ahead);
    assertThat(outcome.ref().ref()).isEqualTo("refs/heads/release");
  }

  @Test
  void aTargetBranchAndTheDefaultBranchThatBothChangedAreAmbiguous() {
    Located onMain = material("main-tree", null, "release");
    Located onTarget = material("target-tree", null, "release");
    Located fork = material("at-fork", null, "release");
    fork("m", "r", fork);
    past("m", "main-tree", "at-fork");
    past("r", "target-tree", "at-fork");
    Ambiguous outcome = undecided(ORIGIN_MAIN, state(onMain, "refs/heads/main", "m"), state(onTarget, "refs/heads/release", "r"), state(fork, "refs/heads/stale", "s"));
    assertThat(outcome.candidates()).extracting(State::located).containsExactly(onMain, onTarget);
  }

  @Test
  void anUndeclaredBranchThatEditedTheMaterialDoesNotMatterWhenTheDeclaredLineHoldsIt() {
    Located landed = material("landed", "kitty/mission", "main");
    Located wip = material("wip-tree", "kitty/mission", "main");
    fork("m", "w", landed); // main did not change it since the WIP branch forked: by history alone the WIP branch is newer
    past("w", "wip-tree", "landed");
    Resolved outcome = resolve(ORIGIN_ONLY, state(wip, "refs/heads/a-wip", "w"), state(landed, "refs/heads/main", "m", "refs/remotes/origin/main", "m"));
    assertThat(outcome.selection()).isEqualTo(Selection.RECORDED_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(landed);
    assertThat(outcome.ref().ref()).isEqualTo("refs/heads/main");
    assertThat(mergeBasesAsked.get() + historiesAsked.get()).isZero();
  }

  @Test
  void aBranchCannotPutItselfOnTheLineByEditingItsOwnRecord() {
    // The branch rewrote the record to name itself as the target and changed the material; main's copy names main.
    Located onMain = material("main-tree", null, "main");
    Located selfDeclared = material("edited", null, "evil");
    fork("e", "m", onMain); // by history alone the branch is ahead of main
    past("e", "edited", "main-tree");
    Resolved outcome = resolve(ORIGIN_MAIN, state(selfDeclared, "refs/heads/evil", "e"), state(onMain, "refs/heads/main", "m"));
    assertThat(outcome.selection()).isEqualTo(Selection.DEFAULT_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(onMain);
    assertThat(mergeBasesAsked.get() + historiesAsked.get()).as("the branch is no part of the question").isZero();
  }

  @Test
  void theDefaultBranchsRecordNamesTheLineForEveryState() {
    // Main's copy names the target; the target branch's own copy of the record names nothing. It is on the line all the same.
    Located onMain = material("at-fork", null, "release");
    Located ahead = material("ahead", null, null);
    fork("m", "r", onMain);
    Resolved outcome = resolve(ORIGIN_MAIN, state(onMain, "refs/heads/main", "m"), state(ahead, "refs/remotes/origin/release", "r"));
    assertThat(outcome.selection()).isEqualTo(Selection.RECORDED_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(ahead);
  }

  @Test
  void aBranchOfAnotherRemoteIsNeverOnTheLine() {
    // A fork's main is ahead of origin's with other content. It is a holder, and no more.
    Located upstream = material("upstream", null, "main");
    Located forked = material("fork-content", null, "main");
    fork("f", "m", upstream);
    Resolved outcome = resolve(ORIGIN_MAIN, state(forked, "refs/remotes/fork/main", "f"), state(upstream, "refs/heads/main", "m", "refs/remotes/origin/main", "m"));
    assertThat(outcome.selection()).isEqualTo(Selection.DEFAULT_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(upstream);
    assertThat(mergeBasesAsked.get() + historiesAsked.get()).isZero();
  }

  @Test
  void withSeveralRemotesAndNoneNamedDefaultNoRemoteBranchIsOnTheLine() {
    Standing noDefault = new Standing(List.of(), Optional.empty());
    Located local = material("local", null, "main");
    Located remote = material("remote", null, "main");
    fork("l", "o", local); // origin/main is ahead of the local main
    Resolved outcome = resolve(noDefault, state(remote, "refs/remotes/origin/main", "o", "refs/remotes/fork/main", "o"), state(local, "refs/heads/main", "l"));
    assertThat(outcome.selection()).isEqualTo(Selection.RECORDED_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(local);
  }

  @Test
  void aLocalAndARemoteTargetThatDifferByAFastForwardResolveToTheNewer() {
    Located older = material("older", null, "main");
    Located newer = material("newer", null, "main");
    fork("local", "remote", older); // origin/main is an ancestor of local main
    Resolved outcome = resolve(ORIGIN_ONLY, state(older, "refs/remotes/origin/main", "remote", "refs/heads/zzz-stale", "s"), state(newer, "refs/heads/main", "local"));
    assertThat(outcome.selection()).isEqualTo(Selection.RECORDED_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(newer);
    assertThat(outcome.ref().ref()).isEqualTo("refs/heads/main");
    assertThat(mergeBasesAsked).as("only the refs of the line are witnesses").hasValue(1);
  }

  @Test
  void aLocalAndARemoteTargetThatBothChangedAreAmbiguousBetweenThoseTwoOnly() {
    Located local = material("local", null, "main");
    Located remote = material("remote", null, "main");
    Located lane = material("lane", null, "main");
    Ambiguous outcome = undecided(ORIGIN_ONLY, state(lane, "refs/heads/lane", "l"), state(local, "refs/heads/main", "a"), state(remote, "refs/remotes/origin/main", "b"));
    assertThat(outcome.candidates()).extracting(State::located).containsExactly(local, remote);
  }

  @Test
  void theUndertakingsOwnBranchDecidesWhenTheDefaultBranchDoesNotHoldIt() {
    Located mission = material("mission-tree", "kitty/mission", "main");
    Located lane = material("lane-tree", "kitty/mission", "main");
    Resolved outcome = resolve(ORIGIN_MAIN, state(lane, "refs/heads/lane", "l"), state(mission, "refs/remotes/origin/kitty/mission", "m"));
    assertThat(outcome.selection()).isEqualTo(Selection.RECORDED_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(mission);
    assertThat(outcome.ref().ref()).isEqualTo("refs/remotes/origin/kitty/mission");
  }

  @Test
  void theDefaultBranchDecidesWhenTheRecordedBranchesAreGone() {
    Located onMain = material("main-tree", "deleted-mission", "deleted-target");
    Located elsewhere = material("other-tree", "deleted-mission", "deleted-target");
    Resolved outcome = resolve(ORIGIN_MAIN, state(elsewhere, "refs/heads/a-branch", "a"), state(onMain, "refs/remotes/origin/main", "m", "refs/heads/b-branch", "b"));
    assertThat(outcome.selection()).isEqualTo(Selection.DEFAULT_BRANCH);
    assertThat(outcome.current().located()).isEqualTo(onMain);
    assertThat(outcome.ref().ref()).isEqualTo("refs/remotes/origin/main");
  }

  // Evidence that disagrees, or is missing --------------------------------------------------------------------------------

  @Test
  void aMissionBranchLeftBehindWithOtherContentThanItsTargetIsNotGuessedAway() {
    // Squash-landed with a tree the Mission branch never had, or edited after landing: nothing orders the two.
    Located landed = material("landed", "kitty/mission", "main");
    Located missionBranch = material("mission-tree", "kitty/mission", "main");
    Ambiguous outcome = undecided(ORIGIN_MAIN, state(missionBranch, "refs/heads/kitty/mission", "k"), state(landed, "refs/heads/main", "m"));
    assertThat(outcome.candidates()).extracting(State::located).containsExactly(missionBranch, landed);
  }

  @Test
  void statesThatEachAppearInTheOthersHistoryAreAmbiguous() {
    Located one = material("one", null, "main");
    Located two = material("two", null, "main");
    past("a", "one", "two");
    past("b", "two", "one");
    Ambiguous outcome = undecided(ORIGIN_ONLY, state(one, "refs/heads/main", "a"), state(two, "refs/remotes/origin/main", "b"));
    assertThat(outcome.candidates()).extracting(State::located).containsExactly(one, two);
  }

  @Test
  void aBranchThatCountsAndCannotBeReadLeavesTheSourceAmbiguousAndAnyOtherDecidesNothing() {
    State only = state(material("t", "kitty/mission", "release"), "refs/heads/feature", "f");
    for (String ref : List.of("refs/heads/main", "refs/remotes/origin/main", "refs/heads/release", "refs/remotes/origin/kitty/mission")) {
      unknown = List.of(ref);
      assertThat(undecided(ORIGIN_MAIN, only).candidates()).as(ref).containsExactly(only);
    }
    unknown = List.of("refs/heads/stray", "refs/remotes/fork/main");
    assertThat(resolve(ORIGIN_MAIN, only).current()).isEqualTo(only);
    // The default branch's record is the one that names; a feature branch's own names then do not count.
    unknown = List.of("refs/heads/release");
    assertThat(resolve(ORIGIN_MAIN, state(material("t", null, "main"), "refs/heads/main", "m"), only).selection()).isEqualTo(Selection.DEFAULT_BRANCH);
  }

  @Test
  void aHistoryThatCannotBeReadIsNotAHistoryThatSaysNo() {
    // Each state is in the other's past, which is a contradiction; with one of the two histories unreadable it still is one.
    Located one = material("one", null, "main");
    Located two = material("two", null, "main");
    past("a", "one", "two");
    past("b", "two", "one");
    for (String commit : List.of("a", "b")) {
      unreadableHistories = List.of(commit);
      assertThat(undecided(ORIGIN_ONLY, state(one, "refs/heads/main", "a"), state(two, "refs/remotes/origin/main", "b")).candidates()).hasSize(2);
    }
  }

  @Test
  void mergeBasesThatHoldDifferentMaterialProveNothing() {
    // A criss-cross: each branch merged the other and kept its own. One base holds main's state, the other the branch's.
    Located onMain = material("A", "feat", "main");
    Located onBranch = material("B", "feat", "main");
    fork("m", "f", onMain, onBranch);
    assertThat(undecided(ORIGIN_MAIN, state(onMain, "refs/heads/main", "m"), state(onBranch, "refs/heads/feat", "f")).candidates()).hasSize(2);
    // A base that does not hold the undertaking at all disagrees with one that does.
    fork("m", "f", onMain, null);
    assertThat(undecided(ORIGIN_MAIN, state(onMain, "refs/heads/main", "m"), state(onBranch, "refs/heads/feat", "f")).candidates()).hasSize(2);
    // Every base holds main's state: main did not change it since.
    fork("m", "f", onMain, onMain);
    assertThat(resolve(ORIGIN_MAIN, state(onMain, "refs/heads/main", "m"), state(onBranch, "refs/heads/feat", "f")).current().located()).isEqualTo(onBranch);
  }

  @Test
  void witnessesOfOneStateThatContradictEachOtherDecideNothingWhateverTheirCommitsAreCalled() {
    // Main merged the branch and then went back to what it had: the stale origin/main and the local main hold the same
    // material at two commits. From the stale one the branch is ahead; from the local one the branch was merged long ago.
    Located onMain = material("M0", "feat", "main");
    Located onBranch = material("B", "feat", "main");
    for (String[] names : new String[][] {{"a-stale", "z-local", "m-feat"}, {"z-stale", "a-local", "m-feat"}, {"m-stale", "z-local", "a-feat"}, {"z-stale", "m-local", "a-feat"}}) {
      forks.clear();
      pasts.clear();
      String stale = names[0];
      String local = names[1];
      String feat = names[2];
      fork(stale, feat, onMain);
      fork(local, feat, onBranch);
      past(local, "M0", "B");
      past(feat, "B", "M0");
      Ambiguous outcome = undecided(ORIGIN_MAIN, state(onMain, "refs/remotes/origin/main", stale, "refs/heads/main", local), state(onBranch, "refs/heads/feat", feat));
      assertThat(outcome.candidates()).as(String.join(" ", names)).extracting(State::located).containsExactly(onMain, onBranch);
    }
  }

  @Test
  void theOutcomeDoesNotDependOnTheOrderOfStatesOrHoldersOrOnWhatCommitsAreCalled() {
    // Three states on the line: main at the fork, a target ahead of it, and a Mission branch that both changed against.
    Random random = new Random(20261230);
    for (int round = 0; round < 200; round++) {
      forks.clear();
      pasts.clear();
      List<String> names = new ArrayList<>(List.of("c1", "c2", "c3", "c4", "c5", "c6", "c7"));
      Collections.shuffle(names, random);
      String main = names.get(0);
      String originMain = names.get(1);
      String target = names.get(2);
      String mission = names.get(3);
      Located atFork = material("at-fork", "kitty/mission", "release");
      Located ahead = material("ahead", "kitty/mission", "release");
      Located other = material("other", "kitty/mission", "release");
      for (String mainTip : List.of(main, originMain)) {
        fork(mainTip, target, atFork);
        fork(mainTip, mission, atFork);
      }
      fork(target, mission, atFork);
      past(target, "ahead", "at-fork");
      past(mission, "other", "at-fork");
      List<State> states =
          new ArrayList<>(
              List.of(
                  state(atFork, "refs/heads/main", main, "refs/remotes/origin/main", originMain),
                  state(ahead, "refs/heads/release", target),
                  state(other, "refs/heads/kitty/mission", mission)));
      Collections.shuffle(states, random);
      Ambiguous outcome = undecided(ORIGIN_MAIN, states.toArray(State[]::new));
      assertThat(outcome.candidates()).as("round " + round).extracting(State::located).containsExactlyInAnyOrder(ahead, other);
    }
  }

  // No declared line ----------------------------------------------------------------------------------------------------

  @Test
  void withNoBranchToGoByAStateUnchangedSinceTheForkIsSuperseded() {
    Located first = material("1", null, null);
    Located second = material("2", null, null);
    Located third = material("3", null, null);
    fork("a", "b", first);
    fork("a", "c", first);
    fork("b", "c", second);
    Resolved outcome = resolve(ORIGIN_ONLY, state(first, "refs/heads/a", "a"), state(second, "refs/heads/b", "b"), state(third, "refs/remotes/origin/c", "c"));
    assertThat(outcome.selection()).isEqualTo(Selection.SUPERSEDES);
    assertThat(outcome.current().located()).isEqualTo(third);
  }

  @Test
  void statesThatBothChangedWithNoBranchToGoByAreAmbiguous() {
    Located one = material("one", null, "absent");
    Located two = material("two", null, null);
    Located stale = material("stale", null, null);
    fork("s", "a", stale);
    fork("s", "b", stale);
    Ambiguous outcome = undecided(ORIGIN_ONLY, state(one, "refs/heads/a", "a"), state(two, "refs/heads/b", "b"), state(stale, "refs/heads/s", "s"));
    assertThat(outcome.candidates()).extracting(State::located).containsExactly(one, two);
  }

  @Test
  void aSupersessionOnlyOneOfManyHoldersProvesIsFoundAndOneTheOthersContradictIsNot() {
    // Ten refs hold the old state; only one forked from where the material was still old.
    Located old = material("old", null, null);
    Located changed = material("new", null, null);
    List<String> holders = new ArrayList<>();
    for (int i = 0; i < 10; i++) {
      holders.add("refs/heads/h" + i);
      holders.add("c" + i);
    }
    fork("c9", "n", old);
    Resolved outcome = resolve(ORIGIN_ONLY, state(old, holders.toArray(String[]::new)), state(changed, "refs/heads/m", "n"));
    assertThat(outcome.selection()).isEqualTo(Selection.SUPERSEDES);
    assertThat(outcome.current().located()).isEqualTo(changed);

    // Another holder of the old state has the changed one in its past: the two say opposite things.
    past("c3", "old", "new");
    assertThat(undecided(ORIGIN_ONLY, state(old, holders.toArray(String[]::new)), state(changed, "refs/heads/m", "n")).candidates()).hasSize(2);
  }

  @Test
  void aPairWithMoreWitnessesThanTheBudgetIsNotDecidedFromSomeOfThem() {
    String[] many = new String[400];
    String[] more = new String[400];
    for (int i = 0; i < 200; i++) {
      many[2 * i] = "refs/heads/a" + i;
      many[2 * i + 1] = "a" + i;
      more[2 * i] = "refs/heads/b" + i;
      more[2 * i + 1] = "b" + i;
    }
    Located one = material("one", null, null);
    fork("a0", "b0", one); // the first witnesses alone would settle it
    Ambiguous outcome = undecided(ORIGIN_ONLY, state(one, many), state(material("two", null, null), more));
    assertThat(outcome.candidates()).hasSize(2);
    assertThat(mergeBasesAsked.get()).isLessThanOrEqualTo(CurrentResolver.MERGE_BASE_BUDGET);
    assertThat(historiesAsked.get()).isLessThanOrEqualTo(CurrentResolver.HISTORY_BUDGET);
  }
}
