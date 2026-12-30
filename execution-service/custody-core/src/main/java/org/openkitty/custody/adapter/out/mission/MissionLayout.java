package org.openkitty.custody.adapter.out.mission;

import java.util.Objects;
import org.yaml.snakeyaml.error.YAMLException;
import tools.jackson.core.JacksonException;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.time.OffsetDateTime;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.regex.Pattern;
import java.util.stream.Stream;
import org.openkitty.custody.application.port.out.Arrangement;
import org.openkitty.custody.domain.Eligibility;
import org.openkitty.custody.application.Lru;
import org.openkitty.custody.domain.Located;
import org.openkitty.custody.domain.UndertakingRecord;
import org.openkitty.custody.application.port.out.MaterialStore;
import org.openkitty.custody.application.port.out.MaterialStore.Entry;
import org.openkitty.custody.application.port.out.MaterialStore.EntryKind;
import org.openkitty.custody.application.port.out.MaterialStore.MaterialMissing;
import org.yaml.snakeyaml.LoaderOptions;
import org.yaml.snakeyaml.Yaml;
import org.yaml.snakeyaml.constructor.SafeConstructor;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/**
 * The Mission arrangement, and the one place that knows how Core lays a Mission out (D7): a directory
 * {@code kitty-specs/<dir>/} whose {@code meta.json} carries a ULID {@code mission_id}, Events' archived records beside it,
 * and the Mission Type definition the Mission recorded under {@code mission-type/}.
 *
 * <p>Every cache here is keyed by an object id, so none can serve stale material (D10).
 */
public final class MissionLayout implements Arrangement {

  static final String ROOT = "kitty-specs";
  static final String RECORD = "meta.json";
  static final String DEFINITION_DIR = "mission-type";
  static final String DEFINITION_SUFFIX = ".mission-type.yaml";
  /** Events' own records, archived in the Mission's directory by earlier releases. Custody does not serve them. */
  static final Set<String> EVENTS_RECORDS = Set.of("status.events.jsonl", "status.json", "mission-events.jsonl");

  static final String EVENTS_RECORD = "events_record";

  private static final Pattern ULID = Pattern.compile("^[0-9A-HJKMNP-TV-Z]{26}$");
  private static final JsonMapper JSON = JsonMapper.builder().build();
  private static final Held NOTHING = new Held(Map.of(), Set.of(), Set.of());
  private static final String NO_ROOT = "";
  /** What a record may contribute to an answer: a name or a title, not a document. */
  private static final int MAX_TEXT = 512;
  private static final int MAX_PATTERNS = 512;
  private static final int MAX_PATTERN_LENGTH = 256;

  private final MaterialStore store;
  /** Commit to the id of its {@code kitty-specs} tree; the undertakings are kept once per tree, however many commits share it. */
  private final Lru<String, String> rootTreeOfCommit = new Lru<>(50_000);
  private final Lru<String, Held> byRootTree = new Lru<>(1_024);
  private final Lru<String, Reading> byDirectory = new Lru<>(100_000);
  private final Lru<String, Reading> byRecordBlob = new Lru<>(20_000);
  private final Lru<String, Kinds> kindsByTree = new Lru<>(20_000);
  private final Lru<String, Kinds> kindsByDefinitionBlob = new Lru<>(256);

  public MissionLayout(MaterialStore store) {
    this.store = Objects.requireNonNull(store, "store");
  }

  record Identified(String missionId, UndertakingRecord record) {}

  /** What a directory's record says: the Mission it identifies, or none; {@code damaged} when it cannot be understood. */
  private record Reading(Optional<Identified> mission, boolean damaged) {
    static final Reading NO_MISSION = new Reading(Optional.empty(), false);
    static final Reading DAMAGED = new Reading(Optional.empty(), true);
  }

  /**
   * What one {@code kitty-specs} tree holds, which identities more than one of its directories claims, and which
   * directories have a record that cannot be understood.
   */
  private record Held(Map<String, Located> undertakings, Set<String> contested, Set<String> unidentified) {}

