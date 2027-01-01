package org.openkitty.custody.adapter.in.http;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.openkitty.custody.testsupport.GitFixture.meta;
import static org.openkitty.custody.testsupport.GitFixture.ulid;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.openkitty.custody.adapter.out.git.JGitMaterialStore;
import org.openkitty.custody.adapter.out.git.JGitMaterialWriter;
import org.openkitty.custody.adapter.out.mission.MissionLayout;
import org.openkitty.custody.adapter.out.workingtree.WorkingFileWriter;
import org.openkitty.custody.application.Custody;
import org.openkitty.custody.application.Custody.Writing;
import org.openkitty.custody.application.port.out.WorkingTrees;
import org.openkitty.custody.domain.CustodyException;
import org.openkitty.custody.domain.Model.ArtefactWrite;
import org.openkitty.custody.domain.Model.Author;
import org.openkitty.custody.domain.Model.OnDraft;
import org.openkitty.custody.domain.Model.RevisionReceipt;
import org.openkitty.custody.domain.Model.RevisionRequest;
import org.openkitty.custody.testsupport.GitFixture;

/**
 * On a platform that cannot hold a directory open (Windows) the service writes no working file. The custody rules are
 * composed here as the application composes them there, on the real store: a write to a branch that a working place has
 * checked out is refused, because its files could only be left stale, and any other branch is written.
 */
class NoDirectoryHandlesTest {

  private static final String WORK = "refs/heads/kitty/mission-work";
  private static final String DIR = "kitty-specs/work/";

  @TempDir Path temp;

  @Test
  void aBranchAWorkingPlaceHasCheckedOutIsNotWrittenWhereItsFilesCannotBeBroughtAlong() throws Exception {
    String id = ulid(1);
    try (GitFixture git = GitFixture.init(Files.createDirectory(temp.resolve("repo")))) {
      String base = git.commit("refs/heads/main", null, Map.of("README.md", "a repository\n"));
      String before = git.commit(WORK, base, Map.of(DIR + "meta.json", meta(id, "work", "kitty/mission-work", "main"), DIR + "spec.md", "as it was\n"));
      git.repository().getRefDatabase().newUpdate("HEAD", false).link(WORK);
      git.checkout();
      JGitMaterialStore.isolateFromHost();
      try (JGitMaterialStore store = JGitMaterialStore.open(git.root)) {
        Custody custody =
            new Custody(
                store,
                new MissionLayout(store),
                WorkingTrees.DISABLED,
                Optional.of(new Writing(new JGitMaterialWriter(store), new WorkingFileWriter(false), true, Set.of(), "test")));
        RevisionRequest write =
            new RevisionRequest(
                WORK, before, "record", Optional.empty(), new Author("A Performer", "performer@example.invalid"), Optional.empty(), OnDraft.LEAVE,
                List.of(new ArtefactWrite("spec.md", Optional.of("revised\n"), false)));

        assertThatThrownBy(() -> custody.record(id, write))
            .isInstanceOfSatisfying(CustodyException.class, refusal -> assertThat(refusal.code()).isEqualTo(CustodyException.Code.WORKING_PLACE_BUSY))
            .hasMessageContaining("platform");
        assertThat(git.repository().getRefDatabase().exactRef(WORK).getObjectId().name()).isEqualTo(before);
        assertThat(Files.readString(git.root.resolve(DIR + "spec.md"))).isEqualTo("as it was\n");
        assertThat(git.root.resolve(".git/index.lock")).doesNotExist();

        // With the working place on another branch, nothing there would go stale: the revision is recorded.
        git.repository().getRefDatabase().newUpdate("HEAD", false).link("refs/heads/main");
        git.checkout();
        RevisionReceipt receipt = custody.record(id, write);
        assertThat(git.repository().getRefDatabase().exactRef(WORK).getObjectId().name()).isEqualTo(receipt.revision());
        assertThat(receipt.workingPlaces()).isEmpty();
      }
    }
  }
}
