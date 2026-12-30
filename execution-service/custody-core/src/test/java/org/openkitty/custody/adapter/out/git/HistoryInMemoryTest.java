package org.openkitty.custody.adapter.out.git;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import org.eclipse.jgit.dircache.DirCache;
import org.eclipse.jgit.dircache.DirCacheBuilder;
import org.eclipse.jgit.dircache.DirCacheEntry;
import org.eclipse.jgit.lib.CommitBuilder;
import org.eclipse.jgit.lib.Constants;
import org.eclipse.jgit.lib.FileMode;
import org.eclipse.jgit.lib.ObjectId;
import org.eclipse.jgit.lib.ObjectInserter;
import org.eclipse.jgit.lib.PersonIdent;
import org.eclipse.jgit.lib.Repository;
import org.eclipse.jgit.revwalk.RevWalk;
import org.eclipse.jgit.storage.file.FileRepositoryBuilder;
import org.eclipse.jgit.treewalk.TreeWalk;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

/**
 * The two readings of history the current-state rule stands on, at their own boundary: merge bases ({@link Ancestry})
 * and the trees a directory had in the past of a commit ({@link DirectoryPast}), on small graphs written to a real object
 * database.
 */
class HistoryInMemoryTest {

  private static final String DIR = "specs/m1";

  @TempDir Path temp;

  private Repository repository;
  private Ancestry ancestry;
  private DirectoryPast past;
  private long clock = Instant.parse("2026-12-01T10:00:00Z").getEpochSecond();

  @BeforeEach
  void open() throws IOException {
    JGitMaterialStore.isolateFromHost();
    repository = new FileRepositoryBuilder().setGitDir(temp.resolve("repo.git").toFile()).setBare().build();
    repository.create(true);
    fresh();
  }

  @AfterEach
  void close() {
    repository.close();
  }

  /** What the store does when the extent of the history changes: it starts both readings again. */
  private void fresh() {
    ancestry = new Ancestry(repository, (reader, commit, number, parents) -> {});
    past = new DirectoryPast(repository, "specs");
  }

  /** A commit whose whole content is the given files, on the given parents. */
  private ObjectId commit(Map<String, String> files, ObjectId... parents) throws IOException {
    try (ObjectInserter inserter = repository.newObjectInserter()) {
      DirCache index = DirCache.newInCore();
      DirCacheBuilder builder = index.builder();
      for (Map.Entry<String, String> file : new TreeMap<>(files).entrySet()) {
        DirCacheEntry entry = new DirCacheEntry(file.getKey());
        entry.setFileMode(FileMode.REGULAR_FILE);
        entry.setObjectId(inserter.insert(Constants.OBJ_BLOB, file.getValue().getBytes(StandardCharsets.UTF_8)));
        builder.add(entry);
      }
      builder.finish();
      CommitBuilder commit = new CommitBuilder();
      commit.setTreeId(index.writeTree(inserter));
      commit.setParentIds(parents);
      PersonIdent author = new PersonIdent("Test Author", "author@example.invalid", Instant.ofEpochSecond(clock += 60), ZoneOffset.UTC);
      commit.setAuthor(author);
      commit.setCommitter(author);
      commit.setMessage("commit " + clock + "\n");
      ObjectId id = inserter.insert(commit);
      inserter.flush();
      return id;
    }
  }

  /** A commit that holds the directory with this content, and an unrelated file that makes every commit's tree its own. */
  private ObjectId holding(String material, ObjectId... parents) throws IOException {
    return commit(Map.of(DIR + "/spec.md", material, "other.txt", "at " + clock), parents);
  }

  private ObjectId treeOf(ObjectId commit) throws IOException {
    try (RevWalk walk = new RevWalk(repository);
        TreeWalk at = TreeWalk.forPath(repository, DIR, walk.parseCommit(commit).getTree())) {
      return at.getObjectId(0);
    }
  }

  private boolean held(ObjectId tip, ObjectId stateOf) throws IOException {
    return past.held(tip, "m1", treeOf(stateOf));
  }

  // Merge bases -------------------------------------------------------------------------------------------------------

