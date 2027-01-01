package org.openkitty.custody.adapter.in.http;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.junit.jupiter.api.Test;
import org.openkitty.custody.testsupport.ContractValidator;
import tools.jackson.databind.JsonNode;

/**
 * The conventions of the Events contracts, checked over the bundled document. Events lints its bundles with vacuum and
 * {@code contracts/lint/ruleset.yaml}; vacuum is not installed here, so the rules that matter are enforced in this test:
 * every non-2xx answer is a problem, every property is described, every object is closed unless it says why it is open.
 */
class ContractRulesTest {

  private static final Set<String> METHODS = Set.of("get", "put", "post", "delete", "patch", "head", "options");

  private final ContractValidator contract = ContractValidator.packaged();
  private final JsonNode document = contract.document();

  private record Operation(String name, JsonNode node) {}

  private List<Operation> operations() {
    List<Operation> operations = new ArrayList<>();
    for (Map.Entry<String, JsonNode> path : document.get("paths").properties()) {
      for (Map.Entry<String, JsonNode> method : path.getValue().properties()) {
        if (METHODS.contains(method.getKey())) {
          operations.add(new Operation(method.getKey() + " " + path.getKey(), method.getValue()));
        }
      }
    }
    return operations;
  }

  @Test
  void theBundleHoldsNoReferenceAndEveryOperationHasAUniqueIdAndATag() {
    assertThat(document.toString()).doesNotContain("\"$ref\"");
    Set<String> ids = new HashSet<>();
    for (Operation operation : operations()) {
      assertThat(operation.node().path("operationId").asString("")).as(operation.name()).isNotEmpty();
      assertThat(ids.add(operation.node().get("operationId").asString())).as(operation.name() + ": a unique operationId").isTrue();
      assertThat(operation.node().path("tags")).as(operation.name()).isNotEmpty();
    }
    assertThat(ids).isNotEmpty();
  }

  @Test
  void everyNon2xxAnswerIsAProblemAndNothingElse() {
    int checked = 0;
    for (Operation operation : operations()) {
      for (Map.Entry<String, JsonNode> response : operation.node().get("responses").properties()) {
        String status = response.getKey();
        String what = operation.name() + " -> " + status;
        if (status.startsWith("2")) {
          continue;
        }
        if (status.equals("304")) {
          // A 304 has no body (RFC 9110); Charter's contract documents it the same way.
          assertThat(response.getValue().has("content")).as(what).isFalse();
          continue;
        }
        JsonNode content = response.getValue().path("content");
        assertThat(content.propertyNames()).as(what).containsExactly("application/problem+json");
        assertThat(content.get("application/problem+json").path("schema").path("title").asString("")).as(what).isEqualTo("Problem");
        checked++;
      }
    }
    assertThat(checked).isGreaterThan(50);
  }

  @Test
  void everyPropertyIsDescribedAndEveryObjectIsClosedUnlessItSaysWhyItIsOpen() {
    List<String> undescribed = new ArrayList<>();
    List<String> open = new ArrayList<>();
    walk(document.get("paths"), "paths", undescribed, open);
    assertThat(undescribed).as("properties without a description").isEmpty();
    assertThat(open).as("objects that are neither closed nor marked x-open").isEmpty();
  }

  /** Visits every schema below a node: a node is a schema position when it sits under {@code schema}, {@code properties}, {@code items} or a composition. */
  private void walk(JsonNode node, String at, List<String> undescribed, List<String> open) {
    if (node.isArray()) {
      for (int i = 0; i < node.size(); i++) {
        walk(node.get(i), at + "/" + i, undescribed, open);
      }
      return;
    }
    if (!node.isObject()) {
      return;
    }
    boolean object = "object".equals(node.path("type").asString("")) || node.has("properties");
    if (object && !at.endsWith("/examples") && !at.contains("/examples/")) {
      boolean closed = node.path("additionalProperties").isBoolean() && !node.get("additionalProperties").asBoolean();
      if (!closed && !node.has("x-open")) {
        open.add(at);
      }
      for (Map.Entry<String, JsonNode> property : node.path("properties").properties()) {
        JsonNode schema = property.getValue();
        boolean refinement = schema.size() == 1 && (schema.has("const") || schema.has("enum"));
        if (!schema.has("description") && !refinement) {
          undescribed.add(at + "/properties/" + property.getKey());
        }
      }
    }
    for (Map.Entry<String, JsonNode> child : node.properties()) {
      if (!child.getKey().equals("examples") && !child.getKey().equals("example")) {
        walk(child.getValue(), at + "/" + child.getKey(), undescribed, open);
      }
    }
  }

  @Test
  void everyResponseSchemaHasAnExampleAndEveryExampleSatisfiesItsSchema() {
    int examples = 0;
    for (Operation operation : operations()) {
      for (Map.Entry<String, JsonNode> response : operation.node().get("responses").properties()) {
        for (Map.Entry<String, JsonNode> media : response.getValue().path("content").properties()) {
          String what = operation.name() + " -> " + response.getKey() + " " + media.getKey();
          if (!media.getKey().endsWith("json") || !media.getValue().path("schema").has("title")) {
            continue; // raw bytes: the artefact content and the contract document
          }
          JsonNode given = media.getValue().path("examples");
          assertThat(given.size()).as(what + ": at least one example").isPositive();
          for (Map.Entry<String, JsonNode> example : given.properties()) {
            assertThat(contract.errors(media.getValue().get("schema"), example.getValue().get("value").toString())).as(what + " example " + example.getKey()).isEmpty();
            examples++;
          }
        }
      }
    }
    assertThat(examples).isGreaterThan(50);
  }

  /** What a consumer sends is contract as much as what it is answered: a request body has examples, and they are valid. */
  @Test
  void everyRequestSchemaHasAnExampleAndEveryExampleSatisfiesItsSchema() {
    int examples = 0;
    for (Operation operation : operations()) {
      for (Map.Entry<String, JsonNode> media : operation.node().path("requestBody").path("content").properties()) {
        String what = operation.name() + " request " + media.getKey();
        JsonNode given = media.getValue().path("examples");
        assertThat(given.size()).as(what + ": at least one example").isPositive();
        for (Map.Entry<String, JsonNode> example : given.properties()) {
          assertThat(contract.errors(media.getValue().get("schema"), example.getValue().get("value").toString())).as(what + " example " + example.getKey()).isEmpty();
          examples++;
        }
      }
    }
    assertThat(examples).isPositive();
  }
}
