package org.openkitty.custody.application.port.out;

import java.nio.file.Path;
import java.util.Objects;
import java.util.Optional;
import org.openkitty.custody.domain.Model.Brought;

/**
 * Brings the files of working places along after a revision was recorded on the branch they have checked out. It exists
 * only in a service started with writes. An implementation never follows a symbolic link, never writes outside the working
 * place, and never replaces a file that is not as the previous revision had it (but for its line endings, see
 * {@link Standing#CLEAN}).
 */
public interface WorkingFiles {

  /** The opaque id of the working place with that root, the one the workspaces route names it by. */
  String workspaceId(Path root);

  /**
   * Gives the file at {@code path} (from the working place's root) the new content, only when the file is as the previous
   * revision had it: its bytes are those of {@code previous}, or it is absent and there was none. A file whose bytes are those
   * of {@code previous} with every line feed written as CR LF is as the previous revision had it too, and is given the new
   * content with CR LF line endings (unless the new content holds a carriage return of its own). A file that already holds
   * the new content is left; so is one that holds anything else, which stays a draft. Never throws for a file it cannot
   * bring along: that is {@link Brought#NOT_UPDATED}.
   */
  Brought bring(Path root, String path, Optional<Previous> previous, byte[] content);

  /** Whether this platform can reach a working file safely at all (by directory handle). Where it cannot, nothing is brought along. */
  boolean supported();

  /**
   * What the file at {@code path} is now, measured as {@link #bring} would measure it, and changing nothing. Never throws:
   * a file that cannot be looked at, or could not be written although it is clean or new, is {@link Standing#UNREADABLE}.
   */
  Standing inspect(Path root, String path, Optional<Previous> previous, byte[] content);

  /** What a working file is, against the previous revision's content and the new one. */
  enum Standing {
    /** Nothing is there: no file, or no directory on the way to it. */
    ABSENT,
    /** As the previous revision had it, byte for byte or with every line ending a CR LF (a checkout that converts them). */
    CLEAN,
    /** It already holds the new content. */
    HOLDS_NEW,
    /** Anything else: other content, or something that is no regular file where the file or a directory on the way belongs. */
    DRAFT,
    /** It cannot be looked at, or it would be given the new content and its folder cannot be written. */
    UNREADABLE
  }

  /** The blob the previous revision held at the path: its Git id and size. */
  record Previous(String blobId, long size) {
    public Previous {
      Objects.requireNonNull(blobId, "blobId");
    }
  }
}
