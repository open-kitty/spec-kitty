package org.openkitty.custody.adapter.in.http;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import org.openkitty.custody.adapter.in.http.Hrefs.Pin;
import org.openkitty.custody.application.port.in.UndertakingCustody.Selector;
import org.openkitty.custody.domain.Model.Artefact;
import org.openkitty.custody.domain.Model.ArtefactListing;
import org.openkitty.custody.domain.Model.Change;
import org.openkitty.custody.domain.Model.DefinitionProvenance;
import org.openkitty.custody.domain.Model.DefinitionRecord;
import org.openkitty.custody.domain.Model.Draft;
import org.openkitty.custody.domain.Model.Expectation;
import org.openkitty.custody.domain.Model.ExpectationListing;
import org.openkitty.custody.domain.HandleLadder;
import org.openkitty.custody.domain.Model.HandleAsked;
import org.openkitty.custody.domain.Model.Holder;
import org.openkitty.custody.domain.Model.MaterialState;
import org.openkitty.custody.domain.Model.BroughtPlace;
import org.openkitty.custody.domain.Model.RecordedArtefact;
import org.openkitty.custody.domain.Model.Revision;
import org.openkitty.custody.domain.Model.RevisionReceipt;
import org.openkitty.custody.domain.Model.WriteTargets;
import org.openkitty.custody.domain.Model.RevisionPage;
import org.openkitty.custody.domain.Model.Source;
import org.openkitty.custody.domain.Model.UndertakingDetail;
import org.openkitty.custody.domain.Model.UndertakingPage;
import org.openkitty.custody.domain.Model.UndertakingSummary;
import org.openkitty.custody.domain.Model.Wire;
import org.openkitty.custody.domain.Model.Workspace;
import org.openkitty.custody.domain.Model.WorkspaceListing;
import org.openkitty.custody.launch.BuildIdentity;

/**
 * The JSON shapes of the contract, written by hand so each key is present, null or absent exactly as its schema says, with
 * the links of each resource ({@code _links}). The domain's answers come in; maps go out; nothing of this goes back in.
 */
final class Bodies {

  private static final String LINKS = "_links";
  private static final String SELF = "self";
  private static final String ARTEFACTS = "artefacts";
  private static final String CONTENT = "content";
  private static final String UNDERTAKING = "undertaking";
  private static final String EXPECTATIONS = "expectations";
  private static final String TEMPLATE = "template";
  private static final String RECORD_REVISION = "record-revision";
  private static final String REVISIONS = "revisions";

  private Bodies() {}

  /** A key that is always present and null when there is nothing to say. */
  private static <T> Object orNull(Optional<T> value) {
    return value.<Object>map(present -> present instanceof Wire wire ? wire.wire() : present).orElse(null);
  }

  private static Map<String, Object> links() {
    return new LinkedHashMap<>();
  }

  static Map<String, Object> build(BuildIdentity build) {
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("version", build.version());
    body.put("commit_sha", build.commitSha());
    body.put("build_date", build.buildDate());
    return body;
  }

  static Map<String, Object> root(BuildIdentity build, boolean workingDrafts, boolean writes) {
    Map<String, Object> links = links();
    links.put(SELF, Hrefs.link(Hrefs.root()));
    links.put("undertakings", Hrefs.link(Hrefs.undertakings()));
    links.put("undertakings-by-handle", Hrefs.template(Hrefs.undertakingsByHandle()));
    links.put("handshake", Hrefs.link(Hrefs.service("handshake")));
    links.put("health", Hrefs.link(Hrefs.service("health")));
    links.put("build", Hrefs.link(Hrefs.service("build")));
    links.put("service-desc", Hrefs.link(Hrefs.service("openapi.yaml")));
    Map<String, Object> body = new LinkedHashMap<>();
    Map<String, Object> capabilities = new LinkedHashMap<>();
    capabilities.put("workingDrafts", workingDrafts);
    capabilities.put("writes", writes);
    body.put("build", build(build));
    body.put("capabilities", capabilities);
    body.put(LINKS, links);
    return body;
  }

  static Map<String, Object> holder(String undertakingId, Holder holder) {
    Map<String, Object> links = links();
    if (holder.readable()) {
      links.put(ARTEFACTS, Hrefs.link(Hrefs.artefacts(undertakingId, Pin.ref(holder.ref()))));
    }
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("ref", holder.ref());
    body.put("revision", holder.revision());
    body.put("current", holder.current());
    body.put(LINKS, links);
    return body;
  }

  static Map<String, Object> source(Source source) {
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("state", source.state().wire());
    body.put("revision", source.revision());
    body.put("committedAt", source.committedAt());
    body.put("ref", orNull(source.ref()));
    body.put("selection", source.selection().wire());
    source.workspace().ifPresent(workspace -> body.put("workspace", workspace));
    return body;
  }

