package org.openkitty.custody.launch;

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
import java.util.Objects;
import java.util.Optional;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.IntConsumer;
import java.util.function.Supplier;
import org.openkitty.custody.launch.Launcher.Launch;

/**
 * One running instance: its identity and token, the endpoint file it publishes, and its end (LAUNCH.md "Stop"): a shutdown
 * request, the idle timeout or SIGTERM drains the requests in flight (at most 5 s, or until the revision being recorded is
 * recorded), removes the endpoint file, closes the application, releases the lock and exits 0.
 */
public final class ServiceRuntime {

  public static final List<Integer> PROTOCOL_VERSIONS = List.of(1);
  public static final String CONTRACT_NAME = "undertaking-custody";
  /**
   * The stop as a whole takes at most {@link #STOP_BUDGET}: the requests in flight, then the application's close. One thing
   * is waited for however long it takes, see {@link #unlessEnding}.
   */
  static final Duration DRAIN_BUDGET = Duration.ofSeconds(4);
  static final Duration CLOSE_BUDGET = Duration.ofMillis(800);
  static final Duration STOP_BUDGET = Duration.ofSeconds(5);
  /** What the answer to a write that outlasted the drain is given to leave. */
  static final Duration ANSWER_BUDGET = Duration.ofMillis(500);

  private static final char[] CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ".toCharArray();
  private static final DateTimeFormatter STARTED_AT = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ssxxx");

  private final Launch launch;
  private final String instanceId;
  private final byte[] token;
  private final BuildIdentity build;
  private final String contractVersion;
  private final IntConsumer exit;
  private final IntConsumer halt;
  private final CountDownLatch stopping = new CountDownLatch(1);
  private final CountDownLatch stopped = new CountDownLatch(1);
  private volatile int exitStatus = Launcher.EXIT_OK;

  private final AtomicBoolean draining = new AtomicBoolean();
  private final AtomicBoolean ended = new AtomicBoolean();
  private final AtomicInteger inFlight = new AtomicInteger();
  private final AtomicLong lastActivity = new AtomicLong(System.nanoTime());
  private final ScheduledExecutorService idleTicker =
      Executors.newSingleThreadScheduledExecutor(Thread.ofPlatform().name(Launcher.PROGRAM + "-idle").daemon(true).factory());
  /** Guards the two fields below it. */
  private final Object repositoryUse = new Object();
  private boolean changing;
  private boolean noMoreChanges;
  private volatile int port = -1;
  private volatile Runnable closeApplication = () -> {};

  /**
   * @param exit ends the process in an orderly way (in the service, {@code System::exit})
   * @param halt ends it at once, whatever is still running (in the service, {@code Runtime::halt})
   */
  public ServiceRuntime(Launch launch, BuildIdentity build, String contractVersion, IntConsumer exit, IntConsumer halt) {
    SecureRandom random = new SecureRandom();
    byte[] secret = new byte[32];
    random.nextBytes(secret);
    this.launch = Objects.requireNonNull(launch, "launch");
    this.instanceId = ulid(System.currentTimeMillis(), random);
    this.token = Base64.getUrlEncoder().withoutPadding().encodeToString(secret).getBytes(StandardCharsets.US_ASCII);
    this.build = Objects.requireNonNull(build, "build");
    this.contractVersion = Objects.requireNonNull(contractVersion, "contractVersion");
    this.exit = Objects.requireNonNull(exit, "exit");
    this.halt = Objects.requireNonNull(halt, "halt");
    // The watchdog runs from the start and only waits, so that when the stop comes it needs nothing that is not already
    // loaded: a service whose jar was replaced underneath it cannot load the rest of an orderly exit, and still ends.
    Thread.ofPlatform().name(Launcher.PROGRAM + "-halt").daemon(true).start(this::haltWhenStopped);
  }

