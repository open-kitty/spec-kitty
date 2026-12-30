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
import java.util.stream.Stream;
import org.openkitty.custody.domain.Model.Selection;

/**
 * Which state of an undertaking is current (D9). Holders with the same material are one state. The rule decides only
 * what every piece of evidence it has agrees on; a contradiction, or a proof it could not complete, leaves the source
 * ambiguous. Its outcome does not depend on the order of commit ids, of ref names or of the states given.
 *
 * <ol>
 *   <li>One state: it is current ({@code only}).
 *   <li>The <em>declared line</em> is the default branch and the target and Mission branches a record names, each as a
 *       local branch and as the default remote's branch; a ref of another remote is never on it. When the default branch
 *       holds the undertaking, the names are read from the default branch's copy of the record only, so a branch cannot
 *       put itself on the line by editing its own record. Otherwise each state's own record names them.
 *   <li>Among the states the declared line holds, every state another of them supersedes is dropped. One left: it is
 *       current, {@code default-branch} when the default branch holds it and {@code recorded-branch} otherwise. More than
 *       one left: the source is ambiguous between those.
 *   <li>No declared line: the same among all states; one left is current ({@code supersedes}), otherwise ambiguous.
 * </ol>
 *
 * <p>A ref whose material is not known (it cannot be read, or holds the identity twice) and that is on the declared line
 * leaves the source ambiguous: what it holds could be current. One the line does not name decides nothing, except that
 * with no line every holder counts, so a doubtful one then leaves the source ambiguous too.
 *
 * <p>State A is <em>superseded</em> by state B when at least one of these says so and neither says that B is superseded
 * by A, over every pair of their witnesses (the commits at which the refs of the line hold them):
 *
 * <ul>
 *   <li>the material at every merge base of a witness of A and a witness of B equals A: A's branch did not change the
 *       material since the fork, and B's did;
 *   <li>A's exact state appears in the history of the material at a witness of B: B's branch once held what A holds and
 *       moved on. This is what a squash or rebase landing leaves, where no merge base orders the two.
 * </ul>
 */
public final class CurrentResolver {

  /** The most pairs of witnesses one resolution compares by their merge bases, shared evenly between the pairs of states. */
  static final int MERGE_BASE_BUDGET = 256;

  /** The most witnesses whose history of the material one resolution asks for, shared evenly between the pairs of states. */
  static final int HISTORY_BUDGET = 64;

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

  /**
   * What the repository says of its branches.
   *
   * @param defaultBranchRefs the full names of the refs that are the default branch; empty when none is known
   * @param defaultRemote the remote whose branches stand for the recorded ones; empty when none can be told
   */
  public record Standing(Collection<String> defaultBranchRefs, Optional<String> defaultRemote) {
    public Standing {
      defaultBranchRefs = List.copyOf(defaultBranchRefs);
      Objects.requireNonNull(defaultRemote, "defaultRemote");
    }

