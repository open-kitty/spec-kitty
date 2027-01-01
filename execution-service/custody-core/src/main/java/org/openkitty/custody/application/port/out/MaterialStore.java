package org.openkitty.custody.application.port.out;

import java.nio.file.Path;
import java.util.Collection;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import org.openkitty.custody.domain.RefTip;

/**
 * The store that holds the authored material (D4). Object ids are lower-case hex. Everything is read from the object
 * database and the refs; nothing depends on what a working tree has checked out, and nothing is written through this
 * port. Writing is {@link MaterialWriter}'s, a port of its own that a service started without writes fills with a refusal.
 */
public interface MaterialStore extends AutoCloseable {

  /** The refs, read now. */
  Refs refs();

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

  /**
   * Every merge base of two commits: the common ancestors that are no ancestor of another common ancestor. Empty when
   * their histories are unrelated.
   */
  List<String> mergeBases(String commitA, String commitB);

  /**
   * Whether the commit is one of the tips or an ancestor of one. {@link MaterialMissing} when it is not found and part of
   * the history cannot be read.
   */
  boolean reachableFromAny(String commitId, Collection<String> tipCommits);

  /**
   * The commits that changed the path, newest first, in the history of {@code tipCommit}; those older than {@code after}
   * when it is given. Empty when {@code after} is given and is not one of those commits.
   */
  Optional<List<String>> history(String tipCommit, String path, Optional<String> after, int limit);

  /**
   * Whether the directory at {@code path} had the tree {@code treeId} at {@code tipCommit} or at an ancestor of it. A
   * store may remember a bounded number of the trees a directory had; a tree beyond its bound is answered as not held.
   */
  boolean heldInHistory(String tipCommit, String path, String treeId);

  /** The working trees of the store, with what each has checked out. */
  List<WorkingPlace> workingPlaces();

  @Override
  void close();


  /**
   * The tip of every local branch and remote-tracking branch (a branch that is a symbolic ref has the tip of the branch it
   * names; a remote's {@code HEAD} is left out), and what the repository says of them.
   *
   * @param defaultRemote the remote whose branches stand for a branch named in a record: the one remote whose
   *     {@code HEAD} names its default branch, or the only remote there is. Empty when there is no remote, or several and
   *     not exactly one of them has a {@code HEAD}.
   * @param defaultBranchRefs the full names of the refs that are the default branch: the branch the default remote's
   *     {@code HEAD} names, as its remote-tracking ref and as the local branch of that name; for a bare repository, the
   *     branch its own {@code HEAD} names. Empty when none is known. A name here need not have a tip.
   * @param remoteHeadsAreThere whether every remote's {@code HEAD} names a branch that is there; true when none has one.
   * @param unreadable the full names of the refs that are named and have no commit that can be told: a default branch that
   *     is gone, a symbolic ref to nothing, a damaged ref. In order of name.
   * @param aliases the local branches that are a symbolic ref, another name for a branch: by full name, the full name of the
   *     branch each stands for in the end.
   * @param historyExtent what bounds the history the store can read, as an opaque token: it changes when a shallow
   *     repository is deepened. Anything derived from walking history belongs to one extent.
   */
  record Refs(List<RefTip> tips, List<String> defaultBranchRefs, Optional<String> defaultRemote, boolean remoteHeadsAreThere, List<String> unreadable, Map<String, String> aliases, String historyExtent) {}

  enum EntryKind {
    FILE,
    TREE,
    SYMLINK,
    GITLINK
  }

  record Entry(String name, EntryKind kind, String id) {}

  /** {@code authoredAtEpochSecond} and {@code author} are empty when the commit names no author. */
  record CommitInfo(String id, String treeId, List<String> parents, long committedAtEpochSecond, Optional<Long> authoredAtEpochSecond, Optional<String> author, String summary) {}

  /** {@code branch} is empty when the head is detached; {@code head} is empty when nothing is checked out. */
  record WorkingPlace(Path root, Optional<String> branch, Optional<String> head) {}

  /** The store names an object and cannot supply it: a partial clone, a damaged object, a tree with too many entries to read. */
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
