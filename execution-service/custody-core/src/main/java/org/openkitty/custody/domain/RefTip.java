package org.openkitty.custody.domain;

import java.util.Objects;

/** A branch and the commit it points at. {@code ref} is a full name: {@code refs/heads/...} or {@code refs/remotes/...}. */
public record RefTip(String ref, String commit) {
  public RefTip {
    Objects.requireNonNull(ref, "ref");
    Objects.requireNonNull(commit, "commit");
  }
}
