package org.openkitty.custody.adapter.out.workingtree;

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
import java.nio.file.attribute.PosixFileAttributeView;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.security.SecureRandom;
import java.util.Arrays;
import java.util.HexFormat;
import java.util.Optional;
import java.util.Set;
import org.openkitty.custody.application.port.out.WorkingFiles;
import org.openkitty.custody.domain.Eligibility;
import org.openkitty.custody.domain.Model.Brought;

/**
 * Brings the file of a working place along after a revision was recorded on the branch it has checked out. It exists only
 * in a service started with writes, and it writes a file only when that file is as the previous revision had it.
 *
 * <p>The file is reached as {@link WorkingPlaces} reaches the files it reads: from the working tree's root one path segment
 * at a time, each opened relative to the directory handle before it and never through a symbolic link. The new content is
 * written to a temporary file in the target's own directory, through that directory's handle, and moved over the target
 * through the same handle, so a half-written file is never seen under the artefact's name. Nothing that is not a regular
 * file is replaced. On a platform without such directory handles (Windows) no working file is written at all, and
 * {@link #supported} says so: the custody rules then refuse a write to a branch that a working place has checked out.
 *
 * <p>"As the previous revision had it" is measured on bytes, and once more with every CR LF read as a line feed: in a
 * repository whose checkout converts line endings ({@code core.autocrlf}) a clean file differs from its blob in exactly
 * that. Such a file is given the new content with CR LF endings, as that checkout would write it. No Git configuration or
 * attribute is read for this: a file that is the previous content but for its line endings is treated so everywhere.
 *
 * <p>One step cannot be done by handle: the JDK has no way to create a directory relative to an open one. A missing
 * directory (a new artefact in a new folder) is therefore created by path, after checking that the path so far holds no
 * link, and then entered by handle without following one. If a link is put in the way in between, the directory is made
 * where the link points, empty, and the entering fails: the file is not written and the answer is {@code NOT_UPDATED}.
 */
public final class WorkingFileWriter implements WorkingFiles {

  private static final SecureRandom RANDOM = new SecureRandom();

  private final boolean byHandle;

  /** @param byHandle whether this platform reads directories by handle ({@link WorkingPlaces#supportedAt}) */
  public WorkingFileWriter(boolean byHandle) {
    this.byHandle = byHandle;
  }

  @Override
  public String workspaceId(Path root) {
    try {
      return WorkingPlaces.workspaceId(root.toRealPath());
    } catch (IOException gone) {
      return WorkingPlaces.workspaceId(root.toAbsolutePath().normalize());
    }
  }

  @Override
  public boolean supported() {
    return byHandle;
  }

  @Override
  public Standing inspect(Path root, String path, Optional<Previous> previous, byte[] content) {
    String[] segments = path.split("/", -1);
    if (!byHandle || !Arrays.stream(segments).allMatch(Eligibility::safeSegment)) {
      return Standing.UNREADABLE;
    }
    try {
      return walk(root.toRealPath(), segments, previous, content, false);
    } catch (IOException | RuntimeException failed) {
      return Standing.UNREADABLE;
    }
  }

  @Override
  public Brought bring(Path root, String path, Optional<Previous> previous, byte[] content) {
    String[] segments = path.split("/", -1);
    if (!byHandle || !Arrays.stream(segments).allMatch(Eligibility::safeSegment)) {
      return Brought.NOT_UPDATED;
    }
    try {
      return switch (walk(root.toRealPath(), segments, previous, content, true)) {
        case ABSENT -> previous.isPresent() ? Brought.LEFT_AS_DRAFT : Brought.UPDATED; // deleted here and not committed, or new
        case CLEAN -> Brought.UPDATED;
        case HOLDS_NEW -> Brought.UNCHANGED;
        case DRAFT -> Brought.LEFT_AS_DRAFT;
        case UNREADABLE -> Brought.NOT_UPDATED;
      };
    } catch (IOException | RuntimeException failed) {
      return Brought.NOT_UPDATED;
    }
  }

