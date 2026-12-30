package org.openkitty.custody;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import org.openkitty.custody.Arrangement.Located;
import org.openkitty.custody.Model.Selection;
import org.openkitty.custody.store.MaterialStore.RefTip;

/**
 * Which state of an undertaking is current (D9). Holders with the same material are one state. One state is current; of
 * several, a state is superseded when the material at the merge base of one of its holders and another state's holder
 * equals it (its branch did not change the material since the fork; the other did); if one state remains it is current;
 * otherwise the state held by the branch its own record names is; otherwise the source is ambiguous.
 */
public final class CurrentResolver {

  /**
   * How many holders of a state (with distinct tips) are tried as witnesses against another state. Holders of one state
   * hold the same material, so a few witnesses decide almost every case; trying every pair of several hundred refs would
   * cost tens of thousands of merge bases.
   */
  static final int WITNESSES = 4;

  private static final String HEADS = "refs/heads/";
  private static final String REMOTES = "refs/remotes/";

  /** Local branches before remote-tracking branches, then by name. */
  public static final Comparator<RefTip> PREFERENCE =
      Comparator.comparing((RefTip tip) -> !tip.ref().startsWith(HEADS)).thenComparing(RefTip::ref);

  private CurrentResolver() {}

  /** One state and the refs that hold it, in {@link #PREFERENCE} order. */
  public record State(Located located, List<RefTip> holders) {}

  /** {@code current}, {@code selection} and {@code ref} are null exactly when the source is ambiguous; {@code candidates} then lists the states left. */
  public record Outcome(State current, Selection selection, RefTip ref, List<State> candidates) {

    public boolean resolved() {
      return current != null;
    }
  }

  /** The undertaking's material at the merge base of two commits; empty when they share no history or the base does not hold it. */
  @FunctionalInterface
  public interface ForkPoint {
    Optional<Located> materialAt(String commitA, String commitB);
  }

  public static Outcome resolve(List<State> states, ForkPoint forkPoint) {
    if (states.size() == 1) {
      return chosen(states.get(0), Selection.ONLY, reported(states.get(0)));
    }
    List<State> remaining = states.stream().filter(state -> !superseded(state, states, forkPoint)).toList();
    if (remaining.size() == 1) {
      return chosen(remaining.get(0), Selection.SUPERSEDES, reported(remaining.get(0)));
    }
    // Every state superseded by another is a contradiction in the history (a revert); none is ruled out then.
    List<State> contenders = remaining.isEmpty() ? states : remaining;
    for (boolean target : new boolean[] {false, true}) {
      Optional<Outcome> recorded = byRecordedBranch(contenders, target);
      if (recorded.isPresent()) {
        return recorded.get();
      }
    }
    return new Outcome(null, null, null, contenders);
  }

  private static Outcome chosen(State state, Selection selection, RefTip ref) {
    return new Outcome(state, selection, ref, List.of());
  }

  /**
   * The ref an answer names when several hold the current state: the branch the undertaking's own record names (its
   * Mission branch, then its target branch; local before remote-tracking), else the first in {@link #PREFERENCE} order.
   * The material is the same on each; this only decides which name, and whose history, a consumer is shown.
   */
  private static RefTip reported(State state) {
    for (String branch : new String[] {state.located().record().recordedBranch(), state.located().record().recordedTarget()}) {
      if (branch == null) {
        continue;
      }
      for (boolean remote : new boolean[] {false, true}) {
        Optional<RefTip> named =
            state.holders().stream()
                .filter(holder -> remote ? remoteTracking(holder.ref(), branch) : holder.ref().equals(HEADS + branch))
                .findFirst();
        if (named.isPresent()) {
          return named.get();
        }
      }
    }
    return state.holders().get(0);
  }

  private static boolean superseded(State state, List<State> all, ForkPoint forkPoint) {
    List<String> own = witnesses(state);
    for (State other : all) {
      if (other == state) {
        continue;
      }
      for (String theirs : witnesses(other)) {
        for (String mine : own) {
          if (forkPoint.materialAt(mine, theirs).filter(state.located()::equals).isPresent()) {
            return true;
          }
        }
      }
    }
    return false;
  }

  private static List<String> witnesses(State state) {
    Set<String> commits = new LinkedHashSet<>();
    for (RefTip holder : state.holders()) {
      commits.add(holder.commit());
      if (commits.size() == WITNESSES) {
        break;
      }
    }
    return new ArrayList<>(commits);
  }

  /** The one state held by the branch its own record names: a local branch of that name, else a remote-tracking one. */
  private static Optional<Outcome> byRecordedBranch(List<State> contenders, boolean target) {
    for (boolean remote : new boolean[] {false, true}) {
      List<Outcome> matches = new ArrayList<>();
      for (State state : contenders) {
        String branch = target ? state.located().record().recordedTarget() : state.located().record().recordedBranch();
        if (branch == null) {
          continue;
        }
        state.holders().stream()
            .filter(holder -> remote ? remoteTracking(holder.ref(), branch) : holder.ref().equals(HEADS + branch))
            .findFirst()
            .ifPresent(holder -> matches.add(chosen(state, Selection.RECORDED_BRANCH, holder)));
      }
      if (matches.size() == 1) {
        return Optional.of(matches.get(0));
      }
      if (matches.size() > 1) {
        return Optional.empty();
      }
    }
    return Optional.empty();
  }

  private static boolean remoteTracking(String ref, String branch) {
    if (!ref.startsWith(REMOTES)) {
      return false;
    }
    int remoteEnd = ref.indexOf('/', REMOTES.length());
    return remoteEnd > 0 && ref.substring(remoteEnd + 1).equals(branch);
  }
}
