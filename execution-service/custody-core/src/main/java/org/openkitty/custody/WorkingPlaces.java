package org.openkitty.custody;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.SeekableByteChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.NoSuchFileException;
import java.nio.file.Path;
import java.nio.file.SecureDirectoryStream;
import java.nio.file.StandardOpenOption;
import java.nio.file.attribute.BasicFileAttributeView;
import java.nio.file.attribute.BasicFileAttributes;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Arrays;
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
 * opaque id and never by its path, and nothing here reads Git's index.
 *
 * <p>Every file is reached from the working tree's root one path segment at a time, each opened relative to the directory
 * handle before it and never through a symbolic link. A read therefore cannot leave the working tree, and it cannot be
 * steered elsewhere by swapping a directory for a link between a check and the read: what is checked is the handle that
 * is read. Where the platform has no such directory handles the same steps are taken by path, each verified by its real
 * path after it is opened.
 */
final class WorkingPlaces {

  private static final int MAX_DEPTH = 32;
  private static final String INACCESSIBLE = "content_inaccessible";
  private static final String TOO_LARGE = "artefact_too_large";
  private static final String NOT_TEXT = "artefact_not_text";

  private final MaterialStore store;
  private final Arrangement arrangement;

  WorkingPlaces(MaterialStore store, Arrangement arrangement) {
    this.store = store;
    this.arrangement = arrangement;
  }

  /**
   * A working place that holds the undertaking. {@code directory} is the undertaking's directory as safe segments below
   * the root; {@code committed} is null when the checked-out commit does not hold the undertaking.
   */
  record Held(WorkingPlace place, Path root, String workspaceId, List<String> directory, Located committed) {}

  /** A regular file of the undertaking in a working place. The hashes are null when it could not be read. */
  record DiskFile(String artefactId, long size, long modifiedAtEpochMilli, String gitBlobId, String contentHash, String unreadableReason) {}

  List<Held> holding(String undertakingId) {
    List<Held> held = new ArrayList<>();
    for (WorkingPlace place : store.workingPlaces()) {
      if (place.head() == null) {
        continue;
      }
      Path root;
      try {
        root = place.root().toRealPath();
      } catch (IOException gone) {
        continue;
      }
      Located committed;
      try {
        committed = arrangement.undertakingsAt(place.head()).get(undertakingId);
      } catch (MaterialStore.MaterialMissing unreadable) {
        continue;
      }
      Optional<String> relative = committed != null ? Optional.of(committed.path()) : arrangement.locateOnDisk(root, undertakingId);
      if (relative.isEmpty()) {
        continue;
      }
      List<String> segments = List.of(relative.get().split("/", -1));
      if (!segments.stream().allMatch(Eligibility::safeSegment)) {
        continue;
      }
      // The directory must be reachable from the root without a link; when it is absent every committed file is a deletion.
      try (Dir directory = descend(root, segments)) {
        if (directory != null || committed != null) {
          held.add(new Held(place, root, workspaceId(root), segments, committed));
        }
      } catch (IOException | CustodyException linkedOrUnreadable) {
        // not a place this service reads
      }
    }
    return held;
  }

  static String workspaceId(Path realRoot) {
    return sha("SHA-256", realRoot.toString().replace('\\', '/').getBytes(StandardCharsets.UTF_8)).substring(0, 16);
  }

  /** Every regular file below the undertaking's directory, dot names and links left out, by artefact id. */
  List<DiskFile> files(Held held) {
    List<DiskFile> files = new ArrayList<>();
    try (Dir directory = descend(held.root(), held.directory())) {
      if (directory != null) {
        collect(directory, "", 0, files);
      }
    } catch (IOException e) {
      throw CustodyException.of(Code.CONTENT_INACCESSIBLE, "the working place cannot be read");
    }
    files.sort(Comparator.comparing(DiskFile::artefactId));
    return files;
  }

  private static void collect(Dir directory, String prefix, int depth, List<DiskFile> files) throws IOException {
    for (String name : directory.names()) {
      if (!Eligibility.safeSegment(name)) {
        continue;
      }
      BasicFileAttributes attributes;
      try {
        attributes = directory.attributes(name);
      } catch (IOException vanished) {
        continue;
      }
      if (attributes.isDirectory() && depth < MAX_DEPTH) {
        try (Dir below = directory.enter(name)) {
          collect(below, prefix + name + "/", depth + 1, files);
        } catch (IOException swappedOrUnreadable) {
          // a directory that is no longer one is not walked
        }
      } else if (attributes.isRegularFile()) {
        files.add(facts(directory, name, prefix + name, attributes));
      }
    }
  }

