package org.openkitty.custody;

import java.nio.file.Path;
import java.util.Map;
import java.util.Optional;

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

  /** What a definition calls an artefact; null when it declares none. */
  @FunctionalInterface
  interface Kinds {
    Kinds NONE = artefactId -> null;

    String kindOf(String artefactId);
  }

  /** The undertaking's own record at one state. Every field but the handle may be null. */
  record UndertakingRecord(String handle, String title, String type, String createdAt, String recordedBranch, String recordedTarget) {}

  /** One state of an undertaking: where its directory is and what it holds. Two holders with equal states hold the same material. */
  final class Located {
    private final String path;
    private final String treeId;
    private final UndertakingRecord record;

    public Located(String path, String treeId, UndertakingRecord record) {
      this.path = path;
      this.treeId = treeId;
      this.record = record;
    }

    /** The directory's path in the commit, with forward slashes. */
    public String path() {
      return path;
    }

    public String treeId() {
      return treeId;
    }

    public UndertakingRecord record() {
      return record;
    }

    @Override
    public boolean equals(Object other) {
      return other instanceof Located that && treeId.equals(that.treeId) && path.equals(that.path);
    }

    @Override
    public int hashCode() {
      return treeId.hashCode() * 31 + path.hashCode();
    }
  }
}
