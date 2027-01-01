package org.openkitty.custody.config;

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
import org.openkitty.custody.adapter.out.git.JGitMaterialWriter;
import org.openkitty.custody.adapter.out.workingtree.WorkingFileWriter;
import org.openkitty.custody.adapter.out.workingtree.WorkingPlaces;
import org.openkitty.custody.application.Custody.Writing;
import org.openkitty.custody.launch.ServeOptions;
import java.util.Optional;
import org.openkitty.custody.application.Custody;
import org.openkitty.custody.application.port.in.UndertakingCustody;
import org.openkitty.custody.application.port.out.Arrangement;
import org.openkitty.custody.application.port.out.MaterialStore;
import org.openkitty.custody.application.port.out.MaterialWriter;
import org.openkitty.custody.application.port.out.WorkingTrees;
import org.openkitty.custody.launch.BuildIdentity;
import org.openkitty.custody.adapter.in.http.RequestGuardFilter;
import org.openkitty.custody.launch.Launcher;
import org.openkitty.custody.launch.Launcher.Launch;
import org.openkitty.custody.launch.Launcher.Prepared;
import org.openkitty.custody.launch.ServiceRuntime;
import org.openkitty.custody.adapter.out.mission.MissionLayout;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.tomcat.TomcatWebServer;
import org.springframework.boot.tomcat.servlet.TomcatServletWebServerFactory;
import org.springframework.boot.web.server.WebServerFactoryCustomizer;
import org.apache.catalina.core.StandardHost;
import java.nio.file.Path;
import org.springframework.boot.web.server.context.WebServerInitializedEvent;
import org.springframework.boot.web.servlet.FilterRegistrationBean;
import org.springframework.context.ApplicationListener;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.context.annotation.Bean;
import tools.jackson.databind.json.JsonMapper;

/** The deployable of LAUNCH.md: {@code java -jar undertaking-custody-api-<version>.jar serve --root ... --state-dir ...}. */
@SpringBootApplication(scanBasePackages = "org.openkitty.custody.adapter.in.http")
public class CustodyApplication {

  private static final String CONTRACT_RESOURCE = "contract/openapi.yaml";

  public static void main(String[] args) {
    if (Launcher.asksVersion(args)) {
      System.out.println(BuildIdentity.packaged().line());
      System.exit(Launcher.EXIT_OK);
      return;
    }
    Prepared prepared = Launcher.prepare(args, System.err);
    if (prepared.launch().isEmpty()) {
      System.exit(prepared.exitCode());
      return;
    }
    ServiceRuntime runtime = runtime(prepared.launch().get(), System::exit, Runtime.getRuntime()::halt);
    try {
      // Before anything is published: SIGTERM ends the service as a shutdown request does, and the process exits 0
      // (LAUNCH.md). No shutdown hook: those run beside JGit's own, which must not run during a write (StopSignals).
      runtime.stopOnSignals();
      start(runtime);
    } catch (RuntimeException e) {
      System.err.println(Launcher.PROGRAM + ": the service cannot start (" + rootCause(e) + ")");
      runtime.failed();
      System.exit(runtime.end());
    }
  }

  public static ServiceRuntime runtime(Launch launch, IntConsumer exit, IntConsumer halt) {
    return new ServiceRuntime(launch, BuildIdentity.packaged(), contractVersion(), exit, halt);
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
  UndertakingCustody custody(ServiceRuntime runtime) {
    MaterialStore store = runtime.launch().store();
    Arrangement arrangement = new MissionLayout(store);
    // Without the launcher's opt-in the working-tree adapter is not constructed: nothing can reach a working file.
    WorkingTrees workingTrees = runtime.launch().options().workingDrafts() ? new WorkingPlaces(store, arrangement) : WorkingTrees.DISABLED;
    // Nor is anything that can write, without the launcher's other opt-in: the port is filled by nothing, and refuses.
    ServeOptions options = runtime.launch().options();
    Optional<Writing> writing =
        options.writes()
            ? Optional.of(
                new Writing(
                    writerThatIsNotCutShort(runtime),
                    new WorkingFileWriter(WorkingPlaces.supportedAt(options.root())),
                    options.writeDefaultBranch(),
                    options.protectedRefs(),
                    Launcher.PROGRAM + " " + runtime.build().version()))
            : Optional.empty();
    return new Custody(store, arrangement, workingTrees, writing);
  }

  /** The writer, with the end of the process held off while it writes; once the process is ending it writes nothing more. */
  private static MaterialWriter writerThatIsNotCutShort(ServiceRuntime runtime) {
    MaterialWriter git = new JGitMaterialWriter(runtime.launch().store());
    return (write, gate) -> runtime.unlessEnding(() -> git.record(write, gate)).orElseThrow(() -> new MaterialWriter.Refused(MaterialWriter.Why.STORE_BUSY, null));
  }

  /**
   * The server keeps its working directory inside the state directory, where Boot would make two in the system's
   * temporary directory, and answers a request it cannot read in the contract's form.
   */
  @Bean
  WebServerFactoryCustomizer<TomcatServletWebServerFactory> serverWithinTheStateDirectory(ServiceRuntime runtime) {
    return factory -> {
      Path work = runtime.launch().directory().serverWorkDirectory();
      factory.setBaseDirectory(work.toFile());
      factory.setDocumentRoot(work.resolve("docbase").toFile());
      factory.addContextCustomizers(
          context -> {
            if (context.getParent() instanceof StandardHost host) {
              host.setErrorReportValveClass(UnreadableRequestValve.class.getName());
            }
          });
    };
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
