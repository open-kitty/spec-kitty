package org.openkitty.custody.application.port.in;

import java.util.Objects;
import java.util.Optional;
import org.openkitty.custody.domain.CustodyException;
import org.openkitty.custody.domain.CustodyException.Code;
import org.openkitty.custody.domain.Model.ArtefactListing;
import org.openkitty.custody.domain.Model.Content;
import org.openkitty.custody.domain.Model.ExpectationListing;
import org.openkitty.custody.domain.Model.RevisionPage;
import org.openkitty.custody.domain.Model.RevisionReceipt;
import org.openkitty.custody.domain.Model.RevisionRequest;
import org.openkitty.custody.domain.Model.WriteTargets;
import org.openkitty.custody.domain.Model.UndertakingDetail;
import org.openkitty.custody.domain.Model.UndertakingPage;
import org.openkitty.custody.domain.Model.WorkspaceListing;

/**
 * Undertaking custody, as its consumers use it: which undertakings the store holds, which artefacts each holds, what an
 * artefact says now or at a revision, and which revisions it has; and, only in a service started with writes,
 * {@link #record recording a revision}. Every other method reads and changes nothing. Every refusal is a
 * {@link CustodyException}.
 */
public interface UndertakingCustody {

  /**
   * Whether working drafts are served. When they are not, {@link #workspaces} and every request that names a workspace
   * are refused with {@code working_drafts_disabled}, and no file of a working tree is opened, listed or examined.
   */
  boolean workingDrafts();

  /**
   * One page of undertakings, newest identity first; {@code cursor} is the {@code next} of the page before. With a
   * {@code handle}, only the undertakings that handle names, every one of them: several is an answer, and so is none.
   */
  UndertakingPage undertakings(int pageSize, Optional<String> cursor, Optional<String> handle);

  UndertakingDetail undertaking(String undertakingId);

  ArtefactListing artefacts(String undertakingId, Selector selector);

  /**
   * What the definition the undertaking recorded expects it to hold, at the current source, a ref or a revision. Read from
   * the undertaking's own material at that source and from no other definition. A workspace is refused.
   */
  ExpectationListing expectations(String undertakingId, Selector selector);

  Content content(String undertakingId, String artefactId, Selector selector);

  /**
   * One page of the commits that changed the artefact, newest first, in the history of the current source, of a ref or of
   * a revision; {@code after} is the {@code next} of the page before. A workspace has no revisions and is refused.
   */
  RevisionPage revisions(String undertakingId, String artefactId, Selector selector, int limit, Optional<String> after);

  WorkspaceListing workspaces(String undertakingId);

  /** Whether this instance records revisions at all. When it does not, {@link #record} is refused with {@code writes_disabled}. */
  boolean writes();

  /**
   * Where this instance accepts a revision, read with the refs now: nowhere when it was started without writes, or when it
   * protects the default branch and cannot tell which branch that is; else every local branch that is not protected and is
   * no other name for a branch. It says where {@link #record} is not refused outright, not that it will succeed.
   */
  WriteTargets writeTargets();

  /**
   * Records one revision of the undertaking on the local branch the request names: a commit whose parent is the revision
   * the consumer read, by compare-and-swap on the branch's tip. The consumer names the branch; custody does not decide
   * where material belongs. Refused with {@code writes_disabled} unless the service was started with writes; refused, with
   * nothing changed, when the branch is protected, is not at the expected revision, does not hold the undertaking exactly
   * once, or when an artefact is not eligible or not writable. Once it returns the revision exists; what the receipt says
   * of working places is what became of their files, and never makes the revision less recorded.
   */
  RevisionReceipt record(String undertakingId, RevisionRequest request);

  /** Which of {@code ref}, {@code revision} and {@code workspace} a request named; at most one. */
  record Selector(Optional<String> ref, Optional<String> revision, Optional<String> workspace) {

    public static final Selector CURRENT = new Selector(Optional.empty(), Optional.empty(), Optional.empty());

    public Selector {
      Objects.requireNonNull(ref, "ref");
      Objects.requireNonNull(revision, "revision");
      Objects.requireNonNull(workspace, "workspace");
      if (ref.stream().count() + revision.stream().count() + workspace.stream().count() > 1) {
        throw CustodyException.of(Code.SELECTOR_CONFLICT, "name at most one of ref, revision and workspace");
      }
    }

  }
}