  private static DiskFile facts(Dir directory, String name, String artefactId, BasicFileAttributes attributes) {
    long modified = attributes.lastModifiedTime().toMillis();
    try (SeekableByteChannel channel = directory.open(name)) {
      long size = channel.size();
      if (size > Eligibility.MAX_BYTES) {
        return new DiskFile(artefactId, size, modified, gitBlobId(channel, size), null, TOO_LARGE);
      }
      byte[] bytes = readAll(channel, (int) size);
      MessageDigest blob = MessageDigest.getInstance("SHA-1");
      blob.update(("blob " + bytes.length + "\0").getBytes(StandardCharsets.US_ASCII));
      String blobId = HexFormat.of().formatHex(blob.digest(bytes));
      boolean text = Eligibility.isText(bytes);
      return new DiskFile(artefactId, bytes.length, modified, blobId, text ? Eligibility.sha256(bytes) : null, text ? null : NOT_TEXT);
    } catch (IOException e) {
      return new DiskFile(artefactId, attributes.size(), modified, null, null, INACCESSIBLE);
    } catch (NoSuchAlgorithmException e) {
      throw new IllegalStateException(e);
    }
  }

  /** The bytes of the artefact in the working place; null when it is over the cap. Its name is already known to be eligible. */
  byte[] read(Held held, String artefactId) {
    String[] segments = artefactId.split("/");
    Dir directory = null;
    try {
      directory = descend(held.root(), held.directory());
      if (directory == null) {
        throw notFound();
      }
      for (int i = 0; i < segments.length - 1; i++) {
        Dir below = below(directory, segments[i]);
        directory.close();
        directory = below;
      }
      String name = segments[segments.length - 1];
      BasicFileAttributes attributes = attributesOrNotFound(directory, name);
      if (attributes.isSymbolicLink()) {
        throw CustodyException.refused(Eligibility.SYMBOLIC_LINK);
      }
      if (!attributes.isRegularFile()) {
        throw CustodyException.refused(Eligibility.NOT_A_FILE);
      }
      try (SeekableByteChannel channel = directory.open(name)) {
        return channel.size() > Eligibility.MAX_BYTES ? null : readAll(channel, (int) channel.size());
      }
    } catch (IOException e) {
      throw CustodyException.of(Code.CONTENT_INACCESSIBLE, "the working file cannot be read");
    } finally {
      close(directory);
    }
  }

  private static CustodyException notFound() {
    return CustodyException.of(Code.ARTEFACT_NOT_FOUND, "the working place holds no such artefact");
  }

  private static BasicFileAttributes attributesOrNotFound(Dir directory, String name) throws IOException {
    try {
      return directory.attributes(name);
    } catch (NoSuchFileException absent) {
      throw notFound();
    }
  }

  /** The directory one segment down; a link there is refused, anything else that is no directory is absent. */
  private static Dir below(Dir directory, String name) throws IOException {
    BasicFileAttributes attributes = attributesOrNotFound(directory, name);
    if (attributes.isSymbolicLink()) {
      throw CustodyException.refused(Eligibility.SYMBOLIC_LINK);
    }
    if (!attributes.isDirectory()) {
      throw notFound();
    }
    try {
      return directory.enter(name);
    } catch (IOException swapped) {
      // It was a directory a moment ago and cannot be entered without following a link now.
      throw CustodyException.refused(Eligibility.SYMBOLIC_LINK);
    }
  }

  /** The directory the segments name below the root; null when it is absent. A link on the way is refused. */
  private static Dir descend(Path root, List<String> segments) throws IOException {
    Dir directory = Dir.open(root);
    try {
      for (String segment : segments) {
        Dir below;
        try {
          below = below(directory, segment);
        } catch (CustodyException absentOrLinked) {
          if (absentOrLinked.code() == Code.ARTEFACT_NOT_FOUND) {
            directory.close();
            return null;
          }
          throw absentOrLinked;
        }
        directory.close();
        directory = below;
      }
      return directory;
    } catch (IOException | RuntimeException e) {
      close(directory);
      throw e;
    }
  }

  private static void close(Dir directory) {
    if (directory != null) {
      try {
        directory.close();
      } catch (IOException ignored) {
        // a read handle; nothing is lost
      }
    }
  }