  /**
   * {@code workingDrafts}: whether the service reads working places; when it does not, nothing links to one.
   * {@code targets}: where it accepts a revision; the link to record one is there only when it would not be refused outright.
   */
  static Map<String, Object> summary(UndertakingSummary summary, boolean workingDrafts, WriteTargets targets) {
    String id = summary.undertakingId();
    Map<String, Object> links = links();
    links.put(SELF, Hrefs.link(Hrefs.undertaking(id)));
    // An ambiguous undertaking has no current artefacts; its holders each link to their own.
    summary.source().ifPresent(resolved -> links.put(ARTEFACTS, Hrefs.link(Hrefs.artefacts(id, Pin.CURRENT))));
    summary.source().ifPresent(resolved -> links.put(EXPECTATIONS, Hrefs.link(Hrefs.expectations(id, Pin.CURRENT))));
    if (workingDrafts) {
      links.put("workspaces", Hrefs.link(Hrefs.workspaces(id)));
    }
    summary.source().filter(targets::accepts).ifPresent(writable -> links.put(RECORD_REVISION, Hrefs.link(Hrefs.recordRevision(id))));
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("undertakingId", id);
    body.put("arrangement", summary.arrangement());
    body.put("handle", summary.handle());
    body.put("title", orNull(summary.title()));
    body.put("type", orNull(summary.type()));
    body.put("createdAt", orNull(summary.createdAt()));
    body.put("resolution", summary.source().isPresent() ? "resolved" : "ambiguous");
    body.put("source", orNull(summary.source().map(Bodies::source)));
    body.put(LINKS, links);
    return body;
  }

  static Map<String, Object> detail(UndertakingDetail detail, boolean workingDrafts, WriteTargets targets) {
    Map<String, Object> body = summary(detail.summary(), workingDrafts, targets);
    Object links = body.remove(LINKS);
    body.put("holders", detail.holders().stream().map(holder -> holder(detail.summary().undertakingId(), holder)).toList());
    body.put(LINKS, links);
    return body;
  }

  static Map<String, Object> page(UndertakingPage page, int pageSize, Optional<String> cursor, boolean workingDrafts, WriteTargets targets) {
    Map<String, Object> links = links();
    Optional<String> handle = page.handle().map(HandleAsked::given);
    links.put(SELF, Hrefs.link(Hrefs.undertakings(pageSize, cursor, handle)));
    page.next().ifPresent(next -> links.put("next", Hrefs.link(Hrefs.undertakings(pageSize, Optional.of(next), handle))));
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("items", page.items().stream().map(summary -> summary(summary, workingDrafts, targets)).toList());
    body.put("incompleteRefs", page.incompleteRefs());
    body.put("next", orNull(page.next()));
    body.put("handle", orNull(page.handle().map(Bodies::handle)));
    body.put(LINKS, links);
    return body;
  }

  private static Map<String, Object> handle(HandleAsked asked) {
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("given", asked.given());
    body.put("matchedBy", orNull(asked.matchedBy().map(HandleLadder.Level::wire)));
    return body;
  }

  static Map<String, Object> listing(ArtefactListing listing, Selector asked, boolean workingDrafts, WriteTargets targets) {
    String id = listing.undertakingId();
    Map<String, Object> links = links();
    links.put(SELF, Hrefs.link(Hrefs.artefacts(id, Pin.of(asked))));
    links.put(UNDERTAKING, Hrefs.link(Hrefs.undertaking(id)));
    // Expectations are read from committed material: a working listing links to none.
    if (listing.source().state() == MaterialState.COMMITTED) {
      links.put(EXPECTATIONS, Hrefs.link(Hrefs.expectations(id, Pin.of(asked))));
    }
    if (workingDrafts) {
      links.put("workspaces", Hrefs.link(Hrefs.workspaces(id)));
    }
    // Only where a revision can be recorded: the listing was read from a local branch this instance may write.
    if (targets.accepts(listing.source())) {
      links.put(RECORD_REVISION, Hrefs.link(Hrefs.recordRevision(id)));
    }
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("undertakingId", id);
    body.put("source", source(listing.source()));
    body.put(ARTEFACTS, listing.artefacts().stream().map(artefact -> artefact(id, artefact, listing.source())).toList());
    body.put(LINKS, links);
    return body;
  }

