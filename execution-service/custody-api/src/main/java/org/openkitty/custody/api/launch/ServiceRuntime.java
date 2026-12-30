package org.openkitty.custody.api.launch;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.time.Duration;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.Base64;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.IntConsumer;
import org.openkitty.custody.api.launch.Launcher.Launch;

/**
 * One running instance: its identity and token, the endpoint file it publishes, and its end (LAUNCH.md "Stop"): a shutdown
 * request, the idle timeout or SIGTERM drains the reads in flight (at most 5 s), removes the endpoint file, closes the
 * application, releases the lock and exits 0.
 */
public final class ServiceRuntime {

  public static final List<Integer> PROTOCOL_VERSIONS = List.of(1);
  public static final String CONTRACT_NAME = "undertaking-custody";
  static final Duration DRAIN_BUDGET = Duration.ofSeconds(5);
  static final Duration CLOSE_BUDGET = Duration.ofSeconds(2);

  private static final char[] CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ".toCharArray();
  private static final DateTimeFormatter STARTED_AT = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ssxxx");

  private final Launch launch;
  private final String instanceId;
  private final byte[] token;
  private final String serviceVersion;
  private final String contractVersion;
  private final IntConsumer exit;

  private final AtomicBoolean draining = new AtomicBoolean();
  private final AtomicBoolean ended = new AtomicBoolean();
  private final AtomicInteger inFlight = new AtomicInteger();
  private final AtomicLong lastActivity = new AtomicLong(System.nanoTime());
  private final ScheduledExecutorService idleTicker =
      Executors.newSingleThreadScheduledExecutor(Thread.ofPlatform().name(Launcher.PROGRAM + "-idle").daemon(true).factory());
  private volatile int port = -1;
  private volatile Runnable closeApplication = () -> {};

  public ServiceRuntime(Launch launch, String serviceVersion, String contractVersion, IntConsumer exit) {
    SecureRandom random = new SecureRandom();
    byte[] secret = new byte[32];
    random.nextBytes(secret);
    this.launch = launch;
    this.instanceId = ulid(System.currentTimeMillis(), random);
    this.token = Base64.getUrlEncoder().withoutPadding().encodeToString(secret).getBytes(StandardCharsets.US_ASCII);
    this.serviceVersion = serviceVersion;
    this.contractVersion = contractVersion;
    this.exit = exit;
  }

  static String ulid(long epochMillis, SecureRandom random) {
    char[] text = new char[26];
    long time = epochMillis;
    for (int i = 9; i >= 0; i--) {
      text[i] = CROCKFORD[(int) (time & 31)];
      time >>>= 5;
    }
    for (int i = 10; i < 26; i++) {
      text[i] = CROCKFORD[random.nextInt(32)];
    }
    return new String(text);
  }

  public Launch launch() {
    return launch;
  }

  public String instanceId() {
    return instanceId;
  }

  public String serviceVersion() {
    return serviceVersion;
  }

  /** The port the service is bound to; negative until it is. */
  public int port() {
    return port;
  }

  /** Whether the presented text is the token, compared in constant time. */
  public boolean tokenMatches(String presented) {
    return presented != null && MessageDigest.isEqual(token, presented.getBytes(StandardCharsets.UTF_8));
  }

  public boolean draining() {
    return draining.get();
  }

  public void closeWith(Runnable closeApplication) {
    this.closeApplication = closeApplication;
  }

  /** The server is bound: publish the endpoint file and start watching for idleness. */
  public void bound(int boundPort) throws IOException {
    this.port = boundPort;
    Map<String, Object> document = new LinkedHashMap<>();
    document.put("schema_version", 1);
    document.put("host", "127.0.0.1");
    document.put("port", boundPort);
    document.put("token", new String(token, StandardCharsets.US_ASCII));
    document.put("instance_id", instanceId);
    document.put("pid", ProcessHandle.current().pid());
    document.put("protocol_versions", PROTOCOL_VERSIONS);
    document.put("started_at", OffsetDateTime.now(ZoneOffset.UTC).format(STARTED_AT));
    Map<String, Object> contract = new LinkedHashMap<>();
    contract.put("name", CONTRACT_NAME);
    contract.put("version", contractVersion);
    document.put("contract", contract);
    launch.directory().publishEndpoint(document, instanceId);
    long timeout = launch.options().idleTimeout().toNanos();
    idleTicker.scheduleWithFixedDelay(
        () -> {
          if (inFlight.get() == 0 && System.nanoTime() - lastActivity.get() >= timeout) {
            stop();
          }
        },
        1,
        1,
        TimeUnit.SECONDS);
  }

  public void enter() {
    inFlight.incrementAndGet();
    lastActivity.set(System.nanoTime());
  }

  public void leave() {
    lastActivity.set(System.nanoTime());
    if (inFlight.decrementAndGet() == 0) {
      synchronized (inFlight) {
        inFlight.notifyAll();
      }
    }
  }

  /** Begins the stop on its own thread and returns; the caller's answer is one of the reads the drain waits for. */
  public void stop() {
    if (draining.compareAndSet(false, true)) {
      Thread.ofPlatform().name(Launcher.PROGRAM + "-drain").daemon(false).start(() -> exit.accept(end()));
    }
  }

  /** Drains, removes the endpoint file, closes the application and releases the lock. Runs once; returns the exit code. */
  public int end() {
    draining.set(true);
    if (!ended.compareAndSet(false, true)) {
      return Launcher.EXIT_OK;
    }
    idleTicker.shutdownNow();
    long deadline = System.nanoTime() + DRAIN_BUDGET.toNanos();
    synchronized (inFlight) {
      while (inFlight.get() > 0 && System.nanoTime() < deadline) {
        try {
          inFlight.wait(50);
        } catch (InterruptedException interrupted) {
          Thread.currentThread().interrupt();
          break;
        }
      }
    }
    launch.directory().removeEndpoint(instanceId);
    Thread closer = Thread.ofPlatform().name(Launcher.PROGRAM + "-close").daemon(true).start(closeApplication);
    try {
      closer.join(CLOSE_BUDGET);
    } catch (InterruptedException interrupted) {
      Thread.currentThread().interrupt();
    }
    launch.store().close();
    launch.lock().close();
    return Launcher.EXIT_OK;
  }

  @Override
  public String toString() {
    return "ServiceRuntime[instance=" + instanceId + ", token=redacted]";
  }
}
