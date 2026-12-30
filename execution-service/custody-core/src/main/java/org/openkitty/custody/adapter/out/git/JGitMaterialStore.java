package org.openkitty.custody.adapter.out.git;

import org.openkitty.custody.application.port.out.MaterialStore;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Collection;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.stream.Stream;
import org.eclipse.jgit.errors.IncorrectObjectTypeException;
import org.eclipse.jgit.errors.MissingObjectException;
import org.eclipse.jgit.lib.Config;
import org.eclipse.jgit.lib.Constants;
import org.eclipse.jgit.lib.FileMode;
import org.eclipse.jgit.lib.ObjectId;
import org.eclipse.jgit.lib.ObjectLoader;
import org.eclipse.jgit.lib.ObjectReader;
import org.eclipse.jgit.lib.PersonIdent;
import org.eclipse.jgit.lib.Ref;
import org.eclipse.jgit.lib.Repository;
import org.eclipse.jgit.revwalk.RevCommit;
import org.eclipse.jgit.revwalk.RevWalk;
import org.eclipse.jgit.revwalk.filter.RevFilter;
import org.eclipse.jgit.storage.file.FileBasedConfig;
import org.eclipse.jgit.storage.file.FileRepositoryBuilder;
import org.eclipse.jgit.treewalk.TreeWalk;
import org.eclipse.jgit.treewalk.filter.AndTreeFilter;
import org.eclipse.jgit.treewalk.filter.PathFilter;
import org.eclipse.jgit.treewalk.filter.TreeFilter;
import org.eclipse.jgit.util.FS;
import org.eclipse.jgit.util.SystemReader;
import org.openkitty.custody.application.Lru;
import org.openkitty.custody.domain.RefTip;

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
  private final Lru<String, Optional<List<String>>> histories = new Lru<>(2_000);
  /** The parents of the commits asked about, for merge bases; read once and kept, where a walk costs as much for every pair. */
  private final Ancestry ancestry;

  /** By the directory whose children are followed: for Missions, one. */
  private final Map<String, DirectoryPast> pasts = new HashMap<>();

  private JGitMaterialStore(Repository repository, Path gitDir, Path mainWorkingTree) {
    this.repository = repository;
    this.gitDir = gitDir;
    this.mainWorkingTree = mainWorkingTree;
    this.ancestry = new Ancestry(repository, (reader, commit, number, parents) -> {});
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
      isolateFromHost();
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
   * Cuts JGit off from the host's Git configuration. JGit's own reader runs {@code git} to find the system configuration,
   * reads the user's {@code ~/.gitconfig}, and measures a file system's timestamp resolution by creating a probe file in
   * the directory it reads (here: the repository), saving the result under the user's XDG configuration directory. This
   * service executes nothing and writes nothing outside its state directory, so JGit is given empty in-memory
   * configurations that answer the timestamp question up front, and sees no environment variable. The reader is
   * process-wide, as JGit's is.
   */
  public static void isolateFromHost() {
    if (!(SystemReader.getInstance() instanceof Isolated)) {
      SystemReader.setInstance(new Isolated(SystemReader.getInstance()));
    }
  }

  private static final class Isolated extends SystemReader.Delegate {

    Isolated(SystemReader host) {
      super(host);
    }

    @Override
    public String getenv(String variable) {
      return null;
    }

    @Override
    public FileBasedConfig openSystemConfig(Config parent, FS fs) {
      return new NoFile(parent, fs);
    }

    @Override
    public FileBasedConfig openUserConfig(Config parent, FS fs) {
      return new NoFile(parent, fs);
    }

    @Override
    public FileBasedConfig openJGitConfig(Config parent, FS fs) {
      return new NoFile(parent, fs);
    }
  }

  /** A configuration with no file behind it: nothing is loaded, nothing is saved. */
  private static final class NoFile extends FileBasedConfig {

    NoFile(Config parent, FS fs) {
      super(parent, null, fs);
    }

    @Override
    public void load() {
      // nothing to read
    }

    @Override
    public void save() {
      // nothing is written
    }

    @Override
    public boolean isOutdated() {
      return false;
    }

    /**
     * Every file system is answered with a coarse timestamp resolution, so JGit never measures one. Coarse is the safe
     * side: JGit reads a ref file again when it changed within this interval of being read.
     */
    @Override
    public String getString(String section, String subsection, String name) {
      if ("filesystem".equals(section) && ("timestampResolution".equals(name) || "minRacyThreshold".equals(name))) {
        return "2 seconds";
      }
      return super.getString(section, subsection, name);
    }

    @Override
    public String toString() {
      return "NoFile";
    }
  }

  @Override
  public Refs refs() {
    try {
      List<RefTip> tips = new ArrayList<>();
      Set<String> defaults = new LinkedHashSet<>();
      for (Ref ref : repository.getRefDatabase().getRefsByPrefix(HEADS, REMOTES)) {
        if (ref.isSymbolic()) {
          String target = ref.getTarget().getName();
          int remoteEnd = ref.getName().length() - "HEAD".length();
          // refs/remotes/<remote>/HEAD -> refs/remotes/<remote>/<branch>: the remote's default branch.
          if (ref.getName().startsWith(REMOTES) && ref.getName().endsWith("/HEAD") && target.startsWith(ref.getName().substring(0, remoteEnd))) {
            defaults.add(HEADS + target.substring(remoteEnd));
            defaults.add(target);
          }
        } else if (ref.getObjectId() != null) {
          tips.add(new RefTip(ref.getName(), ref.getObjectId().name()));
        }
      }
      if (mainWorkingTree == null) {
        Ref head = repository.getRefDatabase().exactRef(Constants.HEAD);
        if (head != null && head.isSymbolic() && head.getTarget().getName().startsWith(HEADS)) {
          defaults.add(head.getTarget().getName());
        }
      }
      return new Refs(tips, List.copyOf(defaults));
    } catch (IOException e) {
      throw new StoreUnavailable("the refs cannot be read", e);
    }
  }

  @Override
  public Optional<CommitInfo> commit(String commitId) {
    try (RevWalk walk = new RevWalk(repository)) {
      RevCommit commit = walk.parseCommit(ObjectId.fromString(commitId));
      List<String> parents = Stream.of(commit.getParents()).map(RevCommit::name).toList();
      // A commit object need not name an author; JGit then answers null.
      PersonIdent author = commit.getAuthorIdent();
      return Optional.of(
          new CommitInfo(
              commit.name(),
              commit.getTree().name(),
              parents,
              commit.getCommitTime(),
              Optional.ofNullable(author).map(ident -> ident.getWhenAsInstant().getEpochSecond()),
              Optional.ofNullable(author).map(PersonIdent::getName),
              commit.getShortMessage()));
    } catch (MissingObjectException | IncorrectObjectTypeException e) {
      return Optional.empty();
    } catch (IOException | RuntimeException e) {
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
          try {
            synchronized (ancestry) {
              return ancestry.mergeBase(ObjectId.fromString(commitA), ObjectId.fromString(commitB)).map(ObjectId::name);
            }
          } catch (IOException | RuntimeException e) {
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
  public Optional<List<String>> history(String tipCommit, String path, Optional<String> after, int limit) {
    // The history below a commit never changes, so a page of it is kept by the commit it starts from.
    return histories.get(tipCommit + "\0" + path + "\0" + after.orElse("") + "\0" + limit, key -> walkHistory(tipCommit, path, after, limit));
  }

  /** Empty when {@code after} is given and the walk never meets it. */
  private Optional<List<String>> walkHistory(String tipCommit, String path, Optional<String> after, int limit) {
    try (RevWalk walk = new RevWalk(repository)) {
      walk.markStart(walk.parseCommit(ObjectId.fromString(tipCommit)));
      walk.setTreeFilter(AndTreeFilter.create(PathFilter.create(path), TreeFilter.ANY_DIFF));
      List<String> commits = new ArrayList<>();
      boolean collecting = after.isEmpty();
      for (RevCommit commit : walk) {
        if (collecting) {
          commits.add(commit.name());
          if (commits.size() >= limit) {
            break;
          }
        } else if (commit.name().equals(after.get())) {
          collecting = true;
        }
      }
      return collecting ? Optional.of(List.copyOf(commits)) : Optional.empty();
    } catch (IOException | RuntimeException e) {
      throw new MaterialMissing("the history cannot be read", e);
    }
  }

  @Override
  public boolean heldInHistory(String tipCommit, String path, String treeId) {
    int slash = path.lastIndexOf('/');
    String directory = slash < 0 ? "" : path.substring(0, slash);
    DirectoryPast past;
    synchronized (pasts) {
      past = pasts.computeIfAbsent(directory, key -> new DirectoryPast(repository, key));
    }
    try {
      return past.held(ObjectId.fromString(tipCommit), path.substring(slash + 1), ObjectId.fromString(treeId));
    } catch (IOException | RuntimeException e) {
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
          // Only a working tree whose own .git file points back at this entry is one of the repository's.
          if (root != null && Files.isDirectory(root, LinkOption.NOFOLLOW_LINKS) && pointsBack(dotGit, root, entry)) {
            places.add(place(root, entry.resolve(Constants.HEAD)));
          }
        }
      } catch (IOException e) {
        throw new StoreUnavailable("the working trees cannot be listed", e);
      }
    }
    return places;
  }

  private static boolean pointsBack(Path dotGit, Path root, Path entry) {
    try {
      return Files.isRegularFile(dotGit, LinkOption.NOFOLLOW_LINKS) && pointer(dotGit, root).toRealPath().equals(entry.toRealPath());
    } catch (IOException | RuntimeException unreadable) {
      return false;
    }
  }

  private WorkingPlace place(Path root, Path headFile) {
    try {
      String head = Files.readString(headFile, StandardCharsets.UTF_8).trim();
      if (head.startsWith("ref:")) {
        String name = head.substring("ref:".length()).trim();
        Ref ref = repository.getRefDatabase().exactRef(name);
        return new WorkingPlace(root, Optional.of(name), Optional.ofNullable(ref).map(Ref::getObjectId).map(ObjectId::name));
      }
      return new WorkingPlace(root, Optional.empty(), Optional.of(head).filter(ObjectId::isId));
    } catch (IOException e) {
      return new WorkingPlace(root, Optional.empty(), Optional.empty());
    }
  }

  @Override
  public void close() {
    repository.close();
  }
}
