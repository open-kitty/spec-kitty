package org.openkitty.custody.adapter.out.workingtree;

import static org.assertj.core.api.Assertions.assertThat;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.Optional;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.openkitty.custody.application.port.out.WorkingFiles.Previous;
import org.openkitty.custody.application.port.out.WorkingFiles.Standing;
import org.openkitty.custody.domain.Model.Brought;

/** What counts as a working file "as the previous revision had it", and what is written over one that is. */
class WorkingFileWriterTest {

  @TempDir Path root;

  private static byte[] bytes(String text) {
    return text.getBytes(StandardCharsets.UTF_8);
  }

  private static Optional<Previous> previous(String text) throws Exception {
    byte[] content = bytes(text);
    MessageDigest digest = MessageDigest.getInstance("SHA-1");
    digest.update(("blob " + content.length + "\0").getBytes(StandardCharsets.US_ASCII));
    return Optional.of(new Previous(HexFormat.of().formatHex(digest.digest(content)), content.length));
  }

  @Test
  void onlyContentWhoseEveryLineEndingIsCrLfIsReadAsConverted() {
    assertThat(WorkingFileWriter.withLineFeeds(bytes("a\r\nb\r\n"))).hasValueSatisfying(stored -> assertThat(stored).isEqualTo(bytes("a\nb\n")));
    assertThat(WorkingFileWriter.withLineFeeds(bytes("a\r\nb"))).hasValueSatisfying(stored -> assertThat(stored).isEqualTo(bytes("a\nb")));
    assertThat(WorkingFileWriter.withLineFeeds(bytes("a\r\nb\n"))).as("mixed endings").isEmpty();
    assertThat(WorkingFileWriter.withLineFeeds(bytes("a\rb\r\n"))).as("a carriage return on its own").isEmpty();
    assertThat(WorkingFileWriter.withLineFeeds(bytes("a\nb\n"))).as("nothing converted").isEmpty();
    assertThat(WorkingFileWriter.withLineFeeds(bytes("a\r"))).isEmpty();
    assertThat(WorkingFileWriter.withLineFeeds(new byte[0])).isEmpty();
    assertThat(WorkingFileWriter.withCrLf(bytes("a\nb\n"))).isEqualTo(bytes("a\r\nb\r\n"));
    assertThat(WorkingFileWriter.withCrLf(bytes("a\r\nb\n"))).as("content with a carriage return is written as it is, as Git does").isEqualTo(bytes("a\r\nb\n"));
  }

  @Test
  void aFileIsMeasuredWithoutBeingChangedAndWrittenOnlyWhenItIsClean() throws Exception {
    WorkingFileWriter files = new WorkingFileWriter(true);
    Path file = root.resolve("dir/spec.md");
    Files.createDirectory(file.getParent());
    byte[] next = bytes("new\nlines\n");

    assertThat(files.inspect(root, "dir/spec.md", previous("old\n"), next)).isEqualTo(Standing.ABSENT);
    assertThat(files.inspect(root, "other/spec.md", Optional.empty(), next)).isEqualTo(Standing.ABSENT);
    assertThat(root.resolve("other")).as("looking creates nothing").doesNotExist();

    Files.write(file, bytes("old\n"));
    assertThat(files.inspect(root, "dir/spec.md", previous("old\n"), next)).isEqualTo(Standing.CLEAN);
    assertThat(Files.readAllBytes(file)).as("looking writes nothing").isEqualTo(bytes("old\n"));
    Files.write(file, bytes("old\r\n"));
    assertThat(files.inspect(root, "dir/spec.md", previous("old\n"), next)).isEqualTo(Standing.CLEAN);
    assertThat(files.bring(root, "dir/spec.md", previous("old\n"), next)).isEqualTo(Brought.UPDATED);
    assertThat(Files.readAllBytes(file)).isEqualTo(bytes("new\r\nlines\r\n"));
    // What it wrote is the new content to it, and to a second look.
    assertThat(files.inspect(root, "dir/spec.md", previous("old\n"), next)).isEqualTo(Standing.HOLDS_NEW);
    assertThat(files.bring(root, "dir/spec.md", previous("old\n"), next)).isEqualTo(Brought.UNCHANGED);

    Files.write(file, bytes("someone's\r\n"));
    assertThat(files.inspect(root, "dir/spec.md", previous("old\n"), next)).isEqualTo(Standing.DRAFT);
    assertThat(files.bring(root, "dir/spec.md", previous("old\n"), next)).isEqualTo(Brought.LEFT_AS_DRAFT);
    assertThat(Files.readAllBytes(file)).isEqualTo(bytes("someone's\r\n"));

    Path outside = Files.createTempDirectory("outside");
    try {
      Files.createSymbolicLink(root.resolve("link"), outside);
      assertThat(files.inspect(root, "link/spec.md", Optional.empty(), next)).isEqualTo(Standing.DRAFT);
      assertThat(files.bring(root, "link/spec.md", Optional.empty(), next)).isEqualTo(Brought.LEFT_AS_DRAFT);
      assertThat(outside).isEmptyDirectory();
    } finally {
      Files.delete(outside);
    }
  }

  @Test
  void whereDirectoriesCannotBeHeldNothingIsLookedAtOrWritten() throws Exception {
    WorkingFileWriter files = new WorkingFileWriter(false);
    Files.write(root.resolve("spec.md"), bytes("old\n"));

    assertThat(files.supported()).isFalse();
    assertThat(files.inspect(root, "spec.md", previous("old\n"), bytes("new\n"))).isEqualTo(Standing.UNREADABLE);
    assertThat(files.bring(root, "spec.md", previous("old\n"), bytes("new\n"))).isEqualTo(Brought.NOT_UPDATED);
    assertThat(Files.readAllBytes(root.resolve("spec.md"))).isEqualTo(bytes("old\n"));
  }
}