  /**
   * What the file is; with {@code write}, a file that is clean, or absent where the previous revision had none, is also
   * given the new content. Without it nothing is created, written or moved, and a file that would be given it in a folder
   * that cannot be written is {@code UNREADABLE}.
   */
  private static Standing walk(Path realRoot, String[] segments, Optional<Previous> previous, byte[] content, boolean write) throws IOException {
    SecureDirectoryStream<Path> directory = open(realRoot);
    try {
      Path walked = realRoot;
      for (int i = 0; i < segments.length - 1; i++) {
        Path name = Path.of(segments[i]);
        BasicFileAttributes attributes = attributes(directory, name);
        if (attributes == null) {
          if (previous.isEmpty() && !write && !Files.isWritable(walked)) {
            return Standing.UNREADABLE; // the folder could not be made here
          }
          if (previous.isPresent() || !write) {
            return Standing.ABSENT; // with a previous revision: the directory was removed here, a deletion that is someone's draft
          }
          // The one step by path (see the class comment): only where the path so far is the directory that is held open.
          if (!walked.toRealPath().equals(walked)) {
            return Standing.UNREADABLE;
          }
          Files.createDirectory(walked.resolve(segments[i]));
        } else if (!attributes.isDirectory()) {
          return Standing.DRAFT; // a link or a file where the directory was
        }
        SecureDirectoryStream<Path> below = secure(directory.newDirectoryStream(name, LinkOption.NOFOLLOW_LINKS));
        directory.close();
        directory = below;
        walked = walked.resolve(segments[i]);
      }
      Standing standing = file(directory, Path.of(segments[segments.length - 1]), previous, content, write);
      boolean replaced = standing == Standing.CLEAN || (standing == Standing.ABSENT && previous.isEmpty());
      // By path, which only answers a question: the writing itself is by handle. What changes after it is told as NOT_UPDATED.
      return !write && replaced && !Files.isWritable(walked) ? Standing.UNREADABLE : standing;
    } finally {
      directory.close();
    }
  }

  private static Standing file(SecureDirectoryStream<Path> directory, Path name, Optional<Previous> previous, byte[] content, boolean write) throws IOException {
    BasicFileAttributes attributes = attributes(directory, name);
    if (attributes == null) {
      if (previous.isEmpty() && write) {
        replace(directory, name, content, false);
      }
      return Standing.ABSENT;
    }
    if (!attributes.isRegularFile()) {
      return Standing.DRAFT;
    }
    boolean crLf = false;
    try (SeekableByteChannel channel = directory.newByteChannel(name, Set.of(StandardOpenOption.READ, LinkOption.NOFOLLOW_LINKS))) {
      long size = channel.size();
      if (size == content.length && Arrays.equals(readAll(channel, content.length), content)) {
        return Standing.HOLDS_NEW;
      }
      channel.position(0);
      if (previous.isEmpty() || size != previous.get().size() || !blobId(channel, size).equals(previous.get().blobId())) {
        // Not the bytes of either. A checkout that converts line endings wrote every line feed as CR LF: measured again so.
        channel.position(0);
        Optional<byte[]> asStored = size > MAX_CONVERTED_BYTES ? Optional.empty() : withLineFeeds(readAll(channel, (int) size));
        if (asStored.isEmpty()) {
          return Standing.DRAFT;
        }
        if (Arrays.equals(asStored.get(), content)) {
          return Standing.HOLDS_NEW;
        }
        if (previous.isEmpty() || asStored.get().length != previous.get().size() || !blobId(asStored.get()).equals(previous.get().blobId())) {
          return Standing.DRAFT;
        }
        crLf = true;
      }
    }
    if (write) {
      replace(directory, name, crLf ? withCrLf(content) : content, true);
    }
    return Standing.CLEAN;
  }

  /** The most bytes of a working file that are read to measure it with its line endings undone. */
  private static final long MAX_CONVERTED_BYTES = 2L * Eligibility.MAX_BYTES + 1024;

  /**
   * The bytes with every CR LF written as a line feed; empty unless every line ending is a CR LF and no carriage return
   * stands alone, which is what a converting checkout makes of content that held line feeds only.
   */
  static Optional<byte[]> withLineFeeds(byte[] bytes) {
    byte[] out = new byte[bytes.length];
    int n = 0;
    boolean any = false;
    for (int i = 0; i < bytes.length; i++) {
      byte b = bytes[i];
      if (b == '\r') {
        if (i + 1 == bytes.length || bytes[i + 1] != '\n') {
          return Optional.empty();
        }
        any = true;
        continue; // the line feed after it is kept
      }
      if (b == '\n' && (i == 0 || bytes[i - 1] != '\r')) {
        return Optional.empty();
      }
      out[n++] = b;
    }
    return any ? Optional.of(Arrays.copyOf(out, n)) : Optional.empty();
  }

  /** The content as a converting checkout writes it: every line feed as CR LF, unless it holds a carriage return already, as Git decides it. */
  static byte[] withCrLf(byte[] content) {
    int feeds = 0;
    for (byte b : content) {
      if (b == '\r') {
        return content;
      }
      if (b == '\n') {
        feeds++;
      }
    }
    byte[] out = new byte[content.length + feeds];
    int n = 0;
    for (byte b : content) {
      if (b == '\n') {
        out[n++] = '\r';
      }
      out[n++] = b;
    }
    return out;
  }