  private static byte[] readAll(SeekableByteChannel channel, int size) throws IOException {
    ByteBuffer buffer = ByteBuffer.allocate(size);
    while (buffer.hasRemaining() && channel.read(buffer) >= 0) {
      // read until the buffer is full or the file ends
    }
    return buffer.hasRemaining() ? Arrays.copyOf(buffer.array(), buffer.position()) : buffer.array();
  }

  /** The id Git gives the file's bytes as a blob, so a working file compares with a committed one without the index. */
  private static String gitBlobId(SeekableByteChannel channel, long size) throws IOException {
    try {
      MessageDigest digest = MessageDigest.getInstance("SHA-1");
      digest.update(("blob " + size + "\0").getBytes(StandardCharsets.US_ASCII));
      ByteBuffer buffer = ByteBuffer.allocate(64 * 1024);
      while (channel.read(buffer) >= 0) {
        buffer.flip();
        digest.update(buffer);
        buffer.clear();
      }
      return HexFormat.of().formatHex(digest.digest());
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

  // ------------------------------------------------------------------------------------------------------------------
  // A directory that is read by handle
  // ------------------------------------------------------------------------------------------------------------------

  /** An open directory. Everything is done relative to it and nothing follows a link. */
  private interface Dir extends AutoCloseable {

    List<String> names() throws IOException;

    BasicFileAttributes attributes(String name) throws IOException;

    Dir enter(String name) throws IOException;

    SeekableByteChannel open(String name) throws IOException;

    @Override
    void close() throws IOException;

    /** Opens the working tree's root, which is trusted as the repository names it. */
    static Dir open(Path realRoot) throws IOException {
      DirectoryStream<Path> stream = Files.newDirectoryStream(realRoot);
      if (stream instanceof SecureDirectoryStream<Path> secure) {
        return new ByHandle(secure);
      }
      stream.close();
      return new ByPath(realRoot);
    }
  }

  private record ByHandle(SecureDirectoryStream<Path> stream) implements Dir {

    @Override
    public List<String> names() {
      List<String> names = new ArrayList<>();
      for (Path entry : stream) {
        names.add(entry.getFileName().toString());
      }
      names.sort(Comparator.naturalOrder());
      return names;
    }

    @Override
    public BasicFileAttributes attributes(String name) throws IOException {
      return stream.getFileAttributeView(Path.of(name), BasicFileAttributeView.class, LinkOption.NOFOLLOW_LINKS).readAttributes();
    }

    @Override
    public Dir enter(String name) throws IOException {
      return new ByHandle(stream.newDirectoryStream(Path.of(name), LinkOption.NOFOLLOW_LINKS));
    }

    @Override
    public SeekableByteChannel open(String name) throws IOException {
      return stream.newByteChannel(Path.of(name), Set.of(StandardOpenOption.READ, LinkOption.NOFOLLOW_LINKS));
    }

    @Override
    public void close() throws IOException {
      stream.close();
    }
  }

  /** The fallback where directories cannot be held open: each step is verified by its real path after it is taken. */
  private record ByPath(Path real) implements Dir {

    @Override
    public List<String> names() throws IOException {
      List<String> names = new ArrayList<>();
      try (DirectoryStream<Path> stream = Files.newDirectoryStream(real)) {
        for (Path entry : stream) {
          names.add(entry.getFileName().toString());
        }
      }
      names.sort(Comparator.naturalOrder());
      return names;
    }

    @Override
    public BasicFileAttributes attributes(String name) throws IOException {
      return Files.readAttributes(real.resolve(name), BasicFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
    }

    @Override
    public Dir enter(String name) throws IOException {
      return new ByPath(verified(name));
    }

    @Override
    public SeekableByteChannel open(String name) throws IOException {
      SeekableByteChannel channel = Files.newByteChannel(real.resolve(name), Set.of(StandardOpenOption.READ, LinkOption.NOFOLLOW_LINKS));
      try {
        verified(name);
        return channel;
      } catch (IOException | RuntimeException e) {
        channel.close();
        throw e;
      }
    }

    private Path verified(String name) throws IOException {
      Path expected = real.resolve(name);
      if (!expected.toRealPath().equals(expected)) {
        throw new IOException("a link stands where a file or directory was");
      }
      return expected;
    }

    @Override
    public void close() {
      // nothing is held open
    }
  }
}
