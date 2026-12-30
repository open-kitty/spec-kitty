package org.openkitty.custody.application.port.out;

import java.nio.file.Path;
import java.util.Map;
import java.util.Optional;
import org.openkitty.custody.domain.Located;

/**
 * How one kind of undertaking is laid out in the material store. Every piece of knowledge about where an arrangement keeps
 * its undertakings, its record and its definition lives behind this port; the custody rules know none of it.
 */
public interface Arrangement {

  /** The contract's name of the arrangement, such as {@code mission}. */
  String name();

  /** The undertakings a commit holds, by identity. Empty when the commit holds none. */
  Map<String, Located> undertakingsAt(String commitId);

  /** Why the arrangement withholds an artefact that is otherwise eligible (another service's record); empty when it does not. */
  Optional<String> withheld(String artefactId);

  /** What the undertaking's recorded definition calls its artefacts, read from the undertaking's own tree. */
  Kinds kindsOf(String undertakingTreeId);

  /** The undertaking's directory in a working tree, relative to its root, when the files on disk hold the identity. */
  Optional<String> locateOnDisk(Path workingTreeRoot, String undertakingId);

  /** What a definition calls an artefact; empty when it declares none. */
  @FunctionalInterface
  interface Kinds {
    Kinds NONE = artefactId -> Optional.empty();

    Optional<String> kindOf(String artefactId);
  }
}