  /** Writes the content beside the target and moves it over the target, both through the directory's handle. */
  private static void replace(SecureDirectoryStream<Path> directory, Path name, byte[] content, boolean existing) throws IOException {
    byte[] random = new byte[8];
    RANDOM.nextBytes(random);
    // A dot name: no listing of this service shows it, should a crash leave it behind.
    Path temporary = Path.of(".custody-" + HexFormat.of().formatHex(random) + ".tmp");
    try {
      try (SeekableByteChannel out = directory.newByteChannel(temporary, Set.of(StandardOpenOption.CREATE_NEW, StandardOpenOption.WRITE, LinkOption.NOFOLLOW_LINKS))) {
        ByteBuffer buffer = ByteBuffer.wrap(content);
        while (buffer.hasRemaining()) {
          out.write(buffer);
        }
      }
      if (existing) {
        // The file keeps who may read and run it.
        PosixFileAttributeView before = directory.getFileAttributeView(name, PosixFileAttributeView.class, LinkOption.NOFOLLOW_LINKS);
        PosixFileAttributeView after = directory.getFileAttributeView(temporary, PosixFileAttributeView.class, LinkOption.NOFOLLOW_LINKS);
        if (before != null && after != null) {
          after.setPermissions(before.readAttributes().permissions());
        }
      }
      // Looked at once more: a rename replaces whatever has the name, and only a regular file, or nothing, may be replaced.
      BasicFileAttributes now = attributes(directory, name);
      if (now == null ? existing : !now.isRegularFile() || !existing) {
        throw new IOException("the target changed while it was written");
      }
      directory.move(temporary, directory, name);
    } catch (IOException | RuntimeException failed) {
      try {
        directory.deleteFile(temporary);
      } catch (IOException alreadyGone) {
        // moved, or never created
      }
      throw failed;
    }
  }

  private static BasicFileAttributes attributes(SecureDirectoryStream<Path> directory, Path name) throws IOException {
    try {
      return directory.getFileAttributeView(name, BasicFileAttributeView.class, LinkOption.NOFOLLOW_LINKS).readAttributes();
    } catch (NoSuchFileException absent) {
      return null;
    }
  }

  private static SecureDirectoryStream<Path> open(Path realRoot) throws IOException {
    return secure(Files.newDirectoryStream(realRoot));
  }

  private static SecureDirectoryStream<Path> secure(DirectoryStream<Path> stream) throws IOException {
    if (stream instanceof SecureDirectoryStream<Path> secure) {
      return secure;
    }
    stream.close();
    throw new IOException("this platform cannot hold a directory open");
  }

  private static byte[] readAll(SeekableByteChannel channel, int size) throws IOException {
    ByteBuffer buffer = ByteBuffer.allocate(size);
    while (buffer.hasRemaining() && channel.read(buffer) >= 0) {
      // read until the buffer is full or the file ends
    }
    return buffer.hasRemaining() ? Arrays.copyOf(buffer.array(), buffer.position()) : buffer.array();
  }

  private static String blobId(byte[] bytes) {
    try {
      MessageDigest digest = MessageDigest.getInstance("SHA-1");
      digest.update(("blob " + bytes.length + "\0").getBytes(StandardCharsets.US_ASCII));
      return HexFormat.of().formatHex(digest.digest(bytes));
    } catch (NoSuchAlgorithmException e) {
      throw new IllegalStateException("SHA-1 is a required JDK algorithm", e);
    }
  }

  /** The Git blob id of the file's bytes, read in pieces: the file may be larger than anything this service serves. */
  private static String blobId(SeekableByteChannel channel, long size) throws IOException {
    try {
      MessageDigest digest = MessageDigest.getInstance("SHA-1");
      digest.update(("blob " + size + "\0").getBytes(StandardCharsets.US_ASCII));
      ByteBuffer buffer = ByteBuffer.allocate(64 * 1024);
      long read = 0;
      while (read < size) {
        buffer.clear();
        int n = channel.read(buffer);
        if (n < 0) {
          break;
        }
        digest.update(buffer.array(), 0, n);
        read += n;
      }
      return read == size && channel.read(ByteBuffer.allocate(1)) < 0 ? HexFormat.of().formatHex(digest.digest()) : "";
    } catch (NoSuchAlgorithmException e) {
      throw new IllegalStateException("SHA-1 is a required JDK algorithm", e);
    }
  }
}