  @Override
  public String name() {
    return "mission";
  }

  @Override
  public Map<String, Located> undertakingsAt(String commitId) {
    return heldAt(commitId).undertakings();
  }

  @Override
  public Set<String> contestedAt(String commitId) {
    return heldAt(commitId).contested();
  }

  @Override
  public Set<String> unidentifiedAt(String commitId) {
    return heldAt(commitId).unidentified();
  }

  private Held heldAt(String commitId) {
    String rootTree =
        rootTreeOfCommit.get(
            commitId,
            id -> {
              // A commit that is not there is not a commit that holds nothing.
              String tree = store.commit(id).orElseThrow(() -> new MaterialMissing("the commit cannot be read", null)).treeId();
              return store.entry(tree, ROOT).filter(root -> root.kind() == EntryKind.TREE).map(Entry::id).orElse(NO_ROOT);
            });
    return rootTree.equals(NO_ROOT) ? NOTHING : byRootTree.get(rootTree, this::readRoot);
  }

  private Held readRoot(String rootTreeId) {
    Map<String, Located> found = new HashMap<>();
    Set<String> contested = new HashSet<>();
    Set<String> unidentified = new HashSet<>();
    for (Entry directory : store.children(rootTreeId)) {
      // A tree entry's name is repository content: one that is no plain segment (`..`, `a/b`, a dot name) is never a path.
      if (directory.kind() != EntryKind.TREE || !Eligibility.safeSegment(directory.name())) {
        continue;
      }
      // Keyed by name and tree: the handle falls back to the directory's name.
      Reading reading = byDirectory.get(directory.id() + "/" + directory.name(), key -> identify(directory));
      String path = ROOT + "/" + directory.name();
      if (reading.damaged()) {
        unidentified.add(path);
      }
      reading
          .mission()
          .filter(mission -> found.putIfAbsent(mission.missionId(), new Located(path, directory.id(), mission.record())) != null)
          .ifPresent(mission -> contested.add(mission.missionId()));
    }
    return new Held(Map.copyOf(found), Set.copyOf(contested), Set.copyOf(unidentified));
  }

  private Reading identify(Entry directory) {
    Optional<Entry> record = store.entry(directory.id(), RECORD).filter(entry -> entry.kind() == EntryKind.FILE);
    if (record.isEmpty()) {
      return Reading.NO_MISSION;
    }
    return byRecordBlob.get(
        record.get().id() + "/" + directory.name(),
        key ->
            store.blobSize(record.get().id()) > Eligibility.MAX_BYTES
                ? Reading.DAMAGED
                : document(store.blob(record.get().id())).map(meta -> new Reading(identified(meta, directory.name()), false)).orElse(Reading.DAMAGED));
  }

  /** The Mission a {@code meta.json} identifies; empty when it carries no ULID {@code mission_id} or is no JSON. */
  static Optional<Identified> parse(byte[] metaJson, String directoryName) {
    return document(metaJson).flatMap(meta -> identified(meta, directoryName));
  }

  /** The JSON document; empty when the bytes are none, as an empty file or one with conflict markers is not. */
  private static Optional<JsonNode> document(byte[] metaJson) {
    try {
      return Optional.ofNullable(JSON.readTree(metaJson)).filter(meta -> !meta.isMissingNode());
    } catch (JacksonException unreadable) {
      return Optional.empty();
    }
  }

  private static Optional<Identified> identified(JsonNode meta, String directoryName) {
    return text(meta, "mission_id")
        .filter(missionId -> ULID.matcher(missionId).matches())
        .map(
            missionId ->
                new Identified(
                    missionId,
                    new UndertakingRecord(
                        text(meta, "mission_slug").or(() -> text(meta, "slug")).orElse(directoryName),
                        text(meta, "friendly_name"),
                        text(meta, "mission_type"),
                        text(meta, "created_at").filter(MissionLayout::isDateTime),
                        text(meta, "mission_branch"),
                        text(meta, "target_branch"))));
  }

