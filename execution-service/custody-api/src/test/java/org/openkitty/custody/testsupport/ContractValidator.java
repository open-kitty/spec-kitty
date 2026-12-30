package org.openkitty.custody.testsupport;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.fail;

import com.networknt.schema.Error;
import com.networknt.schema.InputFormat;
import com.networknt.schema.Schema;
import com.networknt.schema.SchemaLocation;
import com.networknt.schema.SchemaRegistry;
import com.networknt.schema.SchemaRegistryConfig;
import com.networknt.schema.SpecificationVersion;
import java.io.IOException;
import java.io.InputStream;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.atomic.AtomicInteger;
import org.yaml.snakeyaml.LoaderOptions;
import org.yaml.snakeyaml.Yaml;
import org.yaml.snakeyaml.constructor.SafeConstructor;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * Checks an answer of the service against the bundled contract the service itself packages and serves: the route and
 * method must be an operation, the status one it documents, the content type one that status documents, and a JSON body
 * must satisfy the schema (JSON Schema 2020-12, formats asserted). An undocumented status, code or field fails.
 */
public final class ContractValidator {

  private static final JsonMapper JSON = JsonMapper.builder().build();
  private static final SchemaRegistry REGISTRY =
      SchemaRegistry.withDefaultDialect(SpecificationVersion.DRAFT_2020_12, builder -> builder.schemaRegistryConfig(SchemaRegistryConfig.builder().formatAssertionsEnabled(true).build()));
  private static final AtomicInteger SEQUENCE = new AtomicInteger();
  private static ContractValidator packaged;

  private final JsonNode document;
  private final Map<JsonNode, Schema> compiled = new IdentityHashMap<>();

  private ContractValidator(JsonNode document) {
    this.document = document;
  }

  /** The validator over the bundle on the class path: one for the whole run, so each schema is compiled once. */
  public static synchronized ContractValidator packaged() {
    if (packaged == null) {
      try (InputStream in = ContractValidator.class.getResourceAsStream("/contract/openapi.yaml")) {
        assertThat(in).as("the bundled contract is packaged").isNotNull();
        packaged = new ContractValidator(tree(new String(in.readAllBytes(), StandardCharsets.UTF_8)));
      } catch (IOException e) {
        throw new UncheckedIOException(e);
      }
    }
    return packaged;
  }

  /** A file of the contract module that no route reaches, such as {@code schemas/EndpointFile.yaml}. It must hold no {@code $ref}. */
  public static JsonNode moduleFile(String relative) {
    try {
      return tree(Files.readString(Path.of(System.getProperty("custody.contractModule")).resolve(relative), StandardCharsets.UTF_8));
    } catch (IOException e) {
      throw new UncheckedIOException(e);
    }
  }

  private static JsonNode tree(String yaml) {
    return JSON.valueToTree(new Yaml(new SafeConstructor(new LoaderOptions())).load(yaml));
  }

  public JsonNode document() {
    return document;
  }

  /** What a schema finds wrong with a JSON text; empty when it conforms. */
  public List<String> errors(JsonNode schema, String json) {
    Schema validator;
    synchronized (compiled) {
      validator = compiled.computeIfAbsent(schema, node -> REGISTRY.getSchema(SchemaLocation.of("urn:custody:schema-" + SEQUENCE.getAndIncrement()), node));
    }
    return validator.validate(json, InputFormat.JSON).stream().map(Error::toString).toList();
  }

  /** The path item whose template the path matches, with the template; the path is the part after {@code /api/v1}, without a query. */
  private Optional<Map.Entry<String, JsonNode>> pathItem(String path) {
    String[] asked = segments(path);
    for (Map.Entry<String, JsonNode> entry : document.get("paths").properties()) {
      String[] template = segments(entry.getKey());
      boolean matches = template.length == asked.length;
      for (int i = 0; matches && i < template.length; i++) {
        matches = template[i].startsWith("{") ? !asked[i].isEmpty() : template[i].equals(asked[i]);
      }
      if (matches) {
        return Optional.of(entry);
      }
    }
    return Optional.empty();
  }

  private static String[] segments(String path) {
    String trimmed = path.replaceAll("^/+|/+$", "");
    return trimmed.isEmpty() ? new String[0] : trimmed.split("/", -1);
  }

  private JsonNode problemSchema() {
    return document.get("paths").get("/undertakings").get("get").get("responses").get("400").get("content").get("application/problem+json").get("schema");
  }

  /**
   * Fails unless the answer is one the contract documents.
   *
   * @param target the request target after {@code /api/v1}, with or without its query
   */
  public void check(String method, String target, int status, Optional<String> contentType, String body) {
    String path = target.contains("?") ? target.substring(0, target.indexOf('?')) : target;
    String what = method + " " + path + " -> " + status;
    String mediaType = contentType.map(value -> value.split(";", 2)[0].trim().toLowerCase(Locale.ROOT)).orElse("");
    Optional<JsonNode> operation = pathItem(path).map(Map.Entry::getValue).map(item -> item.get(method.toLowerCase(Locale.ROOT)));
    if (operation.isEmpty()) {
      // No operation of the contract: the service says so with a problem, and says nothing else.
      assertThat(status).as(what + ": a route or method the contract does not define").isIn(400, 401, 403, 404, 405, 503);
      assertThat(mediaType).as(what).isEqualTo("application/problem+json");
      assertThat(errors(problemSchema(), body)).as(what + ": " + body).isEmpty();
      return;
    }
    JsonNode response = operation.get().get("responses").get(Integer.toString(status));
    if (response == null) {
      fail(what + ": the contract documents no such status for this operation; body: " + body);
      return;
    }
    JsonNode content = response.get("content");
    if (content == null) {
      assertThat(body).as(what + ": the contract documents no body").isEmpty();
      return;
    }
    JsonNode media = content.get(mediaType);
    if (media == null) {
      fail(what + ": the contract documents no content type " + mediaType + " for this status");
      return;
    }
    if (mediaType.equals("application/json") && !target.contains("/artefacts/content") || mediaType.equals("application/problem+json")) {
      assertThat(errors(media.get("schema"), body)).as(what + ": " + body).isEmpty();
    }
  }
}
