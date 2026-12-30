package org.openkitty.custody.api;

import java.util.Map;
import org.springframework.boot.context.event.ApplicationEnvironmentPreparedEvent;
import org.springframework.context.ApplicationListener;
import org.springframework.core.Ordered;
import org.springframework.core.env.MapPropertySource;

/**
 * Pins the configuration (LAUNCH.md: "no property file, environment variable or --server.* key changes what it binds or
 * reads"). It runs before Boot reads any configuration file and puts the pinned keys above every other property source:
 * the only configuration location is the packaged file, and the binding is loopback on a port the operating system picks.
 */
final class ConfigPin implements ApplicationListener<ApplicationEnvironmentPreparedEvent>, Ordered {

  static final String LOOPBACK = "127.0.0.1";

  @Override
  public int getOrder() {
    return Ordered.HIGHEST_PRECEDENCE;
  }

  @Override
  public void onApplicationEvent(ApplicationEnvironmentPreparedEvent event) {
    event
        .getEnvironment()
        .getPropertySources()
        .addFirst(
            new MapPropertySource(
                "custodyConfigPin",
                Map.of(
                    "spring.config.location", "classpath:/application.properties",
                    "spring.config.additional-location", "",
                    "spring.config.import", "",
                    "spring.profiles.active", "",
                    "server.address", LOOPBACK,
                    "server.port", "0",
                    "server.ssl.enabled", "false",
                    "server.forward-headers-strategy", "none",
                    "spring.web.resources.add-mappings", "false")));
  }
}
