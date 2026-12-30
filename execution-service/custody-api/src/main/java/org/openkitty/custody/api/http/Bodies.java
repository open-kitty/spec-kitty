package org.openkitty.custody.api.http;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.openkitty.custody.Model.Artefact;
import org.openkitty.custody.Model.ArtefactListing;
import org.openkitty.custody.Model.Holder;
import org.openkitty.custody.Model.MaterialState;
import org.openkitty.custody.Model.Revision;
import org.openkitty.custody.Model.RevisionPage;
import org.openkitty.custody.Model.Source;
import org.openkitty.custody.Model.UndertakingDetail;
import org.openkitty.custody.Model.UndertakingPage;
import org.openkitty.custody.Model.UndertakingSummary;
import org.openkitty.custody.Model.WorkspaceListing;

/** The JSON shapes of the contract, written by hand so each key is present, null or absent exactly as its schema says. */
final class Bodies {

  private Bodies() {}

  static Map<String, Object> holder(Holder holder) {
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("ref", holder.ref());
    body.put("revision", holder.revision());
    body.put("current", holder.current());
    return body;
  }

  static Map<String, Object> source(Source source) {
    if (source == null) {
      return null;
    }
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("state", source.state().wire());
    body.put("revision", source.revision());
    body.put("committedAt", source.committedAt());
    body.put("ref", source.ref());
    body.put("selection", source.selection().wire());
    if (source.workspace() != null) {
      body.put("workspace", source.workspace());
    }
    return body;
  }

  static Map<String, Object> summary(UndertakingSummary summary) {
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("undertakingId", summary.undertakingId());
    body.put("arrangement", summary.arrangement());
    body.put("handle", summary.handle());
    body.put("title", summary.title());
    body.put("type", summary.type());
    body.put("createdAt", summary.createdAt());
    body.put("resolution", summary.resolved() ? "resolved" : "ambiguous");
    body.put("source", source(summary.source()));
    return body;
  }

  static Map<String, Object> detail(UndertakingDetail detail) {
    Map<String, Object> body = summary(detail.summary());
    body.put("holders", detail.holders().stream().map(Bodies::holder).toList());
    return body;
  }

  static Map<String, Object> page(UndertakingPage page) {
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("items", page.items().stream().map(Bodies::summary).toList());
    body.put("next", page.next());
    return body;
  }

  static Map<String, Object> listing(ArtefactListing listing) {
    boolean working = listing.source().state() == MaterialState.WORKING;
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("undertakingId", listing.undertakingId());
    body.put("source", source(listing.source()));
    body.put("artefacts", listing.artefacts().stream().map(artefact -> artefact(artefact, working)).toList());
    return body;
  }

  private static Map<String, Object> artefact(Artefact artefact, boolean working) {
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("artefactId", artefact.artefactId());
    body.put("kind", artefact.kind());
    body.put("mediaType", artefact.mediaType());
    body.put("size", artefact.size());
    body.put("contentHash", artefact.contentHash());
    body.put("readable", artefact.readable());
    body.put("unreadableReason", artefact.unreadableReason());
    if (working) {
      body.put("draft", artefact.draft());
    }
    return body;
  }

  static Map<String, Object> revisions(RevisionPage page) {
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("undertakingId", page.undertakingId());
    body.put("artefactId", page.artefactId());
    body.put("source", source(page.source()));
    body.put("items", page.items().stream().map(Bodies::revision).toList());
    body.put("next", page.next());
    return body;
  }

  private static Map<String, Object> revision(Revision revision) {
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("revision", revision.revision());
    body.put("committedAt", revision.committedAt());
    if (revision.authoredAt() != null) {
      body.put("authoredAt", revision.authoredAt());
    }
    if (revision.author() != null) {
      body.put("author", revision.author());
    }
    body.put("summary", revision.summary());
    body.put("change", revision.change());
    body.put("contentHash", revision.contentHash());
    body.put("size", revision.size());
    return body;
  }

  static Map<String, Object> workspaces(WorkspaceListing listing) {
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("undertakingId", listing.undertakingId());
    body.put(
        "workspaces",
        listing.workspaces().stream()
            .map(
                workspace -> {
                  Map<String, Object> entry = new LinkedHashMap<>();
                  entry.put("workspaceId", workspace.workspaceId());
                  entry.put("ref", workspace.ref());
                  entry.put("revision", workspace.revision());
                  List<Map<String, Object>> drafts =
                      workspace.drafts().stream()
                          .map(
                              draft -> {
                                Map<String, Object> item = new LinkedHashMap<>();
                                item.put("artefactId", draft.artefactId());
                                item.put("change", draft.change());
                                item.put("modifiedAt", draft.modifiedAt());
                                return item;
                              })
                          .toList();
                  entry.put("drafts", drafts);
                  return entry;
                })
            .toList());
    return body;
  }
}
