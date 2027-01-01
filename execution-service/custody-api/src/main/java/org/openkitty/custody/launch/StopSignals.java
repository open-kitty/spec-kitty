package org.openkitty.custody.launch;

import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Proxy;
import java.util.List;

/**
 * Takes the signals that ask the process to end, so that they begin the service's own stop and not the JVM's shutdown.
 *
 * <p>The difference is a user's branch. The JVM runs all shutdown hooks at once, and JGit has one that deletes the lock
 * files of whatever is being written. A write that then goes on to move its deleted lock file over the branch fails, and
 * JGit's second try deletes the branch first. So the JVM's shutdown may begin only when no write is under way, which a
 * shutdown hook of our own cannot arrange and {@link ServiceRuntime#end} can.
 *
 * <p>{@code sun.misc.Signal} is the JDK's one way to do this (module {@code jdk.unsupported}). It is reached by reflection
 * because the compiler's warning about it cannot be switched off, and the build allows no warning.
 */
final class StopSignals {

  private StopSignals() {}

  /** Runs {@code stop} for each of them from now on. It must return at once. */
  static void take(Runnable stop) {
    try {
      Class<?> signal = Class.forName("sun.misc.Signal");
      Class<?> handler = Class.forName("sun.misc.SignalHandler");
      Object stopping =
          Proxy.newProxyInstance(
              handler.getClassLoader(),
              new Class<?>[] {handler},
              (proxy, method, arguments) -> {
                if (method.getDeclaringClass() == Object.class) {
                  return switch (method.getName()) {
                    case "hashCode" -> System.identityHashCode(proxy);
                    case "equals" -> proxy == arguments[0];
                    default -> "StopSignals";
                  };
                }
                stop.run();
                return null;
              });
      for (String name : List.of("TERM", "INT", "HUP")) {
        try {
          signal.getMethod("handle", signal, handler).invoke(null, signal.getConstructor(String.class).newInstance(name), stopping);
        } catch (InvocationTargetException refused) {
          // This platform has no such signal (Windows has no HUP), or the JVM was told to leave it alone (-Xrs). The JVM
          // does not act on it either then: the signal ends the process at once, without a shutdown.
          if (!(refused.getCause() instanceof IllegalArgumentException)) {
            throw refused;
          }
        }
      }
    } catch (ReflectiveOperationException unavailable) {
      throw new IllegalStateException("this Java runtime does not let the service take its signals (module jdk.unsupported)", unavailable);
    }
  }
}
