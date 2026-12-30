package org.openkitty.custody.domain;

import java.util.Collection;
import java.util.Collections;
import java.util.Comparator;
import java.util.IdentityHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Objects;
import java.util.Optional;
import java.util.Set;
import java.util.TreeSet;
import org.openkitty.custody.domain.Model.Selection;

/**
 * Which state of an undertaking is current (D9). Holders with the same material are one state.
 *
 * <ol>
 *   <li>One state: it is current ({@code only}).
 *   <li>The <em>declared line</em> is the refs that hold the undertaking and are the default branch, the target branch
 *       the record of the state they hold names, or the Mission branch that record names; each as a local branch and as
 *       remote-tracking branches.
 *   <li>Among the states the declared line holds, every state another of them supersedes is dropped. One left: it is
 *       current, {@code default-branch} when the default branch holds it and {@code recorded-branch} otherwise. More than
 *       one left: the source is ambiguous between those. There is no further tie-break: a refusal is preferred over a
 *       plausible guess.
 *   <li>No declared line: the same among all states; one left is current ({@code supersedes}), otherwise ambiguous.
 * </ol>
 *
 * <p>State A is <em>superseded</em> by state B when either holds:
 *
 * <ul>
 *   <li>the material at the merge base of a holder of A and a holder of B equals A: A's branch did not change the
 *       material since the fork, and B's did;
 *   <li>A's exact state appears in the history of the material on a holder of B: B's branch once held what A holds and
 *       moved on. This is what a squash or rebase landing leaves, where no merge base orders the two.
 * </ul>
 *
 * <p>When every state is superseded by another (a revert), none is ruled out.
 */
public final class CurrentResolver {

  /**
   * The most merge bases one resolution asks for. Holders of two states are tried as witnesses by distinct tip commit
   * until a pair proves a supersession or all are tried; the budget bounds the cost when two states are each held by
   * hundreds of refs.
   */
  static final int MERGE_BASE_BUDGET = 64;

  /** The most histories of the material one resolution asks for; each is itself bounded by the one who walks it. */
  static final int HISTORY_BUDGET = 16;

  private static final String HEADS = "refs/heads/";
  private static final String REMOTES = "refs/remotes/";

  /** Local branches before remote-tracking branches, then by name. */
  public static final Comparator<RefTip> PREFERENCE =
      Comparator.comparing((RefTip tip) -> !tip.ref().startsWith(HEADS)).thenComparing(RefTip::ref);

  private CurrentResolver() {}

  /** One state and the refs that hold it, in {@link #PREFERENCE} order. */
  public record State(Located located, List<RefTip> holders) {
    public State {
      Objects.requireNonNull(located, "located");
      holders = List.copyOf(holders);
    }
  }

  /** What the rule found: one current state, or the states it could not choose between. */
  public sealed interface Outcome permits Resolved, Ambiguous {}

  /** The current state, the rule that selected it and the ref an answer names for it. */
  public record Resolved(State current, Selection selection, RefTip ref) implements Outcome {
    public Resolved {
      Objects.requireNonNull(current, "current");
      Objects.requireNonNull(selection, "selection");
      Objects.requireNonNull(ref, "ref");
    }
  }

  /** The states left when no rule settles it, in the order they were given. */
  public record Ambiguous(List<State> candidates) implements Outcome {
    public Ambiguous {
      candidates = List.copyOf(candidates);
    }
  }

  /** The undertaking's material at the merge base of two commits; empty when they share no history or the base does not hold it. */
  @FunctionalInterface
  public interface ForkPoint {
    Optional<Located> materialAt(String commitA, String commitB);
  }

  /**
   * Whether the history of the material at a commit holds a state: the same directory with the same tree, at that commit
   * or at an earlier one that changed the material. A history too long to walk in full answers for the part walked.
   */
  @FunctionalInterface
  public interface Past {
    boolean held(String tipCommit, Located state);
  }

  /** Which holders of a state the rule is about: the declared line, or every holder when there is none. */
  @FunctionalInterface
  private interface Line {
    boolean has(State state, RefTip holder);
  }

  private static final Line ALL = (state, holder) -> true;

  /**
   * @param defaultBranchRefs the full names of the refs that are the repository's default branch; empty when none is known
   */
  public static Outcome resolve(List<State> states, Collection<String> defaultBranchRefs, ForkPoint forkPoint, Past past) {
    if (states.size() == 1) {
      return new Resolved(states.get(0), Selection.ONLY, reported(states.get(0), defaultBranchRefs));
    }
    Line declared =
        (state, holder) ->
            defaultBranchRefs.contains(holder.ref())
                || isBranch(holder.ref(), state.located().record().recordedTarget())
                || isBranch(holder.ref(), state.located().record().recordedBranch());
    List<State> onTheLine = states.stream().filter(state -> state.holders().stream().anyMatch(holder -> declared.has(state, holder))).toList();
    boolean noLine = onTheLine.isEmpty();
    List<State> candidates = noLine ? states : onTheLine;
    Set<State> superseded = candidates.size() == 1 ? Set.of() : superseded(candidates, noLine ? ALL : declared, forkPoint, past);
    List<State> remaining = candidates.stream().filter(state -> !superseded.contains(state)).toList();
    if (remaining.size() != 1) {
      // Every state superseded by another is a contradiction in the history (a revert); none is ruled out then.
      return new Ambiguous(remaining.isEmpty() ? candidates : remaining);
    }
    State current = remaining.get(0);
    Selection selection = noLine ? Selection.SUPERSEDES : onDefaultBranch(current, defaultBranchRefs).isPresent() ? Selection.DEFAULT_BRANCH : Selection.RECORDED_BRANCH;
    return new Resolved(current, selection, reported(current, defaultBranchRefs));
  }

