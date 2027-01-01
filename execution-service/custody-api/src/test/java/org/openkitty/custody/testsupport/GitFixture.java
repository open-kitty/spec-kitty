package org.openkitty.custody.testsupport;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.Map;
import org.eclipse.jgit.api.Git;
import org.eclipse.jgit.api.ResetCommand.ResetType;
import org.eclipse.jgit.dircache.DirCache;
import org.eclipse.jgit.dircache.DirCacheBuilder;
import org.eclipse.jgit.dircache.DirCacheEditor;
import org.eclipse.jgit.dircache.DirCacheEntry;
import org.eclipse.jgit.lib.CommitBuilder;
import org.eclipse.jgit.lib.Constants;
import org.eclipse.jgit.lib.FileMode;
import org.eclipse.jgit.lib.ObjectId;
import org.eclipse.jgit.lib.ObjectInserter;
import org.eclipse.jgit.lib.ObjectReader;
import org.eclipse.jgit.lib.PersonIdent;
import org.eclipse.jgit.lib.RefUpdate;
import org.eclipse.jgit.lib.Repository;
import org.eclipse.jgit.revwalk.RevWalk;
import org.eclipse.jgit.storage.file.FileRepositoryBuilder;

/**
 * A real Git repository in a temporary directory. Commits are written straight to the object database and a ref, as another
 * process would land them: no working tree is touched unless a test asks for a checkout.
 */
public final class GitFixture implements AutoCloseable {

  /** A path committed as a symbolic link to the target. */
  public record Link(String target) {}

  public final Path root;
  private final Git git;
  private long clock = Instant.parse("2026-12-01T10:00:00Z").getEpochSecond();

  /** Text added to every commit message from now on: the same history with another salt has other commit ids. */
  public String salt = "";

  private GitFixture(Path root, Git git) {
    this.root = root;
    this.git = git;
  }

  public static GitFixture init(Path root) throws Exception {
    return new GitFixture(root, Git.init().setDirectory(root.toFile()).setInitialBranch("main").call());
  }

  /** A valid ULID, distinct per number; a larger number is a newer identity. */
  public static String ulid(int number) {
    return String.format("01JZZZZZZZZZZZZZZZZZ%06d", number);
  }

  public static String meta(String missionId, String slug, String missionBranch, String targetBranch) {
    return "{\n  \"mission_id\": \"" + missionId + "\",\n  \"mission_slug\": \"" + slug + "\",\n  \"friendly_name\": \"" + slug + " title\",\n"
        + "  \"mission_type\": \"software-dev\",\n  \"created_at\": \"2026-11-30T09:00:00+00:00\",\n"
        + "  \"mission_branch\": " + quoted(missionBranch) + ",\n  \"target_branch\": " + quoted(targetBranch) + "\n}\n";
  }

  private static String quoted(String value) {
    return value == null ? "null" : "\"" + value + "\"";
  }

  /**
   * Commits onto a ref: the parent is the ref's tip, or {@code startPoint} when the ref does not exist yet (null for a root
   * commit); a null ref writes the commit and points nothing at it. A content is a String, a byte[] or a {@link Link}. Returns the commit id.
   */
  public String commit(String ref, String startPoint, Map<String, Object> changes) throws IOException {
    return commitWith(git.getRepository(), ref, startPoint, null, changes);
  }

  /**
   * A merge commit onto a ref: its parents are the ref's tip and {@code other}, its content is the ref's own with the
   * changes applied (nothing of {@code other} is taken unless the changes say so, as {@code git merge -s ours} does).
   */
  public String merge(String ref, String other, Map<String, Object> changes) throws IOException {
    return commitWith(git.getRepository(), ref, null, other, changes);
  }

  /** Makes the repository shallow at these commits: their parents are cut off, as after a clone with a depth. */
  public void shallowAt(String... commits) throws IOException {
    java.nio.file.Files.writeString(root.resolve(".git/shallow"), String.join("\n", commits) + "\n", StandardCharsets.UTF_8);
  }

  /** Gives the repository its whole history back, as {@code git fetch --unshallow} does. */
  public void unshallow() throws IOException {
    java.nio.file.Files.delete(root.resolve(".git/shallow"));
  }

  /** The same, through a second handle on the repository: what another process does while the service runs. */
  public String commitFromOutside(String ref, Map<String, Object> changes) throws IOException {
    try (Repository other = new FileRepositoryBuilder().setGitDir(root.resolve(".git").toFile()).build()) {
      return commitWith(other, ref, null, null, changes);
    }
  }

  /**
   * What another process does that commits with care: a commit on top of {@code expectedTip}, and the ref moved to it only
   * if it still is at {@code expectedTip}. Empty when it was not: nothing of this commit is reachable then.
   */
  public java.util.Optional<String> commitFromOutsideIfAt(String ref, String expectedTip, Map<String, Object> changes) throws IOException {
    try (Repository other = new FileRepositoryBuilder().setGitDir(root.resolve(".git").toFile()).build()) {
      String commit = commitWith(other, null, expectedTip, null, changes);
      RefUpdate update = other.getRefDatabase().newUpdate(ref, true);
      update.setExpectedOldObjectId(ObjectId.fromString(expectedTip));
      update.setNewObjectId(ObjectId.fromString(commit));
      return update.update() == RefUpdate.Result.FAST_FORWARD ? java.util.Optional.of(commit) : java.util.Optional.empty();
    }
  }

