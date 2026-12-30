package org.openkitty.custody.store;

import java.nio.file.Path;
import java.util.Collection;
import java.util.List;
import java.util.Optional;

/**
 * The store that holds the authored material (D4). Object ids are lower-case hex. Everything is read from the object
 * database and the refs; nothing depends on what a working tree has checked out, and nothing is written.
 */
public interface MaterialStore extends AutoCloseable {

  /** The tip of every local branch and remote-tracking branch, read now. Symbolic refs are left out. */
  List<RefTip> tips();

  /** The commit, or empty when the id names no commit of the store. */
  Optional<CommitInfo> commit(String commitId);

  /** The entry at a path below a tree, or empty. */
  Optional<Entry> entry(String treeId, String path);

  /** The direct children of a tree. */
  List<Entry> children(String treeId);

  /** Every entry below a tree that is not itself a tree; each name is the path relative to the tree. */
  List<Entry> leaves(String treeId);

  long blobSize(String blobId);

  byte[] blob(String blobId);

  /** A merge base of two commits, or empty when their histories are unrelated. */
  Optional<String> mergeBase(String commitA, String commitB);

  boolean reachableFromAny(String commitId, Collection<String> tipCommits);

  /** The commits that changed the path, newest first, in the history of {@code tipCommit}; those older than {@code after} when it is given. */
  List<String> history(String tipCommit, String path, String after, int limit);

  /** The working trees of the store, with what each has checked out. */
  List<WorkingPlace> workingPlaces();

  @Override
  void close();

  record RefTip(String ref, String commit) {}

  enum EntryKind {
    FILE,
    TREE,
    SYMLINK,
    GITLINK
  }

  record Entry(String name, EntryKind kind, String id) {}

  record CommitInfo(String id, String treeId, List<String> parents, long committedAtEpochSecond, long authoredAtEpochSecond, String author, String summary) {}

  /** {@code branch} is null when the head is detached; {@code head} is null when nothing is checked out. */
  record WorkingPlace(Path root, String branch, String head) {}

  /** The store names an object and cannot supply it: a partial clone, a damaged object. */
  final class MaterialMissing extends RuntimeException {
    private static final long serialVersionUID = 1L;

    public MaterialMissing(String message, Throwable cause) {
      super(message, cause);
    }
  }

  /** The store cannot be read at all. */
  final class StoreUnavailable extends RuntimeException {
    private static final long serialVersionUID = 1L;

    public StoreUnavailable(String message, Throwable cause) {
      super(message, cause);
    }
  }
}