  /**
   * The states another state supersedes. A pair of states is decided, in this order, by the merge base of their first
   * witnesses, by the history of the material on each one's witnesses, and by the merge bases of their further
   * witnesses. Both budgets are shared evenly between the pairs, so the order in which states are listed cannot starve
   * one of them. A pair that runs out is not decided, which errs towards an ambiguous answer.
   */
  private static Set<State> superseded(List<State> states, Line line, ForkPoint forkPoint, Past past) {
    Set<State> superseded = Collections.newSetFromMap(new IdentityHashMap<>());
    int pairs = states.size() * (states.size() - 1) / 2;
    int mergeBasesPerPair = Math.max(1, MERGE_BASE_BUDGET / pairs);
    int historiesPerDirection = Math.max(1, HISTORY_BUDGET / (2 * pairs));
    for (int i = 0; i < states.size(); i++) {
      for (int j = i + 1; j < states.size(); j++) {
        State one = states.get(i);
        State other = states.get(j);
        List<String> mine = tips(one, line);
        List<String> theirs = tips(other, line);
        // The first witnesses are asked once more below; the store keeps a merge base it has computed.
        Optional<State> unchangedSinceFork = unchangedSinceFork(one, other, mine.subList(0, 1), theirs.subList(0, 1), 1, forkPoint);
        if (unchangedSinceFork.isEmpty()) {
          boolean oneIsPast = inThePastOf(one, theirs, historiesPerDirection, past);
          boolean otherIsPast = inThePastOf(other, mine, historiesPerDirection, past);
          if (oneIsPast) {
            superseded.add(one);
          }
          if (otherIsPast) {
            superseded.add(other);
          }
          if (!oneIsPast && !otherIsPast) {
            unchangedSinceFork = unchangedSinceFork(one, other, mine, theirs, mergeBasesPerPair - 1, forkPoint);
          }
        }
        unchangedSinceFork.ifPresent(superseded::add);
      }
    }
    return superseded;
  }

  /** The one of two states that equals the material at a merge base of their witnesses: it did not change since the fork. */
  private static Optional<State> unchangedSinceFork(State one, State other, List<String> mine, List<String> theirs, int budget, ForkPoint forkPoint) {
    int left = budget;
    for (String myTip : mine) {
      for (String theirTip : theirs) {
        if (left-- <= 0) {
          return Optional.empty();
        }
        Optional<Located> atFork = forkPoint.materialAt(myTip, theirTip);
        if (atFork.filter(one.located()::equals).isPresent()) {
          return Optional.of(one);
        }
        if (atFork.filter(other.located()::equals).isPresent()) {
          return Optional.of(other);
        }
      }
    }
    return Optional.empty();
  }

  /** Whether the history of the material on one of the witnesses holds the state. */
  private static boolean inThePastOf(State state, List<String> witnesses, int budget, Past past) {
    return witnesses.stream().limit(budget).anyMatch(tip -> past.held(tip, state.located()));
  }

  /**
   * The distinct tip commits of a state's holders: those of the refs of the line first, each group by commit id. No
   * other property of a ref's name orders them.
   */
  private static List<String> tips(State state, Line line) {
    Set<String> named = new TreeSet<>();
    Set<String> others = new TreeSet<>();
    state.holders().forEach(holder -> (line.has(state, holder) ? named : others).add(holder.commit()));
    Set<String> ordered = new LinkedHashSet<>(named);
    ordered.addAll(others);
    return List.copyOf(ordered);
  }

  /**
   * The ref an answer names when several hold the current state: the default branch, the recorded target, the recorded
   * branch of the undertaking, then a local branch before a remote-tracking one, by name; within one name, the local
   * branch first. The material is the same on each; this only decides which name, and whose history, a consumer is shown.
   * A candidate of an ambiguous answer is named the same way.
   */
  public static RefTip reported(State state, Collection<String> defaultBranchRefs) {
    return onDefaultBranch(state, defaultBranchRefs)
        .or(() -> named(state, state.located().record().recordedTarget()))
        .or(() -> named(state, state.located().record().recordedBranch()))
        .orElse(state.holders().get(0));
  }

  /** The holder that is the default branch: the local one before a remote-tracking one (the holders are in that order). */
  private static Optional<RefTip> onDefaultBranch(State state, Collection<String> defaultBranchRefs) {
    return state.holders().stream().filter(holder -> defaultBranchRefs.contains(holder.ref())).findFirst();
  }

  /** The holder that is the named branch: the local one before a remote-tracking one (the holders are in that order). */
  private static Optional<RefTip> named(State state, Optional<String> branch) {
    return state.holders().stream().filter(holder -> isBranch(holder.ref(), branch)).findFirst();
  }

  /** Whether the ref is the branch of that name: {@code refs/heads/<name>} or {@code refs/remotes/<remote>/<name>}. */
  private static boolean isBranch(String ref, Optional<String> named) {
    if (named.isEmpty()) {
      return false;
    }
    String branch = named.get();
    if (ref.startsWith(HEADS)) {
      return ref.length() == HEADS.length() + branch.length() && ref.endsWith(branch);
    }
    int remoteEnd = ref.startsWith(REMOTES) ? ref.indexOf('/', REMOTES.length()) : -1;
    return remoteEnd > 0 && ref.substring(remoteEnd + 1).equals(branch);
  }
}