  private String commitWith(Repository repository, String ref, String startPoint, String secondParent, Map<String, Object> changes) throws IOException {
    ObjectId parent = ref == null ? null : repository.resolve(ref);
    if (parent == null && startPoint != null) {
      parent = repository.resolve(startPoint);
    }
    try (ObjectInserter inserter = repository.newObjectInserter();
        ObjectReader reader = repository.newObjectReader();
        RevWalk walk = new RevWalk(reader)) {
      DirCache index = DirCache.newInCore();
      if (parent != null) {
        DirCacheBuilder builder = index.builder();
        builder.addTree(new byte[0], 0, reader, walk.parseCommit(parent).getTree());
        builder.finish();
      }
      DirCacheEditor editor = index.editor();
      for (Map.Entry<String, Object> change : changes.entrySet()) {
        Object content = change.getValue();
        boolean link = content instanceof Link;
        byte[] bytes =
            switch (content) {
              case byte[] raw -> raw;
              case Link target -> target.target().getBytes(StandardCharsets.UTF_8);
              default -> content.toString().getBytes(StandardCharsets.UTF_8);
            };
        ObjectId blob = inserter.insert(Constants.OBJ_BLOB, bytes);
        editor.add(
            new DirCacheEditor.PathEdit(change.getKey()) {
              @Override
              public void apply(DirCacheEntry entry) {
                entry.setFileMode(link ? FileMode.SYMLINK : FileMode.REGULAR_FILE);
                entry.setObjectId(blob);
              }
            });
      }
      editor.finish();
      CommitBuilder commit = new CommitBuilder();
      commit.setTreeId(index.writeTree(inserter));
      if (parent != null && secondParent != null) {
        commit.setParentIds(parent, ObjectId.fromString(secondParent));
      } else if (parent != null) {
        commit.setParentId(parent);
      }
      clock += 60;
      PersonIdent author = new PersonIdent("Test Author", "author@example.invalid", Instant.ofEpochSecond(clock), ZoneOffset.UTC);
      commit.setAuthor(author);
      commit.setCommitter(author);
      commit.setMessage("change " + String.join(", ", changes.keySet()) + salt + "\n\nbody\n");
      ObjectId id = inserter.insert(commit);
      inserter.flush();
      if (ref != null) {
        RefUpdate update = repository.updateRef(ref);
        update.setNewObjectId(id);
        update.setForceUpdate(true);
        update.update();
      }
      return id.name();
    }
  }

  public Repository repository() {
    return git.getRepository();
  }

  /** Writes an object as given, unchecked: what a hostile or damaged repository can hold. */
  public String raw(int type, byte[] content) throws IOException {
    try (ObjectInserter inserter = git.getRepository().newObjectInserter()) {
      ObjectId id = inserter.insert(type, content);
      inserter.flush();
      return id.name();
    }
  }

  /** A symbolic ref, such as refs/remotes/origin/HEAD. */
  public void symbolicRef(String name, String target) throws IOException {
    git.getRepository().getRefDatabase().newUpdate(name, false).link(target);
  }

  /** Records a remote in the repository's configuration, as a clone does. */
  public void remote(String name) throws IOException {
    var config = git.getRepository().getConfig();
    config.setString("remote", name, "url", "https://example.invalid/" + name + ".git");
    config.save();
  }

  /** Points a ref at a commit. */
  public void ref(String ref, String commit) throws IOException {
    RefUpdate update = git.getRepository().updateRef(ref);
    update.setNewObjectId(ObjectId.fromString(commit));
    update.setForceUpdate(true);
    update.update();
  }

  /** Removes a ref, symbolic or not. */
  public void deleteRef(String ref) throws IOException {
    RefUpdate update = git.getRepository().getRefDatabase().newUpdate(ref, true);
    update.setForceUpdate(true);
    update.delete();
  }

  /** Writes the checked-out branch's files to the main working tree. */
  public void checkout() throws Exception {
    git.reset().setMode(ResetType.HARD).call();
  }

  /** Adds a linked working tree on a new branch, as `git worktree add` lays it out, and returns its root. */
  public Path linkedWorktree(Path at, String branch) throws IOException {
    Path admin = root.resolve(".git/worktrees/" + at.getFileName());
    java.nio.file.Files.createDirectories(admin);
    java.nio.file.Files.createDirectories(at);
    java.nio.file.Files.writeString(admin.resolve("gitdir"), at.resolve(".git") + "\n", StandardCharsets.UTF_8);
    java.nio.file.Files.writeString(admin.resolve("commondir"), "../..\n", StandardCharsets.UTF_8);
    java.nio.file.Files.writeString(admin.resolve("HEAD"), "ref: refs/heads/" + branch + "\n", StandardCharsets.UTF_8);
    java.nio.file.Files.writeString(at.resolve(".git"), "gitdir: " + admin + "\n", StandardCharsets.UTF_8);
    return at;
  }

  @Override
  public void close() {
    git.close();
  }
}