  private static Map<String, Object> artefact(String undertakingId, Artefact artefact, Source source) {
    boolean working = source.state() == MaterialState.WORKING;
    Map<String, Object> links = links();
    if (artefact.unreadable().isEmpty()) {
      links.put(CONTENT, Hrefs.link(Hrefs.content(undertakingId, artefact.artefactId(), Pin.of(source))));
    }
    // A working file that was never committed has no revisions.
    if (artefact.draft().filter(Change.ADDED::equals).isEmpty()) {
      links.put(REVISIONS, Hrefs.link(Hrefs.revisions(undertakingId, artefact.artefactId(), Pin.revision(source.revision()))));
    }
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("artefactId", artefact.artefactId());
    body.put("kind", orNull(artefact.kind()));
    body.put("mediaType", artefact.mediaType());
    body.put("size", artefact.size());
    body.put("contentHash", orNull(artefact.contentHash()));
    body.put("readable", artefact.unreadable().isEmpty());
    body.put("unreadableReason", orNull(artefact.unreadable()));
    if (working) {
      body.put("draft", orNull(artefact.draft()));
    }
    body.put(LINKS, links);
    return body;
  }

  static Map<String, Object> expectations(ExpectationListing listing, Selector asked) {
    String id = listing.undertakingId();
    Pin pin = Pin.of(asked);
    Pin there = Pin.of(listing.source());
    Map<String, Object> links = links();
    links.put(SELF, Hrefs.link(Hrefs.expectations(id, pin)));
    links.put(UNDERTAKING, Hrefs.link(Hrefs.undertaking(id)));
    links.put(ARTEFACTS, Hrefs.link(Hrefs.artefacts(id, pin)));
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("undertakingId", id);
    body.put("arrangement", listing.arrangement());
    body.put("source", source(listing.source()));
    body.put("definition", orNull(listing.definition().map(definition -> definition(id, definition, there))));
    body.put(EXPECTATIONS, listing.expectations().stream().map(expectation -> expectation(id, expectation, there)).toList());
    body.put(LINKS, links);
    return body;
  }

  private static Map<String, Object> definition(String undertakingId, DefinitionRecord definition, Pin there) {
    Map<String, Object> links = links();
    if (definition.served()) {
      links.put(CONTENT, Hrefs.link(Hrefs.content(undertakingId, definition.artefactId(), there)));
    }
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("id", definition.id());
    body.put("artefactId", definition.artefactId());
    body.put("provenance", orNull(definition.provenance().map(Bodies::provenance)));
    body.put(LINKS, links);
    return body;
  }

  private static Map<String, Object> provenance(DefinitionProvenance provenance) {
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("source", orNull(provenance.source()));
    body.put("activation", orNull(provenance.activation()));
    body.put("revision", orNull(provenance.revision()));
    body.put("governanceFingerprint", orNull(provenance.governanceFingerprint()));
    body.put("sourceFingerprint", orNull(provenance.sourceFingerprint()));
    body.put("pack", orNull(provenance.pack()));
    body.put("lifecyclePack", orNull(provenance.lifecyclePack()));
    body.put("sha256", orNull(provenance.sha256()));
    return body;
  }

  private static Map<String, Object> expectation(String undertakingId, Expectation expectation, Pin there) {
    Map<String, Object> links = links();
    expectation.template().ifPresent(template -> links.put(TEMPLATE, Hrefs.link(Hrefs.content(undertakingId, template, there))));
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("key", expectation.key());
    body.put("class", orNull(expectation.category()));
    body.put("pathPattern", expectation.pathPattern());
    body.put("blocking", expectation.blocking());
    body.put("step", orNull(expectation.step()));
    body.put("direction", orNull(expectation.direction()));
    body.put(TEMPLATE, orNull(expectation.template()));
    body.put("held", expectation.held());
    body.put("heldTruncated", expectation.heldTruncated());
    body.put(LINKS, links);
    return body;
  }

  static Map<String, Object> revisions(RevisionPage page, Selector asked, int limit, Optional<String> after) {
    String id = page.undertakingId();
    Pin pin = Pin.of(asked);
    Map<String, Object> links = links();
    links.put(SELF, Hrefs.link(Hrefs.revisions(id, page.artefactId(), pin, limit, after)));
    page.next().ifPresent(next -> links.put("next", Hrefs.link(Hrefs.revisions(id, page.artefactId(), pin, limit, Optional.of(next)))));
    links.put(UNDERTAKING, Hrefs.link(Hrefs.undertaking(id)));
    links.put("up", Hrefs.link(Hrefs.artefacts(id, pin)));
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("undertakingId", id);
    body.put("artefactId", page.artefactId());
    body.put("source", source(page.source()));
    body.put("items", page.items().stream().map(revision -> revision(id, page.artefactId(), revision)).toList());
    body.put("next", orNull(page.next()));
    body.put(LINKS, links);
    return body;
  }