  /** Once a stop begins: when it completes, or when its budget passes, the endpoint file is gone and the process ends. */
  private void haltWhenStopped() {
    try {
      stopping.await();
      if (!stopped.await(STOP_BUDGET.toMillis(), TimeUnit.MILLISECONDS)) {
        try {
          launch.directory().removeEndpoint(instanceId);
        } finally {
          awaitLastChange(); // whatever became of the endpoint file
        }
        stopped.await(ANSWER_BUDGET.plus(CLOSE_BUDGET).toMillis(), TimeUnit.MILLISECONDS);
      }
    } catch (InterruptedException interrupted) {
      return;
    } catch (RuntimeException | Error unloadable) {
      // fall through: the process ends all the same
    }
    halt.accept(exitStatus);
  }

  /** The start failed: the process is to exit 1, whichever way it ends. */
  public void failed() {
    exitStatus = Launcher.EXIT_FAILURE;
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

  public BuildIdentity build() {
    return build;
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
    document.put("working_drafts", launch.options().workingDrafts());
    document.put("writes", launch.options().writes());
    launch.directory().publishEndpoint(document, instanceId);
    // Reads back what was written, and with it loads what removing the file at the end needs.
    if (!launch.directory().endpointNames(instanceId)) {
      throw new IOException("the endpoint file does not name this instance");
    }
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

  /** Takes SIGTERM, SIGINT and SIGHUP from now on: each begins the stop, and one that comes during it changes nothing. */
  public void stopOnSignals() {
    StopSignals.take(this::stop);
  }

  /**
   * Runs a change of the repository that the process must not end in the middle of: while it runs, neither this runtime
   * nor its watchdog ends the process, whatever budget has passed. Empty, with nothing run, once the end no longer waits.
   */
  public <T> Optional<T> unlessEnding(Supplier<T> change) {
    synchronized (repositoryUse) {
      if (noMoreChanges) {
        return Optional.empty();
      }
      if (changing) {
        throw new IllegalStateException("changes of the repository are made one at a time");
      }
      changing = true;
    }
    try {
      return Optional.of(change.get());
    } finally {
      synchronized (repositoryUse) {
        changing = false;
        repositoryUse.notifyAll();
      }
    }
  }

  /** Lets no change of the repository begin any more, and returns when the one under way is finished: whether there was one. */
  private boolean awaitLastChange() {
    boolean waited = false;
    boolean interrupted = false;
    synchronized (repositoryUse) {
      noMoreChanges = true;
      while (changing) {
        waited = true;
        try {
          repositoryUse.wait();
        } catch (InterruptedException notNow) {
          interrupted = true;
        }
      }
    }
    if (interrupted) {
      Thread.currentThread().interrupt();
    }
    return waited;
  }

  /** Begins the stop on its own thread and returns; the caller's answer is one of the requests the drain waits for. */
  public void stop() {
    if (draining.compareAndSet(false, true)) {
      stopping.countDown(); // first: from here the watchdog ends the process, should the next line fail to load
      Thread.ofPlatform().name(Launcher.PROGRAM + "-drain").daemon(false).start(() -> exit.accept(end()));
    }
  }

  /** Drains, removes the endpoint file, closes the application and releases the lock. Runs once; returns the exit code. */
  public int end() {
    draining.set(true);
    stopping.countDown();
    if (!ended.compareAndSet(false, true)) {
      return exitStatus;
    }
    try {
      endOnce();
    } finally {
      stopped.countDown();
    }
    return exitStatus;
  }

  private void endOnce() {
    idleTicker.shutdownNow();
    drain(DRAIN_BUDGET);
    try {
      launch.directory().removeEndpoint(instanceId);
    } finally {
      if (awaitLastChange()) { // whatever became of the endpoint file
        drain(ANSWER_BUDGET);
      }
    }
    Thread closer = Thread.ofPlatform().name(Launcher.PROGRAM + "-close").daemon(true).start(closeApplication);
    try {
      closer.join(CLOSE_BUDGET);
    } catch (InterruptedException interrupted) {
      Thread.currentThread().interrupt();
    }
    launch.directory().removeServerWorkDirectory();
    launch.store().close();
    launch.lock().close();
  }

  /** Waits until no request is in flight, or the budget has passed. */
  private void drain(Duration budget) {
    long deadline = System.nanoTime() + budget.toNanos();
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
  }

  @Override
  public String toString() {
    return "ServiceRuntime[instance=" + instanceId + ", token=redacted]";
  }
}
