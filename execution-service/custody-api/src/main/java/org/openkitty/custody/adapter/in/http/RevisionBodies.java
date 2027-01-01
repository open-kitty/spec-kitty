package org.openkitty.custody.adapter.in.http;

import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import org.openkitty.custody.domain.CustodyException;
import org.openkitty.custody.domain.CustodyException.Code;
import org.openkitty.custody.domain.Model.ArtefactWrite;
import org.openkitty.custody.domain.Model.Author;
import org.openkitty.custody.domain.Model.OnDraft;
import org.openkitty.custody.domain.Model.RevisionRequest;
import tools.jackson.core.JacksonException;
import tools.jackson.core.StreamReadFeature;
import tools.jackson.databind.DeserializationFeature;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * The body of a request to record a revision (the contract's {@code RevisionRequest}), read strictly: one JSON object,
 * only the members the contract names, each of the type it names, none twice. What a member may say (its length, its
 * characters, whether the artefact may be written) is the custody rules' to judge, not this class's.
 */
final class RevisionBodies {

  /** The most bytes of a request body that are read. An artefact is at most 2 MiB; a request may carry several. */
  static final int MAX_BODY_BYTES = 8 * 1024 * 1024;

  private static final JsonMapper STRICT =
      JsonMapper.builder().enable(StreamReadFeature.STRICT_DUPLICATE_DETECTION).enable(DeserializationFeature.FAIL_ON_TRAILING_TOKENS).build();

  private static final Set<String> REQUEST = Set.of("ref", "expectedRevision", "message", "body", "author", "workspace", "onDraft", "changes");
  private static final Set<String> AUTHOR = Set.of("name", "email");
  private static final Set<String> CHANGE = Set.of("artefact", "content", "fromWorkspace");

  private RevisionBodies() {}

  /** The whole body, or the refusal of one that is over the bound; nothing past the bound is kept. */
  static byte[] read(InputStream in, long declaredLength) throws IOException {
    if (declaredLength > MAX_BODY_BYTES) {
      throw tooLarge();
    }
    byte[] body = in.readNBytes(MAX_BODY_BYTES + 1);
    if (body.length > MAX_BODY_BYTES) {
      throw tooLarge();
    }
    return body;
  }

  private static CustodyException tooLarge() {
    return CustodyException.of(Code.REQUEST_TOO_LARGE, "the request is over " + MAX_BODY_BYTES / (1024 * 1024) + " MiB; record the artefacts in more than one revision");
  }

  private static CustodyException invalid(String detail) {
    return CustodyException.of(Code.REQUEST_INVALID, detail);
  }

  static RevisionRequest parse(byte[] body) {
    JsonNode root;
    try {
      root = STRICT.readTree(body);
    } catch (JacksonException unreadable) {
      throw invalid("the body is one JSON document, with no member given twice");
    }
    object(root, "the body", REQUEST);
    JsonNode author = root.get("author");
    object(author, "author", AUTHOR);
    JsonNode changes = root.get("changes");
    if (changes == null || !changes.isArray()) {
      throw invalid("changes is a list");
    }
    List<ArtefactWrite> writes = new ArrayList<>();
    for (JsonNode change : changes) {
      object(change, "a change", CHANGE);
      JsonNode fromWorkspace = change.get("fromWorkspace");
      if (fromWorkspace != null && !fromWorkspace.isBoolean()) {
        throw invalid("fromWorkspace is true or false");
      }
      writes.add(new ArtefactWrite(text(change, "artefact").orElseThrow(() -> invalid("a change names its artefact")), text(change, "content"), fromWorkspace != null && fromWorkspace.booleanValue()));
    }
    return new RevisionRequest(
        required(root, "ref"),
        required(root, "expectedRevision"),
        required(root, "message"),
        text(root, "body"),
        new Author(required(author, "name"), required(author, "email")),
        text(root, "workspace"),
        text(root, "onDraft").map(RevisionBodies::onDraft).orElse(OnDraft.REFUSE),
        writes);
  }

  private static OnDraft onDraft(String given) {
    for (OnDraft known : OnDraft.values()) {
      if (known.wire().equals(given)) {
        return known;
      }
    }
    throw invalid("onDraft is refuse or leave");
  }

  private static void object(JsonNode node, String what, Set<String> members) {
    if (node == null || !node.isObject()) {
      throw invalid(what + " is a JSON object");
    }
    for (String name : node.propertyNames()) {
      if (!members.contains(name)) {
        throw invalid(what + " has a member the contract does not name");
      }
    }
  }

  private static String required(JsonNode object, String name) {
    return text(object, name).orElseThrow(() -> invalid(name + " is required"));
  }

  /** A member that is text; empty when it is absent. Null is not absent: it is refused. */
  private static Optional<String> text(JsonNode object, String name) {
    JsonNode value = object.get(name);
    if (value == null) {
      return Optional.empty();
    }
    if (!value.isString()) {
      throw invalid(name + " is text");
    }
    return Optional.of(value.stringValue());
  }
}
