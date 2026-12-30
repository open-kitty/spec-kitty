package org.openkitty.custody.launch;

import java.nio.file.Files;
import java.nio.file.InvalidPathException;
import java.nio.file.Path;
import java.time.Duration;

/** The command line of LAUNCH.md: {@code serve --root <abs dir> --state-dir <abs path> [--idle-timeout <seconds>]}. Anything else is a usage error. */
public record ServeOptions(Path root, Path stateDirectory, Duration idleTimeout, boolean workingDrafts) {

  public static final Duration DEFAULT_IDLE_TIMEOUT = Duration.ofSeconds(1800);

  /** One year. A larger number is a mistake, and far larger ones cannot be counted. */
  public static final Duration MAX_IDLE_TIMEOUT = Duration.ofDays(365);

  public static final String USAGE =
      "usage: undertaking-custody-api serve --root <absolute directory> --state-dir <absolute path> [--idle-timeout <seconds>] [--working-drafts]\n       undertaking-custody-api --version";

  private static final String ROOT = "--root";
  private static final String STATE_DIR = "--state-dir";
  private static final String IDLE_TIMEOUT = "--idle-timeout";
  private static final String WORKING_DRAFTS = "--working-drafts";

  /** The command line is not the form of LAUNCH.md. */
  public static final class UsageException extends RuntimeException {
    private static final long serialVersionUID = 1L;

    UsageException(String reason) {
      super(reason);
    }
  }

  public static ServeOptions parse(String[] argv) {
    if (argv.length == 0 || !"serve".equals(argv[0])) {
      throw new UsageException("the first argument must be the subcommand serve");
    }
    String root = null;
    String stateDirectory = null;
    String idleTimeout = null;
    boolean workingDrafts = false;
    for (int i = 1; i < argv.length; i++) {
      String flag = argv[i];
      String value;
      if (flag.equals(WORKING_DRAFTS)) {
        // A switch: it takes no value, and it is per start (the binding does not record it).
        if (workingDrafts) {
          throw new UsageException(WORKING_DRAFTS + " is given more than once");
        }
        workingDrafts = true;
        continue;
      }
      int equals = flag.indexOf('=');
      if (flag.startsWith("--") && equals > 0) {
        value = flag.substring(equals + 1);
        flag = flag.substring(0, equals);
      } else if (i + 1 < argv.length) {
        value = argv[++i];
      } else {
        throw new UsageException(flag.startsWith("--") ? flag + " needs a value" : "unknown argument");
      }
      switch (flag) {
        case ROOT -> root = once(ROOT, root, value);
        case STATE_DIR -> stateDirectory = once(STATE_DIR, stateDirectory, value);
        case IDLE_TIMEOUT -> idleTimeout = once(IDLE_TIMEOUT, idleTimeout, value);
        default -> throw new UsageException("unknown argument");
      }
    }
    if (root == null || stateDirectory == null) {
      throw new UsageException((root == null ? ROOT : STATE_DIR) + " is required");
    }
    Path rootPath = absolute(ROOT, root);
    if (!Files.isDirectory(rootPath)) {
      throw new UsageException(ROOT + " is not a directory");
    }
    return new ServeOptions(rootPath, absolute(STATE_DIR, stateDirectory), idle(idleTimeout), workingDrafts);
  }

  private static String once(String flag, String before, String value) {
    if (before != null) {
      throw new UsageException(flag + " is given more than once");
    }
    if (value.isEmpty()) {
      throw new UsageException(flag + " needs a value");
    }
    return value;
  }

  private static Path absolute(String flag, String value) {
    try {
      Path path = Path.of(value);
      if (path.isAbsolute()) {
        return path;
      }
    } catch (InvalidPathException e) {
      throw new UsageException(flag + " is not a valid path");
    }
    throw new UsageException(flag + " must be an absolute path");
  }

  private static Duration idle(String value) {
    if (value == null) {
      return DEFAULT_IDLE_TIMEOUT;
    }
    try {
      if (value.chars().allMatch(c -> c >= '0' && c <= '9') && Long.parseLong(value) > 0 && Long.parseLong(value) <= MAX_IDLE_TIMEOUT.toSeconds()) {
        return Duration.ofSeconds(Long.parseLong(value));
      }
    } catch (NumberFormatException tooLong) {
      // falls through to the usage error
    }
    throw new UsageException(IDLE_TIMEOUT + " must be a whole number of seconds from 1 to " + MAX_IDLE_TIMEOUT.toSeconds());
  }
}
