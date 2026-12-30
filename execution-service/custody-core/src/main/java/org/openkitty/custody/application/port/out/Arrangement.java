package org.openkitty.custody.application.port.out;

import java.nio.file.Path;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import org.openkitty.custody.domain.Located;

/**
 * How one kind of undertaking is laid out in the material store. Every piece of knowledge about where an arrangement keeps
 * its undertakings, its record and its definition lives behind this port; the custody rules know none of it.
 */
public interface Arrangement {

  /** The contract's name of the arrangement, such as {@code mission}. */
  String name();

  /**
   * The undertakings a commit holds, by identity. Empty when the commit holds none; {@link MaterialStore.MaterialMissing}
   * when it cannot be read. An identity it holds twice is answered with one of the two, and is in {@link #contestedAt}.
   */
  Map<String, Located> undertakingsAt(String commitId);

  /** The identities more than one directory of a commit claims: which of them is the undertaking cannot be told. */
  Set<String> contestedAt(String commitId);

  /**
   * The directories of a commit whose record is there and cannot be understood (damaged, or over the read cap): which
   * undertaking each holds, if any, is not known. A record that names no identity is not one of them.
   */
  Set<String> unidentifiedAt(String commitId);

  /** Why the arrangement withholds an artefact that is otherwise eligible (another service's record); empty when it does not. */
  Optional<String> withheld(String artefactId);

  /** What the undertaking's recorded definition calls its artefacts, read from the undertaking's own tree. */
  Kinds kindsOf(String undertakingTreeId);

  /** The undertaking's directory in a working tree, relative to its root, when exactly one directory on disk holds the identity. */
  Optional<String> locateOnDisk(Path workingTreeRoot, String undertakingId);

  /** What a definition calls an artefact; empty when it declares none. */
  @FunctionalInterface
  interface Kinds {
    Kinds NONE = artefactId -> Optional.empty();

    Optional<String> kindOf(String artefactId);
  }
}