  @Test
  void onALineTheMergeBaseIsTheOlderCommitAndACommitIsItsOwn() throws IOException {
    ObjectId first = holding("1");
    ObjectId second = holding("2", first);
    ObjectId third = holding("3", second);
    assertThat(ancestry.mergeBases(first, third)).containsExactly(first);
    assertThat(ancestry.mergeBases(third, first)).containsExactly(first);
    assertThat(ancestry.mergeBases(third, third)).containsExactly(third);
    assertThat(ancestry.mergeBases(second, third)).containsExactly(second);
  }

  @Test
  void aForkHasOneMergeBaseAndUnrelatedHistoriesHaveNone() throws IOException {
    ObjectId root = holding("0");
    ObjectId fork = holding("1", root);
    ObjectId left = holding("left", holding("left-0", fork));
    ObjectId right = holding("right", fork);
    assertThat(ancestry.mergeBases(left, right)).containsExactly(fork);
    ObjectId orphan = holding("orphan");
    assertThat(ancestry.mergeBases(left, orphan)).isEmpty();
  }

  @Test
  void aCrissCrossHasBothMergeBasesHoweverDeepEitherSideIs() throws IOException {
    ObjectId root = holding("0");
    ObjectId a = holding("A", root);
    // The other side is three commits deeper before it changes anything: no depth may pick one base over the other.
    ObjectId b = holding("B", holding("0", holding("0", holding("0", root))));
    ObjectId mainTip = holding("A", a, b);
    ObjectId featTip = holding("B", b, a);
    assertThat(ancestry.mergeBases(mainTip, featTip)).containsExactlyInAnyOrder(a, b);
    assertThat(ancestry.mergeBases(featTip, mainTip)).containsExactlyInAnyOrder(a, b);
    // The root is common too, and is no merge base: both bases descend from it.
    assertThat(ancestry.mergeBases(mainTip, featTip)).doesNotContain(root);
  }

  @Test
  void anOctopusMergeIsBasedOnEachOfItsParents() throws IOException {
    ObjectId root = holding("0");
    ObjectId one = holding("1", root);
    ObjectId two = holding("2", root);
    ObjectId three = holding("3", root);
    ObjectId octopus = holding("all", one, two, three);
    assertThat(ancestry.mergeBases(octopus, two)).containsExactly(two);
    assertThat(ancestry.mergeBases(octopus, holding("3b", three))).containsExactly(three);
    assertThat(ancestry.mergeBases(holding("1b", one), holding("2b", two))).containsExactly(root);
  }

  @Test
  void aCommitIsReadOnceAndAnotherTipAddsOnlyWhatIsNew() throws IOException {
    List<ObjectId> seen = new java.util.ArrayList<>();
    Ancestry counting = new Ancestry(repository, (reader, commit, number, parents) -> seen.add(commit.copy()));
    ObjectId root = holding("0");
    ObjectId left = holding("left", root);
    ObjectId right = holding("right", root);
    counting.numberOf(left);
    assertThat(seen).containsExactly(root, left);
    counting.mergeBases(left, right);
    assertThat(seen).as("parents before children, each once").containsExactly(root, left, right);
  }

  // The past of a directory ---------------------------------------------------------------------------------------------

  @Test
  void aTreeIsHeldAtTheTipAndAtItsAncestorsAndNotOnABranchTheTipNeverMerged() throws IOException {
    ObjectId first = holding("1");
    ObjectId second = holding("2", first);
    ObjectId tip = holding("3", second);
    ObjectId side = holding("side", first);
    assertThat(held(tip, tip)).isTrue();
    assertThat(held(tip, first)).isTrue();
    assertThat(held(tip, second)).isTrue();
    assertThat(held(tip, side)).as("the side branch's state is in nobody's past but its own").isFalse();
    assertThat(held(first, tip)).as("a later state is not in the past of an earlier commit").isFalse();
    assertThat(held(side, first)).isTrue();
    assertThat(held(side, second)).isFalse();
  }

  @Test
  void aStateThatCameBackAfterAChangeIsStillHeld() throws IOException {
    ObjectId first = holding("M0");
    ObjectId changed = holding("B", first);
    ObjectId back = holding("M0", changed);
    assertThat(treeOf(back)).isEqualTo(treeOf(first));
    assertThat(held(back, changed)).isTrue();
    assertThat(held(changed, back)).as("the same tree, held before the change").isTrue();
  }