  private static Map<String, Object> revision(String undertakingId, String artefactId, Revision revision) {
    Pin then = Pin.revision(revision.revision());
    Map<String, Object> links = links();
    if (revision.held()) {
      links.put(ARTEFACTS, Hrefs.link(Hrefs.artefacts(undertakingId, then)));
    }
    if (revision.held() && revision.change() != Change.DELETED && revision.contentHash().isPresent()) {
      links.put(CONTENT, Hrefs.link(Hrefs.content(undertakingId, artefactId, then)));
    }
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("revision", revision.revision());
    body.put("committedAt", revision.committedAt());
    revision.authoredAt().ifPresent(at -> body.put("authoredAt", at));
    revision.author().ifPresent(author -> body.put("author", author));
    body.put("summary", revision.summary());
    body.put("change", revision.change().wire());
    body.put("contentHash", orNull(revision.contentHash()));
    body.put("size", orNull(revision.size()));
    body.put(LINKS, links);
    return body;
  }

  static Map<String, Object> workspaces(WorkspaceListing listing) {
    String id = listing.undertakingId();
    Map<String, Object> links = links();
    links.put(SELF, Hrefs.link(Hrefs.workspaces(id)));
    if (listing.onABranch()) {
      links.put(UNDERTAKING, Hrefs.link(Hrefs.undertaking(id)));
    }
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("undertakingId", id);
    body.put("workspaces", listing.workspaces().stream().map(workspace -> workspace(id, workspace)).toList());
    body.put(LINKS, links);
    return body;
  }

  private static Map<String, Object> workspace(String undertakingId, Workspace workspace) {
    Pin there = Pin.workspace(workspace.workspaceId());
    Map<String, Object> links = links();
    links.put(ARTEFACTS, Hrefs.link(Hrefs.artefacts(undertakingId, there)));
    List<Map<String, Object>> drafts = workspace.drafts().stream().map(draft -> draft(undertakingId, draft, there)).toList();
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("workspaceId", workspace.workspaceId());
    body.put("ref", orNull(workspace.ref()));
    body.put("revision", workspace.revision());
    body.put("drafts", drafts);
    body.put(LINKS, links);
    return body;
  }

  private static Map<String, Object> draft(String undertakingId, Draft draft, Pin there) {
    Map<String, Object> links = links();
    if (draft.change() != Change.DELETED) {
      links.put(CONTENT, Hrefs.link(Hrefs.content(undertakingId, draft.artefactId(), there)));
    }
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("artefactId", draft.artefactId());
    body.put("change", draft.change().wire());
    body.put("modifiedAt", orNull(draft.modifiedAt()));
    body.put(LINKS, links);
    return body;
  }

  /** The receipt of a recorded revision: everything it links to is pinned to the new revision. */
  static Map<String, Object> receipt(RevisionReceipt receipt) {
    String id = receipt.undertakingId();
    Pin there = Pin.revision(receipt.revision());
    Map<String, Object> links = links();
    links.put(UNDERTAKING, Hrefs.link(Hrefs.undertaking(id)));
    links.put(ARTEFACTS, Hrefs.link(Hrefs.artefacts(id, there)));
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("undertakingId", id);
    body.put("ref", receipt.ref());
    body.put("revision", receipt.revision());
    body.put("previousRevision", receipt.previousRevision());
    body.put("committedAt", receipt.committedAt());
    body.put(ARTEFACTS, receipt.artefacts().stream().map(artefact -> recorded(id, artefact, there)).toList());
    body.put("workingPlaces", receipt.workingPlaces().stream().map(Bodies::brought).toList());
    body.put(LINKS, links);
    return body;
  }

  private static Map<String, Object> recorded(String undertakingId, RecordedArtefact artefact, Pin there) {
    Map<String, Object> links = links();
    links.put(CONTENT, Hrefs.link(Hrefs.content(undertakingId, artefact.artefactId(), there)));
    links.put(REVISIONS, Hrefs.link(Hrefs.revisions(undertakingId, artefact.artefactId(), there)));
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("artefactId", artefact.artefactId());
    body.put("contentHash", artefact.contentHash());
    body.put("size", artefact.size());
    body.put("change", artefact.change().wire());
    body.put(LINKS, links);
    return body;
  }

  private static Map<String, Object> brought(BroughtPlace place) {
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("workspaceId", place.workspaceId());
    body.put(
        ARTEFACTS,
        place.artefacts().stream()
            .map(
                artefact -> {
                  Map<String, Object> one = new LinkedHashMap<>();
                  one.put("artefactId", artefact.artefactId());
                  one.put("outcome", artefact.outcome().wire());
                  return one;
                })
            .toList());
    return body;
  }
}
