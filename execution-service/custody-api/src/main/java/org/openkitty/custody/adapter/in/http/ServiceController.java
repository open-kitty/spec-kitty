package org.openkitty.custody.adapter.in.http;

import java.io.IOException;
import java.io.InputStream;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;
import org.openkitty.custody.launch.ServiceRuntime;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RestController;

/**
 * The API root, the build identity, the contract document, and identity, health and shutdown in the shapes of Events'
 * service-launch contract.
 */
@RestController
class ServiceController {

  /** The bundled contract document, as the build packages it. */
  static final String CONTRACT_RESOURCE = "contract/openapi.yaml";

  private final ServiceRuntime runtime;
  private final byte[] contract;
  private final String contractTag;

  ServiceController(ServiceRuntime runtime) throws IOException {
    this.runtime = Objects.requireNonNull(runtime, "runtime");
    try (InputStream in = ServiceController.class.getClassLoader().getResourceAsStream(CONTRACT_RESOURCE)) {
      if (in == null) {
        throw new IOException("the contract document is not packaged");
      }
      this.contract = in.readAllBytes();
    }
    try {
      this.contractTag = "\"sha256:" + HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(contract)) + "\"";
    } catch (NoSuchAlgorithmException e) {
      throw new IllegalStateException("SHA-256 is a required JDK algorithm", e);
    }
  }

  /** The root is served with and without the trailing slash, so a client that drops it still starts here. */
  @GetMapping({Hrefs.ROOT, Hrefs.ROOT + "/"})
  Map<String, Object> root() {
    return Bodies.root(runtime.build(), runtime.launch().options().workingDrafts(), runtime.launch().options().writes());
  }

  @GetMapping(Hrefs.ROOT + "/build")
  Map<String, Object> build() {
    return Bodies.build(runtime.build());
  }

  @GetMapping(Hrefs.ROOT + "/handshake")
  Map<String, Object> handshake() {
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("protocolVersions", ServiceRuntime.PROTOCOL_VERSIONS);
    body.put("serviceVersion", runtime.build().version());
    body.put("instanceId", runtime.instanceId());
    body.put("repositoryId", runtime.launch().repositoryId());
    return body;
  }

  @GetMapping(Hrefs.ROOT + "/health")
  Map<String, Object> health() {
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("status", runtime.draining() ? "draining" : "ready");
    body.put("instanceId", runtime.instanceId());
    return body;
  }

  @PostMapping(Hrefs.ROOT + "/shutdown")
  ResponseEntity<Void> shutdown() {
    runtime.stop();
    return ResponseEntity.accepted().build();
  }

  /** The contract document, with a strong entity tag of its bytes; a client that holds it is answered 304. */
  @GetMapping(Hrefs.ROOT + "/openapi.yaml")
  ResponseEntity<byte[]> contract(@RequestHeader(value = HttpHeaders.IF_NONE_MATCH, required = false) String ifNoneMatch) {
    if (ETags.matches(ifNoneMatch, contractTag)) {
      return ResponseEntity.status(HttpStatus.NOT_MODIFIED).header(HttpHeaders.ETAG, contractTag).build();
    }
    return ResponseEntity.ok().header(HttpHeaders.ETAG, contractTag).contentType(MediaType.parseMediaType("application/yaml")).body(contract);
  }
}
