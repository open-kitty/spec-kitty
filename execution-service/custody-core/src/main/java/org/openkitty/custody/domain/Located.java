package org.openkitty.custody.domain;

import java.util.Objects;

/**
 * One state of an undertaking: where its directory is in a commit (forward slashes) and the tree it holds. Two holders
 * with equal states hold the same material; the record is read from that material and takes no part in equality.
 */
public final class Located {

  private final String path;
  private final String treeId;
  private final UndertakingRecord record;

  public Located(String path, String treeId, UndertakingRecord record) {
    this.path = Objects.requireNonNull(path, "path");
    this.treeId = Objects.requireNonNull(treeId, "treeId");
    this.record = Objects.requireNonNull(record, "record");
  }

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