  @Test
  void aStateBroughtInByAMergeIsHeldAndASquashedBranchsStateIsHeldWithoutItsCommits() throws IOException {
    ObjectId root = commit(Map.of("other.txt", "nothing yet"));
    ObjectId branch = holding("as reviewed", holding("a draft", root));
    // Merged with the branch's content: the branch's commits are ancestors.
    ObjectId merged = holding("as reviewed", holding("main moved", root), branch);
    assertThat(held(merged, branch)).isTrue();
    // Squashed: the same tree on main, the branch's commits are no ancestors; then main changed it.
    ObjectId squash = holding("as reviewed", commit(Map.of("other.txt", "main moved"), root));
    ObjectId later = holding("changed after landing", squash);
    assertThat(ancestry.mergeBases(later, branch)).containsExactly(root);
    assertThat(held(later, branch)).as("main once held exactly what the branch holds").isTrue();
    assertThat(held(branch, later)).isFalse();
    // The draft was never on main.
    assertThat(past.held(later, "m1", treeOfDraft(branch))).isFalse();
  }

  private ObjectId treeOfDraft(ObjectId branchTip) throws IOException {
    try (RevWalk walk = new RevWalk(repository)) {
      return treeOf(walk.parseCommit(branchTip).getParent(0));
    }
  }

  @Test
  void anOctopusMergeHoldsWhatEachParentHeldAndIntroducesOnlyWhatNoParentHad() throws IOException {
    ObjectId root = holding("0");
    ObjectId one = holding("1", root);
    ObjectId two = holding("2", root);
    ObjectId three = holding("3", root);
    ObjectId keepsTwo = holding("2", one, two, three);
    assertThat(held(keepsTwo, one)).isTrue();
    assertThat(held(keepsTwo, three)).isTrue();
    ObjectId ownResolution = holding("resolved", one, two, three);
    assertThat(held(holding("after", ownResolution), ownResolution)).isTrue();
    assertThat(held(keepsTwo, ownResolution)).isFalse();
  }

  @Test
  void anotherChildOfTheDirectoryAndACommitWithoutTheDirectoryDoNotDisturbIt() throws IOException {
    ObjectId without = commit(Map.of("other.txt", "no directory yet"));
    ObjectId first = commit(Map.of(DIR + "/spec.md", "1", "specs/m2/spec.md", "x"), without);
    ObjectId siblingChanged = commit(Map.of(DIR + "/spec.md", "1", "specs/m2/spec.md", "y"), first);
    ObjectId removed = commit(Map.of("specs/m2/spec.md", "y"), siblingChanged);
    assertThat(held(siblingChanged, first)).isTrue();
    assertThat(held(removed, first)).as("removed since, and held before").isTrue();
    assertThat(held(without, first)).isFalse();
    assertThat(past.held(removed, "m2", treeOf(first))).as("each child has its own past").isFalse();
    assertThat(past.held(removed, "m3", treeOf(first))).isFalse();
  }

  // A shallow repository ------------------------------------------------------------------------------------------------

  @Test
  void aShallowRepositoryEndsAtItsBoundaryAndIsReadAgainWhenItIsDeepened() throws IOException {
    ObjectId root = holding("0");
    ObjectId fork = holding("fork", root);
    ObjectId left = holding("left", fork);
    ObjectId right = holding("right", fork);
    Path shallow = temp.resolve("repo.git/shallow");
    Files.writeString(shallow, left.name() + "\n" + right.name() + "\n", StandardCharsets.UTF_8);
    fresh();
    assertThat(ancestry.mergeBases(left, right)).as("the parents are cut off: nothing is shared").isEmpty();
    assertThat(held(left, fork)).isFalse();

    Files.delete(shallow);
    // The readings made while shallow know the tips as parentless; only fresh ones see the history that arrived.
    assertThat(ancestry.mergeBases(left, right)).isEmpty();
    fresh();
    assertThat(ancestry.mergeBases(left, right)).containsExactly(fork);
    assertThat(held(left, fork)).isTrue();
    assertThat(held(left, root)).isTrue();
  }
}
