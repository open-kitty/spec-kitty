package org.openkitty.custody.application.port.out;

import java.nio.file.Path;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;
import org.openkitty.custody.domain.CustodyException;
import org.openkitty.custody.domain.CustodyException.Code;

/**
 * The one way material is written to the store: one new commit on a local branch, by compare-and-swap on the branch's tip.
 * The store stays the only store (D4) and the revision is the commit (D8). A service started without writes fills this port
 * with {@link #DISABLED}: no adapter that can write is constructed.
 */
public interface MaterialWriter {

  /** The port of a service started without writes: it refuses, and touches nothing. */
  MaterialWriter DISABLED =
      new MaterialWriter() {
        @Override
        public boolean enabled() {
          return false;
        }

        @Override
        public Written record(Write write, Gate gate) {
          throw disabled();
        }
      };

  /** The refusal of a service that was not started with writes. */
  static CustodyException disabled() {
    return CustodyException.of(Code.WRITES_DISABLED, "this service was started without writes; it records nothing");
  }

  /** Whether anything can be written at all. */
  default boolean enabled() {
    return true;
  }

  /**
   * Records the commit and moves the branch to it, or refuses with {@link Refused} and changes nothing a reader can see.
   * In this order: the branch's tip is read again and must be {@code expectedTip}; the objects are written; the index of
   * every working place that has the branch checked out is locked; the branch is moved by compare-and-swap; the gate brings
   * the working files along; those indexes are brought to the new commit for the written paths, and with that given back.
   * Once the branch has moved the commit exists, and a failure after that is told in {@link Written}, never thrown.
   *
   * <p>{@code gate.beforeMove} is asked once, with those indexes locked and before the branch moves, and is told each such working
   * place with what its index would hold for each written path. What it throws refuses the write: the locks are released,
   * the branch has not moved, and the exception is passed on as it is. {@code gate.moved} is told the same places once, after
   * the branch moved and with the indexes still locked: nobody else can commit in those places until it returns. What it
   * throws changes nothing.
   */
  Written record(Write write, Gate gate);

  /** The caller's part of a write, done with every index that will be written held: the last say, and the working files. */
  interface Gate {
    void beforeMove(List<Place> places);

    void moved(List<Place> places);
  }

  /**
   * @param ref the full name of a local branch
   * @param expectedTip the commit the branch must be at; it becomes the new commit's only parent
   * @param message the whole commit message
   * @param paths the files to set, each by its path from the root of the tree; at least one, and together they change the tree
   */
  record Write(String ref, String expectedTip, String message, String authorName, String authorEmail, List<PathWrite> paths) {
    public Write {
      Objects.requireNonNull(ref, "ref");
      Objects.requireNonNull(expectedTip, "expectedTip");
      Objects.requireNonNull(message, "message");
      Objects.requireNonNull(authorName, "authorName");
      Objects.requireNonNull(authorEmail, "authorEmail");
      paths = List.copyOf(paths);
    }
  }

  /**
   * One file's whole new content.
   *
   * @param publishedFrom the root of the working place whose own file this content is, when it is one: what that place's
   *     index holds for the path is then an older state of the same work and takes the new content, whatever it is
   */
  record PathWrite(String path, byte[] bytes, Optional<Path> publishedFrom) {
    public PathWrite {
      Objects.requireNonNull(path, "path");
      Objects.requireNonNull(bytes, "bytes");
      Objects.requireNonNull(publishedFrom, "publishedFrom");
    }
  }

  /** The commit that now is the branch's tip, and the working places that have the branch checked out, with what became of their indexes. */
  record Written(String commit, long committedAtEpochSecond, List<Place> places) {
    public Written {
      Objects.requireNonNull(commit, "commit");
      places = List.copyOf(places);
    }
  }

  /** A working place that has the written branch checked out, and for each written path what its index holds now. */
  record Place(Path root, Map<String, Staged> paths) {
    public Place {
      Objects.requireNonNull(root, "root");
      paths = Map.copyOf(paths);
    }
  }

  /** What a working place's index holds for a written path after the write. */
  enum Staged {
    /**
     * The new content: the entry was as the previous commit had it, or already held it, or the content was published from
     * this place. The working file may follow.
     */
    NEW_CONTENT,
    /** The new content, and the place does not have the file checked out (skip-worktree). */
    NEW_CONTENT_NOT_CHECKED_OUT,
    /** Something else, staged before the write, and left as it was: it is a staged change against the new commit. */
    OTHER_LEFT,
    /** The place has no index: nothing is checked out there. */
    NO_INDEX,
    /** The branch moved and this index could not be written; it still holds what it held. */
    NOT_WRITTEN
  }

  /** Why nothing was written. */
  enum Why {
    /** The branch is not at the expected commit; {@link Refused#currentTip()} says where it is. */
    TIP_MOVED,
    /** The branch is at the expected commit and could not be locked or written, or the store took no object: nothing moved. */
    STORE_BUSY,
    /** The name is no branch that can be moved: it is gone, or it is another name for a branch. */
    NOT_A_BRANCH,
    /**
     * Someone else holds the index lock of a working place, of any one: it may be a switch to the branch. Or a merge, a
     * cherry-pick, a revert or a bisect is under way in one that has the branch checked out, or a rebase of the branch in
     * any.
     */
    PLACE_BUSY,
    /** A working place that has the branch checked out has an index that cannot be read or locked at all; waiting does not change that. */
    INDEX_UNREADABLE,
    /** A new name is one a file system or Git would confuse with something else. */
    NAME_UNSAFE,
    /** A path leads through, or onto, something that is no regular file of the tree. */
    NOT_A_FILE
  }

  /** The write was refused and nothing a reader can see has changed. */
  final class Refused extends RuntimeException {
    private static final long serialVersionUID = 1L;

    private final Why why;
    private final String currentTip;

    public Refused(Why why, String currentTip) {
      super(why.name());
      this.why = Objects.requireNonNull(why, "why");
      this.currentTip = currentTip;
    }

    public Why why() {
      return why;
    }

    /** Where the branch is now, for {@link Why#TIP_MOVED}; empty when it is gone. */
    public Optional<String> currentTip() {
      return Optional.ofNullable(currentTip);
    }
  }
}
