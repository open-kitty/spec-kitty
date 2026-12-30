package org.openkitty.custody;

import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.channels.SeekableByteChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.FileVisitResult;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.nio.file.SimpleFileVisitor;
import java.nio.file.StandardOpenOption;
import java.nio.file.attribute.BasicFileAttributes;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HexFormat;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import org.openkitty.custody.Arrangement.Located;
import org.openkitty.custody.CustodyException.Code;
import org.openkitty.custody.store.MaterialStore;
import org.openkitty.custody.store.MaterialStore.WorkingPlace;

/**
 * The working places of the repository and the files of an undertaking in them (D11). A working place is named by an
 * opaque id and never by its path. Files are read without following a symbolic link anywhere below the working tree's
 * root, and nothing here reads Git's index.
 */
final class WorkingPlaces {

  private final MaterialStore store;
  private final Arrangement arrangement;

  WorkingPlaces(MaterialStore store, Arrangement arrangement) {
    this.store = store;
    this.arrangement = arrangement;
  }

  /** A working place that holds the undertaking. {@code committed} is null when its checked-out commit does not hold it. */
  record Held(WorkingPlace place, String workspaceId, Path directory, Located committed) {}

  /** A regular file below the undertaking's directory in a working place. */
  record DiskFile(String artefactId, Path path, long size, long modifiedAtEpochMilli) {}

  List<Held> holding(String undertakingId) {
    List<Held> held = new ArrayList<>();
    for (WorkingPlace place : store.workingPlaces()) {
      if (place.head() == null) {
        continue;
      }
      Located committed = arrangement.undertakingsAt(place.head()).get(undertakingId);
      Optional<String> relative = committed != null ? Optional.of(committed.path()) : arrangement.locateOnDisk(place.root(), undertakingId);
      if (relative.isEmpty()) {
        continue;
      }
      Path directory = place.root().resolve(relative.get());
      if (!linkFree(place.root(), directory)) {
        continue;
      }
      held.add(new Held(place, workspaceId(place.root()), directory, committed));
    }
    return held;
  }

  static String workspaceId(Path root) {
    String real;
    try {
      real = root.toRealPath().toString();
    } catch (IOException gone) {
      real = root.toAbsolutePath().normalize().toString();
    }
    return sha("SHA-256", real.replace('\\', '/').getBytes(StandardCharsets.UTF_8)).substring(0, 16);
  }

  /** No component from the root down to the path is a symbolic link. A component that does not exist is none. */
  private static boolean linkFree(Path root, Path path) {
    Path current = root;
    for (Path segment : root.relativize(path)) {
      current = current.resolve(segment);
      if (Files.isSymbolicLink(current)) {
        return false;
      }
    }
    return true;
  }

  /** Every regular file below the directory, dot directories and links left out, by artefact id. */
  List<DiskFile> files(Held held) {
    List<DiskFile> files = new ArrayList<>();
    Path directory = held.directory();
    if (!Files.isDirectory(directory, LinkOption.NOFOLLOW_LINKS)) {
      return files;
    }
    try {
      Files.walkFileTree(
          directory,
          Set.of(),
          64,
          new SimpleFileVisitor<>() {
            @Override
            public FileVisitResult preVisitDirectory(Path dir, BasicFileAttributes attributes) {
              return !dir.equals(directory) && dir.getFileName().toString().startsWith(".") ? FileVisitResult.SKIP_SUBTREE : FileVisitResult.CONTINUE;
            }

            @Override
            public FileVisitResult visitFile(Path file, BasicFileAttributes attributes) {
              if (attributes.isRegularFile()) {
                String id = directory.relativize(file).toString().replace('\\', '/');
                files.add(new DiskFile(id, file, attributes.size(), attributes.lastModifiedTime().toMillis()));
              }
              return FileVisitResult.CONTINUE;
            }

            @Override
            public FileVisitResult visitFileFailed(Path file, IOException failure) {
              return FileVisitResult.CONTINUE;
            }
          });
    } catch (IOException e) {
      throw CustodyException.of(Code.CONTENT_INACCESSIBLE, "the working place cannot be read");
    }
    files.sort(Comparator.comparing(DiskFile::artefactId));
    return files;
  }

  /** The file an artefact id names in the working place; its name is already known to be eligible. */
  DiskFile file(Held held, String artefactId) {
    Path path = held.directory();
    for (String segment : artefactId.split("/")) {
      path = path.resolve(segment);
    }
    if (!linkFree(held.place().root(), path)) {
      throw CustodyException.refused(Eligibility.SYMBOLIC_LINK);
    }
    BasicFileAttributes attributes;
    try {
      attributes = Files.readAttributes(path, BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
    } catch (IOException absent) {
      throw CustodyException.of(Code.ARTEFACT_NOT_FOUND, "the working place holds no such artefact");
    }
    if (!attributes.isRegularFile()) {
      throw CustodyException.refused(Eligibility.NOT_A_FILE);
    }
    try {
      if (!path.toRealPath().startsWith(held.directory().toRealPath())) {
        throw CustodyException.refused(Eligibility.OUTSIDE_UNDERTAKING);
      }
    } catch (IOException e) {
      throw CustodyException.of(Code.CONTENT_INACCESSIBLE, "the working file cannot be read");
    }
    return new DiskFile(artefactId, path, attributes.size(), attributes.lastModifiedTime().toMillis());
  }

  /** The file's bytes, never through a link; null when it is over the cap. */
  static byte[] read(DiskFile file) {
    try (SeekableByteChannel channel = Files.newByteChannel(file.path(), Set.of(StandardOpenOption.READ, LinkOption.NOFOLLOW_LINKS))) {
      if (channel.size() > Eligibility.MAX_BYTES) {
        return null;
      }
      ByteBuffer buffer = ByteBuffer.allocate((int) channel.size());
      while (buffer.hasRemaining() && channel.read(buffer) >= 0) {
        // read until the buffer is full or the file ends
      }
      return buffer.hasRemaining() ? java.util.Arrays.copyOf(buffer.array(), buffer.position()) : buffer.array();
    } catch (IOException e) {
      throw CustodyException.of(Code.CONTENT_INACCESSIBLE, "the working file cannot be read");
    }
  }

  /** The id Git gives the file's bytes as a blob, so a working file compares with a committed one without the index. */
  static String gitBlobId(DiskFile file) {
    try (InputStream in = Files.newInputStream(file.path(), LinkOption.NOFOLLOW_LINKS)) {
      MessageDigest digest = MessageDigest.getInstance("SHA-1");
      digest.update(("blob " + Files.size(file.path()) + "\0").getBytes(StandardCharsets.US_ASCII));
      byte[] buffer = new byte[8192];
      for (int read = in.read(buffer); read >= 0; read = in.read(buffer)) {
        digest.update(buffer, 0, read);
      }
      return HexFormat.of().formatHex(digest.digest());
    } catch (IOException e) {
      throw CustodyException.of(Code.CONTENT_INACCESSIBLE, "the working file cannot be read");
    } catch (NoSuchAlgorithmException e) {
      throw new IllegalStateException(e);
    }
  }

  private static String sha(String algorithm, byte[] bytes) {
    try {
      return HexFormat.of().formatHex(MessageDigest.getInstance(algorithm).digest(bytes));
    } catch (NoSuchAlgorithmException e) {
      throw new IllegalStateException(e);
    }
  }
}
