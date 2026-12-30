package org.openkitty.custody.store;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collection;
import java.util.List;
import java.util.Optional;
import java.util.stream.Stream;
import org.eclipse.jgit.errors.IncorrectObjectTypeException;
import org.eclipse.jgit.errors.MissingObjectException;
import org.eclipse.jgit.lib.Constants;
import org.eclipse.jgit.lib.FileMode;
import org.eclipse.jgit.lib.ObjectId;
import org.eclipse.jgit.lib.ObjectLoader;
import org.eclipse.jgit.lib.ObjectReader;
import org.eclipse.jgit.lib.Ref;
import org.eclipse.jgit.lib.Repository;
import org.eclipse.jgit.revwalk.RevCommit;
import org.eclipse.jgit.revwalk.RevWalk;
import org.eclipse.jgit.revwalk.filter.RevFilter;
import org.eclipse.jgit.storage.file.FileRepositoryBuilder;
import org.eclipse.jgit.treewalk.TreeWalk;
import org.eclipse.jgit.treewalk.filter.AndTreeFilter;
import org.eclipse.jgit.treewalk.filter.PathFilter;
import org.eclipse.jgit.treewalk.filter.TreeFilter;
import org.eclipse.jgit.util.FS;
import org.openkitty.custody.Lru;

/**
 * Git as the material store, read with JGit from the repository's common git directory. It needs no checkout and no
 * {@code git} binary, works on a bare repository, and writes nothing: no file, no ref, no lock, no object.
 */
public final class JGitMaterialStore implements MaterialStore {

  private static final String HEADS = "refs/heads/";
  private static final String REMOTES = "refs/remotes/";

  private final Repository repository;
  private final Path gitDir;
  private final Path mainWorkingTree;
  private final Lru<String, Optional<String>> mergeBases = new Lru<>(50_000);
  private final Lru<String, List<String>> histories = new Lru<>(2_000);

  private JGitMaterialStore(Repository repository, Path gitDir, Path mainWorkingTree) {
    this.repository = repository;
    this.gitDir = gitDir;
    this.mainWorkingTree = mainWorkingTree;
  }

  /** The root is refused: it is no repository, or it is a linked working tree. The message carries no path. */
  public static final class RootRefused extends Exception {
    private static final long serialVersionUID = 1L;

    RootRefused(String message) {
      super(message);
    }
  }

  /** Opens the repository a root names: its main working tree, or a bare repository. */
  public static JGitMaterialStore open(Path root) throws RootRefused {
    try {
      Path real = root.toRealPath();
      Path dotGit = real.resolve(Constants.DOT_GIT);
      Path gitDir;
      Path workingTree = real;
      if (Files.isDirectory(dotGit)) {
        gitDir = dotGit;
      } else if (Files.isRegularFile(dotGit)) {
        gitDir = pointer(dotGit, real);
        if (Files.exists(gitDir.resolve("commondir"))) {
          throw new RootRefused("the root is a linked working tree; name the repository's main working tree");
        }
      } else if (Files.isRegularFile(real.resolve(Constants.HEAD)) && Files.isDirectory(real.resolve("objects")) && Files.isDirectory(real.resolve("refs"))) {
        gitDir = real;
        workingTree = null;
      } else {
        throw new RootRefused("the root is no Git repository");
      }
      neverProbe(gitDir);
      Repository repository = new FileRepositoryBuilder().setGitDir(gitDir.toFile()).setMustExist(true).build();
      // In memory only (never saved): read the commit-graph file when the repository has one.
      repository.getConfig().setBoolean("core", null, "commitGraph", true);
      return new JGitMaterialStore(repository, gitDir.toRealPath(), workingTree);
    } catch (IOException e) {
      throw new RootRefused("the root cannot be opened as a Git repository (" + e.getClass().getSimpleName() + ")");
    }
  }

  private static Path pointer(Path file, Path base) throws IOException {
    String text = Files.readString(file, StandardCharsets.UTF_8).trim();
    if (!text.startsWith("gitdir:")) {
      throw new IOException("not a gitdir pointer");
    }
    return base.resolve(text.substring("gitdir:".length()).trim()).normalize();
  }

