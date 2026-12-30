package org.openkitty.custody.api;

import jakarta.servlet.DispatcherType;
import java.io.IOException;
import java.io.InputStream;
import java.net.InetAddress;
import java.nio.charset.StandardCharsets;
import java.util.EnumSet;
import java.util.Properties;
import java.util.function.IntConsumer;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.openkitty.custody.Custody;
import org.openkitty.custody.api.http.RequestGuardFilter;
import org.openkitty.custody.api.launch.Launcher;
import org.openkitty.custody.api.launch.Launcher.Launch;
import org.openkitty.custody.api.launch.Launcher.Prepared;
import org.openkitty.custody.api.launch.ServiceRuntime;
import org.openkitty.custody.mission.MissionLayout;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.tomcat.TomcatWebServer;
import org.springframework.boot.web.server.context.WebServerInitializedEvent;
import org.springframework.boot.web.servlet.FilterRegistrationBean;
import org.springframework.context.ApplicationListener;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.context.annotation.Bean;
import tools.jackson.databind.json.JsonMapper;

/** The deployable of LAUNCH.md: {@code java -jar undertaking-custody-api-<version>.jar serve --root ... --state-dir ...}. */
@SpringBootApplication
public class CustodyApplication {

  public static final String CONTRACT_RESOURCE = "contract/openapi.yaml";

  public static void main(String[] args) {
    Prepared prepared = Launcher.prepare(args, System.err);
    if (prepared.launch().isEmpty()) {
      System.exit(prepared.exitCode());
      return;
    }
    ServiceRuntime runtime = runtime(prepared.launch().get(), System::exit, Runtime.getRuntime()::halt);
    // Registered before anything is published: SIGTERM ends the service as a shutdown request does, and the process
    // exits 0 (LAUNCH.md). After a shutdown request or the idle timeout the end has already run, and this only confirms
    // the exit code.
    Runtime.getRuntime()
        .addShutdownHook(
            Thread.ofPlatform()
                .name(Launcher.PROGRAM + "-signal")
                .unstarted(() -> Runtime.getRuntime().halt(runtime.end())));
    try {
      start(runtime);
    } catch (RuntimeException e) {
      System.err.println(Launcher.PROGRAM + ": the service cannot start (" + rootCause(e) + ")");
      runtime.failed();
      System.exit(Launcher.EXIT_FAILURE);
    }
  }

  public static ServiceRuntime runtime(Launch launch, IntConsumer exit, IntConsumer halt) {
    return new ServiceRuntime(launch, serviceVersion(), contractVersion(), exit, halt);
  }

  private static String rootCause(Throwable failure) {
    Throwable cause = failure;
    while (cause.getCause() != null) {
      cause = cause.getCause();
    }
    return cause instanceof EndpointUnpublished ? cause.getMessage() : cause.getClass().getSimpleName();
  }

  /** Starts the application for a runtime and returns once the endpoint file is published. */
  public static ServiceRuntime start(ServiceRuntime runtime) {
    SpringApplication application = new SpringApplication(CustodyApplication.class);
    application.setRegisterShutdownHook(false);
    application.setAddCommandLineProperties(false);
    ConfigPin pin = new ConfigPin();
    application.addListeners(pin);
    application.addInitializers(pin, context -> context.getBeanFactory().registerSingleton("serviceRuntime", runtime));
    ConfigurableApplicationContext context = application.run();
    runtime.closeWith(context::close);
    return runtime;
  }

  static final class EndpointUnpublished extends RuntimeException {
    private static final long serialVersionUID = 1L;

    EndpointUnpublished(String message) {
      super(message);
    }
  }

  @Bean
  Custody custody(ServiceRuntime runtime) {
    return new Custody(runtime.launch().store(), new MissionLayout(runtime.launch().store()));
  }

  /** When the server is bound: refuse any binding but loopback, then publish the endpoint file. */
  @Bean
  ApplicationListener<WebServerInitializedEvent> whenBound(ServiceRuntime runtime) {
    return event -> {
      if (event.getWebServer() instanceof TomcatWebServer tomcat
          && !(tomcat.getTomcat().getConnector().getProperty("address") instanceof InetAddress address && address.isLoopbackAddress())) {
        throw new EndpointUnpublished("the connector is not bound to " + ConfigPin.LOOPBACK + " only");
      }
      try {
        runtime.bound(event.getWebServer().getPort());
      } catch (IOException e) {
        throw new EndpointUnpublished("the endpoint file cannot be published (" + e.getClass().getSimpleName() + ")");
      }
    };
  }

  @Bean
  FilterRegistrationBean<RequestGuardFilter> requestGuard(ServiceRuntime runtime, JsonMapper mapper) {
    FilterRegistrationBean<RequestGuardFilter> registration = new FilterRegistrationBean<>(new RequestGuardFilter(runtime, mapper));
    registration.setOrder(Integer.MIN_VALUE);
    registration.setDispatcherTypes(EnumSet.of(DispatcherType.REQUEST));
    registration.addUrlPatterns("/*");
    return registration;
  }

  static String serviceVersion() {
    try (InputStream in = CustodyApplication.class.getClassLoader().getResourceAsStream("custody-build.properties")) {
      Properties properties = new Properties();
      if (in != null) {
        properties.load(in);
      }
      return properties.getProperty("version", "0.0.0-dev").trim();
    } catch (IOException e) {
      return "0.0.0-dev";
    }
  }

  /** The {@code info.version} of the packaged contract document: the one place the contract's version is written. */
  static String contractVersion() {
    try (InputStream in = CustodyApplication.class.getClassLoader().getResourceAsStream(CONTRACT_RESOURCE)) {
      if (in != null) {
        Matcher version = Pattern.compile("(?m)^info:\\R(?:  .*\\R)*?  version: *['\"]?([0-9A-Za-z.+-]+)").matcher(new String(in.readAllBytes(), StandardCharsets.UTF_8));
        if (version.find()) {
          return version.group(1);
        }
      }
    } catch (IOException e) {
      // falls through
    }
    return "0.0.0";
  }
}
