package org.openkitty.custody.config;

import java.util.Map;
import org.springframework.boot.context.event.ApplicationEnvironmentPreparedEvent;
import org.springframework.context.ApplicationContextInitializer;
import org.springframework.context.ApplicationListener;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.core.Ordered;
import org.springframework.core.env.ConfigurableEnvironment;
import org.springframework.core.env.MapPropertySource;
import org.springframework.core.env.MutablePropertySources;
import org.springframework.core.env.PropertySource;

/**
 * Makes LAUNCH.md's sentence true: "no property file, environment variable or --server.* key changes what it binds or
 * reads". The application's configuration is the packaged {@code application.properties} and the pin below, and nothing
 * else: the environment variables, the system properties, the command line and {@code SPRING_APPLICATION_JSON} are taken
 * out of Spring's environment before Boot reads any of them (a {@code SERVER_TOMCAT_ACCESSLOG_*} variable would otherwise
 * write the bearer token to a file, and {@code SERVER_SERVLET_CONTEXT_PATH} would move the routes).
 *
 * <p>It runs twice: first of all listeners when the environment is prepared, and again as the context is initialized, in
 * case anything added a source in between.
 */
final class ConfigPin implements ApplicationListener<ApplicationEnvironmentPreparedEvent>, ApplicationContextInitializer<ConfigurableApplicationContext>, Ordered {

  static final String LOOPBACK = "127.0.0.1";

  private static final String PIN = "custodyConfigPin";
  private static final String PACKAGED = "classpath:/application.properties";

  @Override
  public int getOrder() {
    return Ordered.HIGHEST_PRECEDENCE;
  }

  @Override
  public void onApplicationEvent(ApplicationEnvironmentPreparedEvent event) {
    pin(event.getEnvironment());
  }

  @Override
  public void initialize(ConfigurableApplicationContext context) {
    pin(context.getEnvironment());
  }

  private static void pin(ConfigurableEnvironment environment) {
    MutablePropertySources sources = environment.getPropertySources();
    for (PropertySource<?> source : sources.stream().toList()) {
      if (!admitted(source)) {
        sources.remove(source.getName());
      }
    }
    if (!sources.contains(PIN)) {
      sources.addFirst(
          new MapPropertySource(
              PIN,
              Map.of(
                  "spring.config.location", PACKAGED,
                  "spring.config.additional-location", "",
                  "spring.config.import", "",
                  "spring.profiles.active", "",
                  "server.address", LOOPBACK,
                  "server.port", "0")));
    }
  }

  /** The pin, the packaged file, and Boot's own view over the sources (which holds no values of its own). */
  private static boolean admitted(PropertySource<?> source) {
    String name = source.getName();
    return name.equals(PIN) || name.equals("configurationProperties") || name.contains("class path resource [application.properties]");
  }
}