  /**
   * JGit measures a file system's timestamp resolution by creating a probe file in the directory it reads, here the
   * repository, and saves the result in the user's JGit configuration. This service writes nothing to the repository, so
   * the measurement is answered up front with JGit's own conservative fallback. The field is private to JGit; when a later
   * JGit renames it this does nothing, and LAUNCH.md's "writes nothing" then needs another route.
   */
  @SuppressWarnings("unchecked")
  private static void neverProbe(Path gitDir) {
    try {
      java.lang.reflect.Field cache = FS.FileStoreAttributes.class.getDeclaredField("attributeCache");
      cache.setAccessible(true);
      ((java.util.Map<java.nio.file.FileStore, FS.FileStoreAttributes>) cache.get(null))
          .putIfAbsent(Files.getFileStore(gitDir), FS.FileStoreAttributes.FALLBACK_FILESTORE_ATTRIBUTES);
    } catch (ReflectiveOperationException | IOException | RuntimeException unsupported) {
      // Reading still works; JGit may then probe once per file system.
    }
  }

  @Override
  public List<RefTip> tips() {
    try {
      List<RefTip> tips = new ArrayList<>();
      for (Ref ref : repository.getRefDatabase().getRefsByPrefix(HEADS, REMOTES)) {
        if (!ref.isSymbolic() && ref.getObjectId() != null) {
          tips.add(new RefTip(ref.getName(), ref.getObjectId().name()));
        }
      }
      return tips;
    } catch (IOException e) {
      throw new StoreUnavailable("the refs cannot be read", e);
    }
  }

  @Override
  public Optional<CommitInfo> commit(String commitId) {
    try (RevWalk walk = new RevWalk(repository)) {
      RevCommit commit = walk.parseCommit(ObjectId.fromString(commitId));
      List<String> parents = Stream.of(commit.getParents()).map(RevCommit::name).toList();
      return Optional.of(
          new CommitInfo(
              commit.name(),
              commit.getTree().name(),
              parents,
              commit.getCommitTime(),
              commit.getAuthorIdent().getWhenAsInstant().getEpochSecond(),
              commit.getAuthorIdent().getName(),
              commit.getShortMessage()));
    } catch (MissingObjectException | IncorrectObjectTypeException e) {
      return Optional.empty();
    } catch (IOException e) {
      throw new MaterialMissing("the commit cannot be read", e);
    }
  }

  @Override
  public Optional<Entry> entry(String treeId, String path) {
    try (ObjectReader reader = repository.newObjectReader();
        TreeWalk walk = TreeWalk.forPath(reader, path, ObjectId.fromString(treeId))) {
      return walk == null ? Optional.empty() : Optional.of(new Entry(path, kind(walk.getFileMode(0)), walk.getObjectId(0).name()));
    } catch (IOException e) {
      throw new MaterialMissing("the tree cannot be read", e);
    }
  }

  @Override
  public List<Entry> children(String treeId) {
    return walk(treeId, false);
  }

  @Override
  public List<Entry> leaves(String treeId) {
    return walk(treeId, true);
  }

  private List<Entry> walk(String treeId, boolean recursive) {
    try (ObjectReader reader = repository.newObjectReader();
        TreeWalk walk = new TreeWalk(reader)) {
      walk.addTree(ObjectId.fromString(treeId));
      walk.setRecursive(recursive);
      List<Entry> entries = new ArrayList<>();
      while (walk.next()) {
        entries.add(new Entry(walk.getPathString(), kind(walk.getFileMode(0)), walk.getObjectId(0).name()));
      }
      return entries;
    } catch (IOException e) {
      throw new MaterialMissing("the tree cannot be read", e);
    }
  }

  private static EntryKind kind(FileMode mode) {
    return switch (mode.getObjectType()) {
      case Constants.OBJ_TREE -> EntryKind.TREE;
      case Constants.OBJ_COMMIT -> EntryKind.GITLINK;
      default -> FileMode.SYMLINK.equals(mode) ? EntryKind.SYMLINK : EntryKind.FILE;
    };
  }

  @Override
  public long blobSize(String blobId) {
    try (ObjectReader reader = repository.newObjectReader()) {
      return reader.getObjectSize(ObjectId.fromString(blobId), Constants.OBJ_BLOB);
    } catch (IOException e) {
      throw new MaterialMissing("the blob cannot be read", e);
    }
  }

  @Override
  public byte[] blob(String blobId) {
    try (ObjectReader reader = repository.newObjectReader()) {
      ObjectLoader loader = reader.open(ObjectId.fromString(blobId), Constants.OBJ_BLOB);
      return loader.getBytes();
    } catch (IOException e) {
      throw new MaterialMissing("the blob cannot be read", e);
    }
  }

