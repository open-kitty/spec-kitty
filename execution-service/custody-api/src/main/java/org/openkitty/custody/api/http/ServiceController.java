package org.openkitty.custody.api.http;

import java.io.IOException;
import java.io.InputStream;
import java.util.LinkedHashMap;
import java.util.Map;
import org.openkitty.custody.api.CustodyApplication;
import org.openkitty.custody.api.launch.ServiceRuntime;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** Identity, health, shutdown and the contract document, in the shapes of Events' service-launch contract. */
@RestController
@RequestMapping("/api/v1")
class ServiceController {

  private final ServiceRuntime runtime;
  private final byte[] contract;

  ServiceController(ServiceRuntime runtime) throws IOException {
    this.runtime = runtime;
    try (InputStream in = CustodyApplication.class.getClassLoader().getResourceAsStream(CustodyApplication.CONTRACT_RESOURCE)) {
      if (in == null) {
        throw new IOException("the contract document is not packaged");
      }
      this.contract = in.readAllBytes();
    }
  }

  @GetMapping("/handshake")
  Map<String, Object> handshake() {
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("protocolVersions", ServiceRuntime.PROTOCOL_VERSIONS);
    body.put("serviceVersion", runtime.serviceVersion());
    body.put("instanceId", runtime.instanceId());
    body.put("repositoryId", runtime.launch().repositoryId());
    return body;
  }

  @GetMapping("/health")
  Map<String, Object> health() {
    Map<String, Object> body = new LinkedHashMap<>();
    body.put("status", runtime.draining() ? "draining" : "ready");
    body.put("instanceId", runtime.instanceId());
    return body;
  }

  @PostMapping("/shutdown")
  ResponseEntity<Void> shutdown() {
    runtime.stop();
    return ResponseEntity.accepted().build();
  }

  @GetMapping("/openapi.yaml")
  ResponseEntity<byte[]> contract() {
    return ResponseEntity.ok().contentType(MediaType.parseMediaType("application/yaml")).body(contract);
  }
}