  private static Optional<String> text(JsonNode node, String key) {
    return Optional.ofNullable(node)
        .map(object -> object.get(key))
        .filter(value -> value.isString() && !value.asString().isBlank())
        .map(JsonNode::asString)
        // A copy, cut to size: the parsed document is not kept alive by a substring of it.
        .map(text -> new String(text.length() > MAX_TEXT ? text.substring(0, MAX_TEXT) : text));
  }

  /** A timestamp is served as recorded; a value that is no timestamp is not served. */
  private static boolean isDateTime(String value) {
    try {
      OffsetDateTime.parse(value);
      return true;
    } catch (DateTimeParseException notATimestamp) {
      return false;
    }
  }

  @Override
  public Optional<String> withheld(String artefactId) {
    // Case-insensitively: on a case-insensitive file system STATUS.JSON names the same file.
    return EVENTS_RECORDS.contains(artefactId.toLowerCase(java.util.Locale.ROOT)) ? Optional.of(EVENTS_RECORD) : Optional.empty();
  }

  @Override
  public Kinds kindsOf(String undertakingTreeId) {
    return kindsByTree.get(undertakingTreeId, this::readKinds);
  }

  private Kinds readKinds(String undertakingTreeId) {
    Optional<Entry> directory = store.entry(undertakingTreeId, DEFINITION_DIR).filter(entry -> entry.kind() == EntryKind.TREE);
    if (directory.isEmpty()) {
      return Kinds.NONE;
    }
    List<Entry> definitions =
        store.children(directory.get().id()).stream().filter(entry -> entry.kind() == EntryKind.FILE && entry.name().endsWith(DEFINITION_SUFFIX)).toList();
    if (definitions.size() != 1 || store.blobSize(definitions.get(0).id()) > Eligibility.MAX_BYTES) {
      return Kinds.NONE; // none, or several: the Mission recorded no single definition to read a name from
    }
    return kindsByDefinitionBlob.get(definitions.get(0).id(), blobId -> DeclaredArtefacts.read(store.blob(blobId)));
  }

  @Override
  public Optional<String> locateOnDisk(Path workingTreeRoot, String undertakingId) {
    Path root = workingTreeRoot.resolve(ROOT);
    if (!Files.isDirectory(root, LinkOption.NOFOLLOW_LINKS)) {
      return Optional.empty();
    }
    byte[] needle = undertakingId.getBytes(StandardCharsets.US_ASCII);
    Optional<String> found = Optional.empty();
    try (Stream<Path> directories = Files.list(root)) {
      for (Path directory : directories.sorted().toList()) {
        Path record = directory.resolve(RECORD);
        if (!Eligibility.safeSegment(directory.getFileName().toString())
            || !Files.isDirectory(directory, LinkOption.NOFOLLOW_LINKS)
            || !Files.isRegularFile(record, LinkOption.NOFOLLOW_LINKS)) {
          continue;
        }
        if (Files.size(record) > Eligibility.MAX_BYTES) {
          continue;
        }
        byte[] bytes = Files.readAllBytes(record);
        String name = directory.getFileName().toString();
        if (contains(bytes, needle) && parse(bytes, name).filter(mission -> mission.missionId().equals(undertakingId)).isPresent()) {
          if (found.isPresent()) {
            return Optional.empty();
          }
          found = Optional.of(ROOT + "/" + name);
        }
      }
    } catch (IOException unreadable) {
      return Optional.empty();
    }
    return found;
  }

  private static boolean contains(byte[] haystack, byte[] needle) {
    outer:
    for (int i = 0; i <= haystack.length - needle.length; i++) {
      for (int j = 0; j < needle.length; j++) {
        if (haystack[i + j] != needle[j]) {
          continue outer;
        }
      }
      return true;
    }
    return false;
  }

