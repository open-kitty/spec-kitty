package org.openkitty.custody.domain;

import java.util.Objects;
import java.util.Optional;

/** The undertaking's own record at one state. Only the handle is always recorded. */
public record UndertakingRecord(
    String handle, Optional<String> title, Optional<String> type, Optional<String> createdAt, Optional<String> recordedBranch, Optional<String> recordedTarget) {
  public UndertakingRecord {
    Objects.requireNonNull(handle, "handle");
    Objects.requireNonNull(title, "title");
    Objects.requireNonNull(type, "type");
    Objects.requireNonNull(createdAt, "createdAt");
    Objects.requireNonNull(recordedBranch, "recordedBranch");
    Objects.requireNonNull(recordedTarget, "recordedTarget");
  }
}
