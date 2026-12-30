package org.openkitty.custody.launch;

import tools.jackson.core.JacksonException;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.channels.OverlappingFileLockException;
import java.nio.charset.StandardCharsets;
import java.nio.file.FileAlreadyExistsException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.NoSuchFileException;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.nio.file.attribute.BasicFileAttributes;
import java.nio.file.attribute.FileAttribute;
import java.nio.file.attribute.PosixFilePermission;
import java.nio.file.attribute.PosixFilePermissions;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * The service's own directory (LAUNCH.md): its single-instance lock, {@code binding.json} and {@code endpoint.json}. It is
 * owner-only; the service creates it when absent and refuses a symbolic link, a non-directory, or a directory others can
 * reach. A re-implementation of Events' launcher (design disposition D6).
 */
public final class StateDirectory {

  public static final String LOCK = "service.lock";
  public static final String BINDING = "binding.json";
  public static final String ENDPOINT = "endpoint.json";
  public static final String SERVER_WORK = "server-work";

  private static final JsonMapper JSON = JsonMapper.builder().build();
  /** A file lock is held per process, not per channel: a second holder in this process is refused here. */
  private static final Set<Path> LOCKED_HERE = ConcurrentHashMap.newKeySet();

  private final Path path;

  private StateDirectory(Path path) {
    this.path = path;
  }

  /** The state directory is refused. The message carries no path. */
  public static final class Refused extends Exception {
    private static final long serialVersionUID = 1L;

    Refused(String message) {
      super(message);
    }
  }

  public static StateDirectory prepare(Path directory) throws Refused {
    try {
      boolean created = false;
      try {
        Files.createDirectory(directory, ownerOnly(directory, "rwx------"));
        created = true;
      } catch (FileAlreadyExistsException exists) {
        // checked below
      }
      BasicFileAttributes attributes = Files.readAttributes(directory, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
      if (attributes.isSymbolicLink()) {
        throw new Refused("the state directory is a symbolic link; the service never follows it");
      }
      if (!attributes.isDirectory()) {
        throw new Refused("the state directory exists and is not a directory");
      }
      if (posix(directory) && Files.getPosixFilePermissions(directory, LinkOption.NOFOLLOW_LINKS).stream().anyMatch(p -> !p.name().startsWith("OWNER_"))) {
        throw new Refused(
            created
                ? "the state directory stays reachable by other users"
                : "the state directory is reachable by other users; the service does not change the access of a directory it did not create");
      }
    } catch (IOException e) {
      throw new Refused("the state directory cannot be prepared (" + e.getClass().getSimpleName() + ")");
    }
    return new StateDirectory(directory);
  }

  private static boolean posix(Path path) {
    return path.getFileSystem().supportedFileAttributeViews().contains("posix");
  }

  private static FileAttribute<?>[] ownerOnly(Path path, String permissions) {
    return posix(path) ? new FileAttribute<?>[] {PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString(permissions))} : new FileAttribute<?>[0];
  }

  public Path path() {
    return path;
  }

  // ---- the single-instance lock ------------------------------------------------------------------------------------

  /** The held lock of a state directory. Closing it lets another instance start. */
  public static final class Lock implements AutoCloseable {
    private final Path key;
    private final FileChannel channel;

    private Lock(Path key, FileChannel channel) {
      this.key = key;
      this.channel = channel;
    }

    @Override
    public void close() {
      try {
        channel.close();
      } catch (IOException ignored) {
        // the process is ending; the operating system releases the lock with the channel
      } finally {
        LOCKED_HERE.remove(key);
      }
    }
  }

  /** The lock, or empty when another instance holds it. */
  public Optional<Lock> tryLock() throws IOException {
    Path key = path.toRealPath().resolve(LOCK);
    if (!LOCKED_HERE.add(key)) {
      return Optional.empty();
    }
    FileChannel channel = null;
    try {
      channel = FileChannel.open(path.resolve(LOCK), Set.of(StandardOpenOption.CREATE, StandardOpenOption.WRITE, LinkOption.NOFOLLOW_LINKS), ownerOnly(path, "rw-------"));
      FileLock lock = channel.tryLock();
      if (lock != null) {
        return Optional.of(new Lock(key, channel));
      }
    } catch (OverlappingFileLockException held) {
      // another holder in this process
    } catch (IOException | RuntimeException e) {
      LOCKED_HERE.remove(key);
      if (channel != null) {
        channel.close();
      }
      throw e;
    }
    LOCKED_HERE.remove(key);
    channel.close();
    return Optional.empty();
  }