  @Override
  public Optional<String> mergeBase(String commitA, String commitB) {
    if (commitA.equals(commitB)) {
      return Optional.of(commitA);
    }
    String key = commitA.compareTo(commitB) < 0 ? commitA + commitB : commitB + commitA;
    return mergeBases.get(
        key,
        k -> {
          try (RevWalk walk = new RevWalk(repository)) {
            walk.setRevFilter(RevFilter.MERGE_BASE);
            walk.markStart(walk.parseCommit(ObjectId.fromString(commitA)));
            walk.markStart(walk.parseCommit(ObjectId.fromString(commitB)));
            RevCommit base = walk.next();
            return base == null ? Optional.empty() : Optional.of(base.name());
          } catch (IOException e) {
            throw new MaterialMissing("the history cannot be read", e);
          }
        });
  }

  @Override
  public boolean reachableFromAny(String commitId, Collection<String> tipCommits) {
    try (RevWalk walk = new RevWalk(repository)) {
      RevCommit target = walk.parseCommit(ObjectId.fromString(commitId));
      List<RevCommit> starters = new ArrayList<>();
      for (String tip : tipCommits) {
        if (tip.equals(commitId)) {
          return true;
        }
        try {
          starters.add(walk.parseCommit(ObjectId.fromString(tip)));
        } catch (MissingObjectException | IncorrectObjectTypeException notACommit) {
          // A branch that names no commit holds no history.
        }
      }
      return walk.getObjectReader().createReachabilityChecker(walk).areAllReachable(List.of(target), starters.stream()).isEmpty();
    } catch (MissingObjectException | IncorrectObjectTypeException e) {
      return false;
    } catch (IOException e) {
      throw new MaterialMissing("the history cannot be read", e);
    }
  }

  @Override
  public List<String> history(String tipCommit, String path, String after, int limit) {
    // The history below a commit never changes, so a page of it is kept by the commit it starts from.
    return histories.get(tipCommit + "\0" + path + "\0" + after + "\0" + limit, key -> walkHistory(tipCommit, path, after, limit));
  }

  private List<String> walkHistory(String tipCommit, String path, String after, int limit) {
    try (RevWalk walk = new RevWalk(repository)) {
      walk.markStart(walk.parseCommit(ObjectId.fromString(tipCommit)));
      walk.setTreeFilter(AndTreeFilter.create(PathFilter.create(path), TreeFilter.ANY_DIFF));
      List<String> commits = new ArrayList<>();
      boolean collecting = after == null;
      for (RevCommit commit : walk) {
        if (collecting) {
          commits.add(commit.name());
          if (commits.size() >= limit) {
            break;
          }
        } else if (commit.name().equals(after)) {
          collecting = true;
        }
      }
      return List.copyOf(commits);
    } catch (IOException e) {
      throw new MaterialMissing("the history cannot be read", e);
    }
  }

  @Override
  public List<WorkingPlace> workingPlaces() {
    List<WorkingPlace> places = new ArrayList<>();
    if (mainWorkingTree != null) {
      places.add(place(mainWorkingTree, gitDir.resolve(Constants.HEAD)));
    }
    Path linked = gitDir.resolve("worktrees");
    if (Files.isDirectory(linked)) {
      try (Stream<Path> entries = Files.list(linked)) {
        for (Path entry : entries.sorted().toList()) {
          Path gitdirFile = entry.resolve("gitdir");
          if (!Files.isRegularFile(gitdirFile)) {
            continue;
          }
          // The file names the working tree's .git file; its parent is the working tree.
          Path dotGit = entry.resolve(Files.readString(gitdirFile, StandardCharsets.UTF_8).trim()).normalize();
          Path root = dotGit.getParent();
          if (root != null && Files.isDirectory(root, LinkOption.NOFOLLOW_LINKS)) {
            places.add(place(root, entry.resolve(Constants.HEAD)));
          }
        }
      } catch (IOException e) {
        throw new StoreUnavailable("the working trees cannot be listed", e);
      }
    }
    return places;
  }

  private WorkingPlace place(Path root, Path headFile) {
    try {
      String head = Files.readString(headFile, StandardCharsets.UTF_8).trim();
      if (head.startsWith("ref:")) {
        String name = head.substring("ref:".length()).trim();
        Ref ref = repository.getRefDatabase().exactRef(name);
        return new WorkingPlace(root, name, ref == null || ref.getObjectId() == null ? null : ref.getObjectId().name());
      }
      return new WorkingPlace(root, null, ObjectId.isId(head) ? head : null);
    } catch (IOException e) {
      return new WorkingPlace(root, null, null);
    }
  }

  @Override
  public void close() {
    repository.close();
  }
}
