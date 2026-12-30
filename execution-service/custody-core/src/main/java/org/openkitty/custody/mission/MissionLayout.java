package org.openkitty.custody.mission;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.time.OffsetDateTime;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.regex.Pattern;
import java.util.stream.Stream;
import org.openkitty.custody.Arrangement;
import org.openkitty.custody.Eligibility;
import org.openkitty.custody.Lru;
import org.openkitty.custody.store.MaterialStore;
import org.openkitty.custody.store.MaterialStore.Entry;
import org.openkitty.custody.store.MaterialStore.EntryKind;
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
  private static final Map<String, Located> NO_UNDERTAKINGS = Map.of();

  private final MaterialStore store;
  private final Lru<String, Map<String, Located>> byCommit = new Lru<>(20_000);
  private final Lru<String, Map<String, Located>> byRootTree = new Lru<>(1_024);
  private final Lru<String, Optional<Identified>> byDirectory = new Lru<>(100_000);
  private final Lru<String, Optional<Identified>> byRecordBlob = new Lru<>(20_000);
  private final Lru<String, Kinds> kindsByTree = new Lru<>(20_000);
  private final Lru<String, Kinds> kindsByDefinitionBlob = new Lru<>(256);

  public MissionLayout(MaterialStore store) {
    this.store = store;
  }

  record Identified(String missionId, UndertakingRecord record) {}

  @Override
  public String name() {
    return "mission";
  }

  @Override
  public Map<String, Located> undertakingsAt(String commitId) {
    return byCommit.get(
        commitId,
        id ->
            store
                .commit(id)
                .flatMap(commit -> store.entry(commit.treeId(), ROOT))
                .filter(root -> root.kind() == EntryKind.TREE)
                .map(root -> byRootTree.get(root.id(), this::readRoot))
                .orElse(NO_UNDERTAKINGS));
  }

  private Map<String, Located> readRoot(String rootTreeId) {
    Map<String, Located> found = new HashMap<>();
    for (Entry directory : store.children(rootTreeId)) {
      if (directory.kind() != EntryKind.TREE) {
        continue;
      }
      // Keyed by name and tree: the handle falls back to the directory's name.
      Optional<Identified> identified = byDirectory.get(directory.id() + "/" + directory.name(), key -> identify(directory));
      identified.ifPresent(mission -> found.putIfAbsent(mission.missionId(), new Located(ROOT + "/" + directory.name(), directory.id(), mission.record())));
    }
    return Map.copyOf(found);
  }

  private Optional<Identified> identify(Entry directory) {
    Optional<Entry> record = store.entry(directory.id(), RECORD).filter(entry -> entry.kind() == EntryKind.FILE);
    if (record.isEmpty()) {
      return Optional.empty();
    }
    Optional<Identified> parsed =
        byRecordBlob.get(record.get().id() + "/" + directory.name(), key -> store.blobSize(record.get().id()) > Eligibility.MAX_BYTES
            ? Optional.empty()
            : parse(store.blob(record.get().id()), directory.name()));
    return parsed;
  }

  /** The Mission a {@code meta.json} identifies; empty when it carries no ULID {@code mission_id}. */
  static Optional<Identified> parse(byte[] metaJson, String directoryName) {
    JsonNode meta;
    try {
      meta = JSON.readTree(metaJson);
    } catch (RuntimeException unreadable) {
      return Optional.empty();
    }
    String missionId = text(meta, "mission_id");
    if (missionId == null || !ULID.matcher(missionId).matches()) {
      return Optional.empty();
    }
    String handle = text(meta, "mission_slug");
    if (handle == null) {
      handle = text(meta, "slug");
    }
    return Optional.of(
        new Identified(
            missionId,
            new UndertakingRecord(
                handle == null ? directoryName : handle,
                text(meta, "friendly_name"),
                text(meta, "mission_type"),
                dateTime(text(meta, "created_at")),
                text(meta, "mission_branch"),
                text(meta, "target_branch"))));
  }

  private static String text(JsonNode node, String key) {
    JsonNode value = node == null ? null : node.get(key);
    return value != null && value.isString() && !value.asString().isBlank() ? value.asString() : null;
  }

  private static String dateTime(String value) {
    if (value == null) {
      return null;
    }
    try {
      OffsetDateTime.parse(value);
      return value; // served as recorded; a value that is no timestamp is not served
    } catch (DateTimeParseException notATimestamp) {
      return null;
    }
  }

  @Override
  public Optional<String> withheld(String artefactId) {
    return EVENTS_RECORDS.contains(artefactId) ? Optional.of(EVENTS_RECORD) : Optional.empty();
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
    try (Stream<Path> directories = Files.list(root)) {
      for (Path directory : directories.sorted().toList()) {
        Path record = directory.resolve(RECORD);
        if (!Files.isDirectory(directory, LinkOption.NOFOLLOW_LINKS) || !Files.isRegularFile(record, LinkOption.NOFOLLOW_LINKS)) {
          continue;
        }
        if (Files.size(record) > Eligibility.MAX_BYTES) {
          continue;
        }
        byte[] bytes = Files.readAllBytes(record);
        String name = directory.getFileName().toString();
        if (contains(bytes, needle) && parse(bytes, name).filter(mission -> mission.missionId().equals(undertakingId)).isPresent()) {
          return Optional.of(ROOT + "/" + name);
        }
      }
    } catch (IOException unreadable) {
      return Optional.empty();
    }
    return Optional.empty();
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

    private record Declared(String key, Pattern pattern) {}

    private final List<Declared> declared;

    private DeclaredArtefacts(List<Declared> declared) {
      this.declared = declared;
    }

    static Kinds read(byte[] definitionYaml) {
      List<Declared> declared = new ArrayList<>();
      try {
        collect(new Yaml(new SafeConstructor(new LoaderOptions())).load(new String(definitionYaml, StandardCharsets.UTF_8)), declared);
      } catch (RuntimeException unreadable) {
        return Kinds.NONE;
      }
      return declared.isEmpty() ? Kinds.NONE : new DeclaredArtefacts(List.copyOf(declared));
    }

    private static void collect(Object node, List<Declared> declared) {
      if (node instanceof Map<?, ?> map) {
        if (map.get("artifact_key") instanceof String key && map.get("path_pattern") instanceof String pattern && !pattern.isBlank()) {
          declared.add(new Declared(key, glob(pattern)));
        }
        map.values().forEach(value -> collect(value, declared));
      } else if (node instanceof List<?> list) {
        list.forEach(value -> collect(value, declared));
      }
    }

    /** {@code *} matches within one segment, {@code **} across segments, a trailing {@code /} everything below the directory. */
    private static Pattern glob(String pattern) {
      StringBuilder regex = new StringBuilder();
      String body = pattern.endsWith("/") ? pattern + "**" : pattern;
      for (int i = 0; i < body.length(); i++) {
        char c = body.charAt(i);
        if (c == '*') {
          boolean deep = i + 1 < body.length() && body.charAt(i + 1) == '*';
          regex.append(deep ? ".*" : "[^/]*");
          i += deep ? 1 : 0;
        } else {
          regex.append(Pattern.quote(String.valueOf(c)));
        }
      }
      return Pattern.compile(regex.toString());
    }

    @Override
    public String kindOf(String artefactId) {
      for (Declared entry : declared) {
        if (entry.pattern().matcher(artefactId).matches()) {
          return entry.key();
        }
      }
      return null;
    }
  }
}
