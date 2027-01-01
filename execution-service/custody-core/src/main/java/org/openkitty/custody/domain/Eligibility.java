package org.openkitty.custody.domain;

import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.text.Normalizer;
import java.util.List;
import java.util.Locale;
import java.util.Optional;

/**
 * Which artefact names are served, and what a served artefact's bytes must be. An artefact id is the path relative to its
 * undertaking's directory, with {@code /} separators.
 */
public final class Eligibility {

  /** The read cap (D12). */
  public static final int MAX_BYTES = 2 * 1024 * 1024;

  public static final int MAX_ID_LENGTH = 512;

  public static final String DOT_SEGMENT = "dot_segment";
  public static final String SYMBOLIC_LINK = "symbolic_link";
  public static final String CREDENTIAL_NAME = "credential_name";
  public static final String NOT_A_FILE = "not_a_file";
  public static final String OUTSIDE_UNDERTAKING = "outside_undertaking";

  private static final List<String> CREDENTIAL_SUFFIXES = List.of(".pem", ".key", ".p12", ".pfx", ".keystore", ".jks");
  private static final List<String> CREDENTIAL_PREFIXES = List.of(".env", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519");
  private static final List<String> CREDENTIAL_WORDS = List.of("credentials", "secret", "token");

  private Eligibility() {}

  /**
   * Whether a name read from the store or from a directory may be one path segment: not empty, not {@code .} or
   * {@code ..}, no dot name, and no separator or NUL inside it. A Git tree can carry an entry named {@code ../x}; such an
   * entry is never turned into a path.
   */
  public static boolean safeSegment(String name) {
    return name != null && !name.isEmpty() && !name.startsWith(".") && name.indexOf('/') < 0 && name.indexOf('\\') < 0 && name.indexOf('\0') < 0;
  }

  /** Whether the text is a well-formed artefact id at all: relative, forward slashes, no empty, {@code .} or {@code ..} segment. */
  public static boolean wellFormed(String id) {
    if (id == null || id.isEmpty() || id.length() > MAX_ID_LENGTH || id.startsWith("/") || id.endsWith("/")) {
      return false;
    }
    if (id.indexOf('\\') >= 0 || id.indexOf('\0') >= 0 || (id.length() > 1 && id.charAt(1) == ':')) {
      return false;
    }
    for (String segment : id.split("/", -1)) {
      if (segment.isEmpty() || segment.equals(".") || segment.equals("..")) {
        return false;
      }
    }
    return true;
  }

  /**
   * A name as a file system that folds case and normalises Unicode sees it: NFC, then upper and lower case. Two names with
   * the same folding are one file on such a file system (macOS, Windows). This approximates Unicode's full case folding;
   * it is not the table of any one file system.
   */
  public static String folded(String name) {
    return Normalizer.normalize(Normalizer.normalize(name, Normalizer.Form.NFC).toUpperCase(Locale.ROOT).toLowerCase(Locale.ROOT), Normalizer.Form.NFC);
  }

  /**
   * A name with its compatibility spellings undone as well (NFKC, then case): a long s is an s, a full-width letter the
   * plain one. What a rule protects by name it protects under every spelling that folds to that name.
   */
  public static String foldedForRules(String name) {
    return Normalizer.normalize(Normalizer.normalize(name, Normalizer.Form.NFKC).toUpperCase(Locale.ROOT).toLowerCase(Locale.ROOT), Normalizer.Form.NFKC);
  }

  /** Why a well-formed id is refused by its name alone; empty when the name is eligible. */
  public static Optional<String> refusalByName(String id) {
    String[] segments = id.split("/");
    for (String segment : segments) {
      if (segment.startsWith(".")) {
        return Optional.of(DOT_SEGMENT);
      }
    }
    return credentialLike(segments[segments.length - 1]) ? Optional.of(CREDENTIAL_NAME) : Optional.empty();
  }

  /**
   * A file name that looks like a credential store. A Markdown file whose name mentions a token, a secret or credentials is
   * prose about them (a work package titled "token refresh"), not a store, and stays eligible.
   */
  static boolean credentialLike(String fileName) {
    String name = foldedForRules(fileName);
    if (CREDENTIAL_SUFFIXES.stream().anyMatch(name::endsWith) || CREDENTIAL_PREFIXES.stream().anyMatch(name::startsWith)) {
      return true;
    }
    return !name.endsWith(".md") && CREDENTIAL_WORDS.stream().anyMatch(name::contains);
  }

  /** The media type of an artefact, from its extension. Every served artefact is UTF-8 text. */
  public static String mediaType(String id) {
    String name = id.toLowerCase(Locale.ROOT);
    int dot = name.lastIndexOf('.');
    String extension = dot < 0 || dot < name.lastIndexOf('/') ? "" : name.substring(dot + 1);
    return switch (extension) {
      case "md" -> "text/markdown";
      case "json" -> "application/json";
      case "jsonl" -> "application/x-ndjson";
      case "yaml", "yml" -> "application/yaml";
      case "csv" -> "text/csv";
      default -> "text/plain";
    };
  }

  /** Text is valid UTF-8 without a NUL. */
  public static boolean isText(byte[] bytes) {
    for (byte b : bytes) {
      if (b == 0) {
        return false;
      }
    }
    try {
      StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(bytes));
      return true;
    } catch (CharacterCodingException e) {
      return false;
    }
  }

  public static String sha256(byte[] bytes) {
    try {
      return "sha256:" + java.util.HexFormat.of().formatHex(java.security.MessageDigest.getInstance("SHA-256").digest(bytes));
    } catch (java.security.NoSuchAlgorithmException e) {
      throw new IllegalStateException("SHA-256 is a required JDK algorithm", e);
    }
  }
}