    /** Whether the ref is the branch of that name: {@code refs/heads/<name>} or the default remote's {@code <name>}. */
    boolean isBranch(String ref, String name) {
      return ref.equals(HEADS + name) || defaultRemote.filter(remote -> ref.equals(REMOTES + remote + "/" + name)).isPresent();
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

  /** The states left when the rule does not settle it, in the order they were given. */
  public record Ambiguous(List<State> candidates) implements Outcome {
    public Ambiguous {
      candidates = List.copyOf(candidates);
    }
  }

  /**
   * The undertaking's material at each merge base of two commits: one entry for every merge base, empty where that
   * commit does not hold the undertaking. No entry when the two share no history.
   *
   * <p>Throws {@link EvidenceUnreadable} when the history or a merge base cannot be read.
   */
  @FunctionalInterface
  public interface Forks {
    List<Optional<Located>> materialAt(String commitA, String commitB);
  }

  /**
   * Whether the history of the material at a commit holds a state: the same directory with the same tree, at that commit
   * or at an ancestor of it. Throws {@link EvidenceUnreadable} when that history cannot be read.
   */
  @FunctionalInterface
  public interface Past {
    boolean held(String tipCommit, Located state);
  }

  /** A proof the rule asked for cannot be given. It is not "no": the two states it was about are not decided. */
  public static final class EvidenceUnreadable extends RuntimeException {
    private static final long serialVersionUID = 1L;

    public EvidenceUnreadable(Throwable cause) {
      super("the history cannot be read", cause);
    }
  }

  /** Which holders of a state the rule is about: the declared line, or every holder when there is none. */
  @FunctionalInterface
  private interface Line {
    boolean has(State state, RefTip holder);
  }

  private static final Line ALL = (state, holder) -> true;

  /**
   * @param unreadable the full names of the refs of which nothing is known
   * @param doubtful those that have something of this undertaking, and what it is cannot be told: the identity twice, or a
   *     record in its directory that cannot be understood
   */
  public static Outcome resolve(List<State> states, Collection<String> unreadable, Collection<String> doubtful, Standing standing, Forks forks, Past past) {
    List<UndertakingRecord> naming = namingRecords(states, standing);
    if (Stream.concat(unreadable.stream(), doubtful.stream()).anyMatch(ref -> standing.defaultBranchRefs().contains(ref) || naming.stream().anyMatch(record -> names(record, ref, standing)))) {
      return new Ambiguous(states);
    }
    Line declared = declaredLine(states, standing);
    List<State> onTheLine = states.stream().filter(state -> state.holders().stream().anyMatch(holder -> declared.has(state, holder))).toList();
    boolean noLine = onTheLine.isEmpty();
    if (noLine && !doubtful.isEmpty()) {
      return new Ambiguous(states);
    }
    if (states.size() == 1) {
      return new Resolved(states.get(0), Selection.ONLY, reported(states.get(0), standing));
    }
    List<State> candidates = noLine ? states : onTheLine;
    Set<State> superseded = candidates.size() == 1 ? Set.of() : superseded(candidates, noLine ? ALL : declared, forks, past);
    List<State> remaining = candidates.stream().filter(state -> !superseded.contains(state)).toList();
    if (remaining.size() != 1) {
      // Every state superseded by another is a contradiction in the history; none is ruled out then.
      return new Ambiguous(remaining.isEmpty() ? candidates : remaining);
    }
    State current = remaining.get(0);
    Selection selection = noLine ? Selection.SUPERSEDES : onDefaultBranch(current, standing).isPresent() ? Selection.DEFAULT_BRANCH : Selection.RECORDED_BRANCH;
    return new Resolved(current, selection, reported(current, standing));
  }

  /**
   * The refs of the declared line. When the default branch holds the undertaking, the recorded names are those of its
   * copy of the record (of each copy, when its local and remote branch differ), and they apply to every state. When it
   * does not, each state's own record names the branches that put that state on the line.
   */
  private static Line declaredLine(List<State> states, Standing standing) {
    if (states.stream().noneMatch(state -> onDefaultBranch(state, standing).isPresent())) {
      return (state, holder) -> names(state.located().record(), holder.ref(), standing);
    }
    List<UndertakingRecord> ofDefault = namingRecords(states, standing);
    return (state, holder) -> standing.defaultBranchRefs().contains(holder.ref()) || ofDefault.stream().anyMatch(record -> names(record, holder.ref(), standing));
  }

  /** The copies of the record whose branch names count: those on the default branch, or every state's when it holds none. */
  private static List<UndertakingRecord> namingRecords(List<State> states, Standing standing) {
    List<State> onDefault = states.stream().filter(state -> onDefaultBranch(state, standing).isPresent()).toList();
    return (onDefault.isEmpty() ? states : onDefault).stream().map(state -> state.located().record()).toList();
  }

  /** Whether the record names the ref as its target branch or its Mission branch. */
  private static boolean names(UndertakingRecord record, String ref, Standing standing) {
    return record.recordedTarget().filter(name -> standing.isBranch(ref, name)).isPresent() || record.recordedBranch().filter(name -> standing.isBranch(ref, name)).isPresent();
  }

  /**
   * The states another state supersedes. For a pair of states every pair of their witnesses is asked, by both proofs and
   * in both directions, before anything is concluded: one of the two is superseded only when some evidence says so and
   * none says the opposite. A pair with more witnesses than its share of the budgets is not decided at all, because a
   * conclusion from some of the witnesses could be contradicted by the others; nor is one of which some evidence cannot
   * be read.
   */
  private static Set<State> superseded(List<State> states, Line line, Forks forks, Past past) {
    Set<State> superseded = Collections.newSetFromMap(new IdentityHashMap<>());
    int pairs = states.size() * (states.size() - 1) / 2;
    int witnessPairs = Math.max(1, MERGE_BASE_BUDGET / pairs);
    int witnessesPerState = Math.max(1, HISTORY_BUDGET / (2 * pairs));
    for (int i = 0; i < states.size(); i++) {
      for (int j = i + 1; j < states.size(); j++) {
        State one = states.get(i);
        State other = states.get(j);
        Set<String> mine = witnesses(one, line);
        Set<String> theirs = witnesses(other, line);
        if ((long) mine.size() * theirs.size() > witnessPairs || mine.size() > witnessesPerState || theirs.size() > witnessesPerState) {
          continue;
        }
        boolean oneIsEarlier = false;
        boolean otherIsEarlier = false;
        try {
          for (String myTip : mine) {
            for (String theirTip : theirs) {
              List<Optional<Located>> atForks = forks.materialAt(myTip, theirTip);
              oneIsEarlier |= allAre(atForks, one.located());
              otherIsEarlier |= allAre(atForks, other.located());
            }
          }
          for (String theirTip : theirs) {
            oneIsEarlier |= past.held(theirTip, one.located());
          }
          for (String myTip : mine) {
            otherIsEarlier |= past.held(myTip, other.located());
          }
        } catch (EvidenceUnreadable unknown) {
          continue; // what could not be read might say the opposite of what was
        }
        if (oneIsEarlier && !otherIsEarlier) {
          superseded.add(one);
        }
        if (otherIsEarlier && !oneIsEarlier) {
          superseded.add(other);
        }
      }
    }
    return superseded;
  }

  /** Whether there is a merge base and the material at every one of them is this state. */
  private static boolean allAre(List<Optional<Located>> atForks, Located state) {
    return !atForks.isEmpty() && atForks.stream().allMatch(atFork -> atFork.filter(state::equals).isPresent());
  }

  /** The distinct commits at which the refs of the line hold the state. Their order decides nothing. */
  private static Set<String> witnesses(State state, Line line) {
    Set<String> tips = new TreeSet<>();
    state.holders().stream().filter(holder -> line.has(state, holder)).forEach(holder -> tips.add(holder.commit()));
    return new LinkedHashSet<>(tips);
  }

  /**
   * The ref an answer names when several hold a state: the default branch, the recorded target, the recorded branch of
   * the undertaking, then a local branch before a remote-tracking one, by name; within one name, the local branch
   * first. The material is the same on each; this only decides which name, and whose history, a consumer is shown. A
   * candidate of an ambiguous answer is named the same way.
   */
  public static RefTip reported(State state, Standing standing) {
    UndertakingRecord record = state.located().record();
    return onDefaultBranch(state, standing)
        .or(() -> record.recordedTarget().flatMap(name -> named(state, name, standing)))
        .or(() -> record.recordedBranch().flatMap(name -> named(state, name, standing)))
        .orElse(state.holders().get(0));
  }

  /** The holder that is the default branch: the local one before a remote-tracking one (the holders are in that order). */
  private static Optional<RefTip> onDefaultBranch(State state, Standing standing) {
    return state.holders().stream().filter(holder -> standing.defaultBranchRefs().contains(holder.ref())).findFirst();
  }

  /** The holder that is the named branch: the local one before the default remote's. */
  private static Optional<RefTip> named(State state, String branch, Standing standing) {
    return state.holders().stream().filter(holder -> standing.isBranch(holder.ref(), branch)).findFirst();
  }
}
