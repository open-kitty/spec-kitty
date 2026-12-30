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
 * Which state of an undertaking is current (D9). Holders with the same material are one state. In order:
 *
 * <ol>
 *   <li>one state: it is current ({@code only});
 *   <li>the states held by the branch their own record names as the target ({@code recorded-branch});
 *   <li>else the states held by the branch their own record names as the undertaking's own ({@code recorded-branch});
 *   <li>else the states held by the repository's default branch ({@code default-branch});
 *   <li>else, over all states, the one that no other supersedes ({@code supersedes});
 *   <li>else the source is ambiguous.
 * </ol>
 *
 * <p>A named branch exists locally and as remote-tracking branches, which may differ. When the refs of one step hold
 * more than one state, the supersession rule decides among those states only; if it leaves one, that is current with
 * the step's selection, and if not the source is ambiguous between them. A later step never overrules an earlier one.
 *
 * <p>A state is <em>superseded</em> when the material at the merge base of one of its holders and another state's holder
 * equals it: its branch did not change the material since the fork, and the other did.
 */
public final class CurrentResolver {

  /**
   * The most merge bases one resolution asks for. Holders of two states are tried as witnesses by distinct tip commit
   * until a pair proves a supersession or all are tried; the budget bounds the cost when two states are each held by
   * hundreds of refs.
   */
  static final int MERGE_BASE_BUDGET = 64;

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

  /** Which holders of a state make it qualify for a step: the refs the step is about. */
  @FunctionalInterface
  private interface Step {
    boolean names(State state, RefTip holder);
  }

  private static final Step ALL = (state, holder) -> true;

  /**
   * @param defaultBranchRefs the full names of the refs that are the repository's default branch; empty when none is known
   */
  public static Outcome resolve(List<State> states, Collection<String> defaultBranchRefs, ForkPoint forkPoint) {
    if (states.size() == 1) {
      return chosen(states.get(0), Selection.ONLY, defaultBranchRefs);
    }
    List<Step> steps =
        List.of(
            (state, holder) -> isBranch(holder.ref(), state.located().record().recordedTarget()),
            (state, holder) -> isBranch(holder.ref(), state.located().record().recordedBranch()),
            (state, holder) -> defaultBranchRefs.contains(holder.ref()));
    for (int i = 0; i < steps.size(); i++) {
      Step step = steps.get(i);
      List<State> qualifying = states.stream().filter(state -> state.holders().stream().anyMatch(holder -> step.names(state, holder))).toList();
      if (!qualifying.isEmpty()) {
        return among(qualifying, step, i < 2 ? Selection.RECORDED_BRANCH : Selection.DEFAULT_BRANCH, defaultBranchRefs, forkPoint);
      }
    }
    return among(states, ALL, Selection.SUPERSEDES, defaultBranchRefs, forkPoint);
  }

  /** The one state of these that the others do not supersede, with the step's selection; else ambiguous between those left. */
  private static Outcome among(List<State> states, Step step, Selection selection, Collection<String> defaultBranchRefs, ForkPoint forkPoint) {
    if (states.size() == 1) {
      return chosen(states.get(0), selection, defaultBranchRefs);
    }
    Set<State> superseded = superseded(states, step, forkPoint);
    List<State> remaining = states.stream().filter(state -> !superseded.contains(state)).toList();
    if (remaining.size() == 1) {
      return chosen(remaining.get(0), selection, defaultBranchRefs);
    }
    // Every state superseded by another is a contradiction in the history (a revert); none is ruled out then.
    return new Ambiguous(remaining.isEmpty() ? states : remaining);
  }

  /**
   * The states another state supersedes. Each pair of states is decided by the merge bases of their holders' tips: the
   * material at a merge base that equals one of the two shows that one unchanged since the fork. The budget is shared
   * evenly between the pairs, so the order in which states are listed cannot starve one of them.
   */
  private static Set<State> superseded(List<State> states, Step step, ForkPoint forkPoint) {
    Set<State> superseded = Collections.newSetFromMap(new IdentityHashMap<>());
    int pairs = states.size() * (states.size() - 1) / 2;
    int perPair = Math.max(1, MERGE_BASE_BUDGET / pairs);
    for (int i = 0; i < states.size(); i++) {
      for (int j = i + 1; j < states.size(); j++) {
        State one = states.get(i);
        State other = states.get(j);
        int left = perPair;
        decided:
        for (String mine : tips(one, step)) {
          for (String theirs : tips(other, step)) {
            if (left-- <= 0) {
              break decided;
            }
            Optional<Located> atFork = forkPoint.materialAt(mine, theirs);
            if (atFork.filter(one.located()::equals).isPresent()) {
              superseded.add(one);
              break decided;
            }
            if (atFork.filter(other.located()::equals).isPresent()) {
              superseded.add(other);
              break decided;
            }
          }
        }
      }
    }
    return superseded;
  }

  /**
   * The distinct tip commits of a state's holders: those of the refs the step names first, each group by commit id. No
   * other property of a ref's name orders them.
   */
  private static Collection<String> tips(State state, Step step) {
    Set<String> named = new TreeSet<>();
    Set<String> others = new TreeSet<>();
    state.holders().forEach(holder -> (step.names(state, holder) ? named : others).add(holder.commit()));
    Set<String> ordered = new LinkedHashSet<>(named);
    ordered.addAll(others);
    return ordered;
  }

  private static Outcome chosen(State state, Selection selection, Collection<String> defaultBranchRefs) {
    return new Resolved(state, selection, reported(state, defaultBranchRefs));
  }

  /**
   * The ref an answer names when several hold the current state: the recorded target, the recorded branch of the
   * undertaking, the default branch, then a local branch before a remote-tracking one, by name. The material is the same
   * on each; this only decides which name, and whose history, a consumer is shown.
   */
  private static RefTip reported(State state, Collection<String> defaultBranchRefs) {
    return named(state, state.located().record().recordedTarget())
        .or(() -> named(state, state.located().record().recordedBranch()))
        .or(() -> state.holders().stream().filter(holder -> defaultBranchRefs.contains(holder.ref())).findFirst())
        .orElse(state.holders().get(0));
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
