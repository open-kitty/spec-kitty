package org.openkitty.custody.launch;

import java.io.IOException;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.Optional;
import org.openkitty.custody.launch.ServeOptions.UsageException;
import org.openkitty.custody.adapter.out.git.JGitMaterialStore;
import org.openkitty.custody.adapter.out.workingtree.WorkingPlaces;

/** The start of LAUNCH.md, up to the point where the service may bind: the command line, the root, the state directory, its binding and its lock. */
public final class Launcher {

  public static final String PROGRAM = "undertaking-custody-api";

  public static final int EXIT_OK = 0;
  public static final int EXIT_FAILURE = 1;
  public static final int EXIT_USAGE = 2;
  public static final int EXIT_ROOT_MISMATCH = 3;

  public static final String ROOT_MISMATCH = "STATE_DIR_ROOT_MISMATCH";

  private Launcher() {}

  /** What a prepared start holds: the opened repository, the locked state directory and the root's digest. */
  public record Launch(ServeOptions options, StateDirectory directory, StateDirectory.Lock lock, JGitMaterialStore store, String repositoryId) {}

  /** Either a launch to serve, or the code to exit with (the reason is already on {@code err}). */
  public record Prepared(Optional<Launch> launch, int exitCode) {}

  /** {@code --version}, alone: the launcher prints the build's one line and exits 0. */
  public static boolean asksVersion(String[] argv) {
    return argv.length == 1 && "--version".equals(argv[0]);
  }

  public static Prepared prepare(String[] argv, PrintStream err) {
    ServeOptions options;
    try {
      options = ServeOptions.parse(argv);
    } catch (UsageException e) {
      err.println(PROGRAM + ": " + e.getMessage() + "\n" + ServeOptions.USAGE);
      return exit(EXIT_USAGE);
    }
    JGitMaterialStore store = null;
    StateDirectory.Lock lock = null;
    try {
      store = JGitMaterialStore.open(options.root());
      if (options.workingDrafts() && !WorkingPlaces.supportedAt(options.root())) {
        err.println(PROGRAM + ": --working-drafts is not available on this platform: it cannot open a directory by handle, which is what keeps a read inside a working tree (LAUNCH.md)");
        store.close();
        return exit(EXIT_FAILURE);
      }
      Optional<String> notWritable = options.writes() ? store.notWritable() : Optional.empty();
      if (notWritable.isPresent()) {
        err.println(PROGRAM + ": --writes is not available on this repository: " + notWritable.get() + " (LAUNCH.md)");
        store.close();
        return exit(EXIT_FAILURE);
      }
      StateDirectory directory = StateDirectory.prepare(options.stateDirectory());
      String root = posixRealPath(options.root());
      if (directory.boundElsewhere(PROGRAM, root)) {
        err.println(PROGRAM + ": " + ROOT_MISMATCH + ": the state directory serves another root or another service; give each its own --state-dir (LAUNCH.md)");
        store.close();
        return exit(EXIT_ROOT_MISMATCH);
      }
      Optional<StateDirectory.Lock> held = directory.tryLock();
      if (held.isEmpty()) {
        err.println(PROGRAM + ": another instance holds the lock of this state directory; exiting without publishing");
        store.close();
        return exit(EXIT_OK);
      }
      lock = held.get();
      directory.bind(PROGRAM, root);
      return new Prepared(Optional.of(new Launch(options, directory, lock, store, sha256(root))), EXIT_OK);
    } catch (JGitMaterialStore.RootRefused | StateDirectory.Refused e) {
      err.println(PROGRAM + ": " + e.getMessage());
    } catch (IOException | RuntimeException e) {
      err.println(PROGRAM + ": the service cannot start (" + e.getClass().getSimpleName() + ")");
    }
    if (lock != null) {
      lock.close();
    }
    if (store != null) {
      store.close();
    }
    return exit(EXIT_FAILURE);
  }

  private static Prepared exit(int code) {
    return new Prepared(Optional.empty(), code);
  }

  /** The real path with forward slashes: the text Events' services digest for the same root. */
  static String posixRealPath(Path root) throws IOException {
    return root.toRealPath().toString().replace('\\', '/');
  }

  static String sha256(String text) {
    try {
      return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8)));
    } catch (NoSuchAlgorithmException e) {
      throw new IllegalStateException("SHA-256 is a required JDK algorithm", e);
    }
  }
}
