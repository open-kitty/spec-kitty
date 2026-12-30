package org.openkitty.custody.application.port.out;

import java.nio.file.Path;
import java.util.List;
import java.util.Objects;
import java.util.Optional;
import org.openkitty.custody.application.port.out.MaterialStore.WorkingPlace;
import org.openkitty.custody.domain.Located;
import org.openkitty.custody.domain.Model.Unreadable;

/**
 * The working places of the store and the files of an undertaking in them (D11). A working place is named by an opaque id
 * and never by its path. An implementation never follows a symbolic link and never reads outside the working place.
 */
public interface WorkingTrees {

  /** The working places that hold the undertaking, in a stable order. */
  List<Held> holding(String undertakingId);

  /** The regular files of the undertaking in that working place, each named relative to the undertaking's directory. */
  List<DiskFile> files(Held held);

  /** The bytes of the artefact there; empty when it is over the read cap. The name is already known to be eligible. */
  Optional<byte[]> read(Held held, String artefactId);

  /**
   * A working place that holds the undertaking. {@code directory} is the undertaking's directory as safe segments below
   * the root; {@code committed} is empty when the commit checked out does not hold the undertaking.
   */
  record Held(WorkingPlace place, Path root, String workspaceId, List<String> directory, Optional<Located> committed) {
    public Held {
      Objects.requireNonNull(place, "place");
      Objects.requireNonNull(root, "root");
      Objects.requireNonNull(workspaceId, "workspaceId");
      directory = List.copyOf(directory);
      Objects.requireNonNull(committed, "committed");
    }
  }

  /** A regular file of the undertaking in a working place. No Git blob id or hash when it could not be read that far. */
  record DiskFile(String artefactId, long size, long modifiedAtEpochMilli, Optional<String> gitBlobId, Optional<String> contentHash, Optional<Unreadable> unreadable) {
    public DiskFile {
      Objects.requireNonNull(artefactId, "artefactId");
      Objects.requireNonNull(gitBlobId, "gitBlobId");
      Objects.requireNonNull(contentHash, "contentHash");
      Objects.requireNonNull(unreadable, "unreadable");
    }
  }
}