  // ---- the binding -------------------------------------------------------------------------------------------------

  /** Whether the directory is bound to another service or another root. A directory with no binding yet is bound to none. */
  public boolean boundElsewhere(String service, String root) throws IOException {
    byte[] bytes;
    try {
      bytes = Files.readAllBytes(path.resolve(BINDING));
    } catch (NoSuchFileException unbound) {
      return false;
    }
    try {
      JsonNode node = JSON.readTree(bytes);
      return !(node != null && service.equals(node.path("service").asString(null)) && root.equals(node.path("root").asString(null)));
    } catch (JacksonException unreadable) {
      return true;
    }
  }

  public void bind(String service, String root) throws IOException {
    if (Files.exists(path.resolve(BINDING), LinkOption.NOFOLLOW_LINKS)) {
      return;
    }
    Map<String, Object> fields = new LinkedHashMap<>();
    fields.put("service", service);
    fields.put("root", root);
    writeWhole(BINDING, "tmp", fields);
  }

  // ---- the endpoint file -------------------------------------------------------------------------------------------

  public void publishEndpoint(Map<String, Object> document, String instanceId) throws IOException {
    writeWhole(ENDPOINT, instanceId + ".tmp", document);
  }

  /** Whether the endpoint file is there and names this instance. */
  public boolean endpointNames(String instanceId) {
    Path file = path.resolve(ENDPOINT);
    try {
      return Files.isRegularFile(file, LinkOption.NOFOLLOW_LINKS)
          && Files.size(file) <= 64 * 1024
          && instanceId.equals(JSON.readTree(Files.readAllBytes(file)).path("instance_id").asString(null));
    } catch (IOException | RuntimeException unreadable) {
      return false;
    }
  }

  /**
   * The embedded server's working directory, made empty and owner-only for this start: the lock holder is the only
   * instance, so what is there is a dead instance's.
   */
  public Path serverWorkDirectory() {
    Path work = path.resolve(SERVER_WORK);
    try {
      removeServerWorkDirectory();
      Files.createDirectory(work, ownerOnly(work, "rwx------"));
      Files.createDirectory(work.resolve("docbase"), ownerOnly(work, "rwx------"));
      return work;
    } catch (IOException e) {
      throw new java.io.UncheckedIOException(e);
    }
  }

  /** Removes the server's working directory and all below it, following no link. */
  public void removeServerWorkDirectory() {
    Path work = path.resolve(SERVER_WORK);
    if (!Files.exists(work, java.nio.file.LinkOption.NOFOLLOW_LINKS)) {
      return;
    }
    try (java.util.stream.Stream<Path> below = Files.walk(work)) {
      for (Path entry : below.sorted(java.util.Comparator.reverseOrder()).toList()) {
        Files.deleteIfExists(entry);
      }
    } catch (IOException e) {
      // what cannot be removed now is removed by the next start
    }
  }

  /** Removes the endpoint file only when it names this instance: never delete what cannot be shown to be ours. */
  public boolean removeEndpoint(String instanceId) {
    try {
      return endpointNames(instanceId) && Files.deleteIfExists(path.resolve(ENDPOINT));
    } catch (IOException | RuntimeException unremovable) {
      return false;
    }
  }

  /** Writes a JSON document whole: to an owner-only temporary file, forced to disk, then renamed into place. */
  private void writeWhole(String name, String temporarySuffix, Map<String, Object> document) throws IOException {
    byte[] bytes = (JSON.writeValueAsString(document) + "\n").getBytes(StandardCharsets.UTF_8);
    Path temporary = path.resolve(name + "." + temporarySuffix);
    Files.deleteIfExists(temporary);
    try {
      try (FileChannel channel =
          FileChannel.open(temporary, Set.of(StandardOpenOption.CREATE_NEW, StandardOpenOption.WRITE, LinkOption.NOFOLLOW_LINKS), ownerOnly(temporary, "rw-------"))) {
        if (posix(temporary)) {
          Files.setPosixFilePermissions(temporary, Set.of(PosixFilePermission.OWNER_READ, PosixFilePermission.OWNER_WRITE));
        }
        ByteBuffer buffer = ByteBuffer.wrap(bytes);
        while (buffer.hasRemaining()) {
          channel.write(buffer);
        }
        channel.force(true);
      }
      Files.move(temporary, path.resolve(name), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
    } finally {
      Files.deleteIfExists(temporary);
    }
  }
}