  /**
   * What a recorded Mission Type definition calls the files it declares: every mapping in the document that carries an
   * {@code artifact_key} and a {@code path_pattern} (its {@code expected_output_artifacts} and {@code expected_input_artifacts}),
   * in document order. The service keeps no list of file kinds of its own.
   */
  static final class DeclaredArtefacts implements Kinds {

    private record Declared(String key, String[] pattern) {}

    private final List<Declared> declared;

    private DeclaredArtefacts(List<Declared> declared) {
      this.declared = declared;
    }

    static Kinds read(byte[] definitionYaml) {
      List<Declared> declared = new ArrayList<>();
      try {
        Object document = new Yaml(new SafeConstructor(new LoaderOptions())).load(new String(definitionYaml, StandardCharsets.UTF_8));
        collect(document, declared, Collections.newSetFromMap(new IdentityHashMap<>()));
      } catch (YAMLException | IllegalArgumentException | ClassCastException unreadable) {
        // The parser lets a value that is not of the type it is tagged with escape as the converter's own exception.
        return Kinds.NONE;
      }
      return declared.isEmpty() ? Kinds.NONE : new DeclaredArtefacts(List.copyOf(declared));
    }

    /** @param seen the collections already read: an alias can make a document contain itself */
    private static void collect(Object node, List<Declared> declared, Set<Object> seen) {
      if ((node instanceof Map<?, ?> || node instanceof List<?>) && !seen.add(node)) {
        return;
      }
      if (node instanceof Map<?, ?> map) {
        if (declared.size() < MAX_PATTERNS
            && map.get("artifact_key") instanceof String key
            && map.get("path_pattern") instanceof String pattern
            && !pattern.isBlank()
            && pattern.length() <= MAX_PATTERN_LENGTH
            && key.length() <= MAX_PATTERN_LENGTH) {
          // A trailing slash names a directory: everything below it.
          declared.add(new Declared(key, (pattern.endsWith("/") ? pattern + "*/**" : pattern).split("/", -1)));
        }
        map.values().forEach(value -> collect(value, declared, seen));
      } else if (node instanceof List<?> list) {
        list.forEach(value -> collect(value, declared, seen));
      }
    }

    @Override
    public Optional<String> kindOf(String artefactId) {
      String[] path = artefactId.split("/", -1);
      return declared.stream().filter(entry -> matches(entry.pattern(), path)).map(Declared::key).findFirst();
    }

    /**
     * A glob over path segments: a {@code **} segment matches any number of segments, a {@code *} within a segment any
     * run of characters. The pattern is repository content, so it is matched with the two-pointer algorithm (one
     * remembered star, no recursion, no regular expression): time is bounded by pattern length times path length.
     */
    static boolean matches(String[] pattern, String[] path) {
      int p = 0;
      int s = 0;
      int star = -1;
      int resume = 0;
      while (s < path.length) {
        if (p < pattern.length && pattern[p].equals("**")) {
          star = p++;
          resume = s;
        } else if (p < pattern.length && segmentMatches(pattern[p], path[s])) {
          p++;
          s++;
        } else if (star >= 0) {
          p = star + 1;
          s = ++resume;
        } else {
          return false;
        }
      }
      while (p < pattern.length && pattern[p].equals("**")) {
        p++;
      }
      return p == pattern.length;
    }

    private static boolean segmentMatches(String pattern, String text) {
      int p = 0;
      int t = 0;
      int star = -1;
      int resume = 0;
      while (t < text.length()) {
        if (p < pattern.length() && pattern.charAt(p) == '*') {
          star = p++;
          resume = t;
        } else if (p < pattern.length() && pattern.charAt(p) == text.charAt(t)) {
          p++;
          t++;
        } else if (star >= 0) {
          p = star + 1;
          t = ++resume;
        } else {
          return false;
        }
      }
      while (p < pattern.length() && pattern.charAt(p) == '*') {
        p++;
      }
      return p == pattern.length();
    }
  }
}
