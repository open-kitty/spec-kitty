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
import java.util.HashMap;
import java.util.HashSet;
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
import org.openkitty.custody.domain.Model.DefinitionProvenance;
import org.openkitty.custody.domain.Model.Direction;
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
  /** What the Mission recorded about where its definition came from, beside the definition. */
  static final String PROVENANCE = "provenance.yaml";
  /** Events' own records, archived in the Mission's directory by earlier releases. Custody does not serve them. */
  static final Set<String> EVENTS_RECORDS = Set.of("status.events.jsonl", "status.json", "mission-events.jsonl");

  static final String EVENTS_RECORD = "events_record";
  /** Why {@code meta.json} is not written as an artefact: it establishes which Mission the directory is. */
  static final String UNDERTAKING_RECORD = "undertaking_record";
  /** Why nothing under {@code mission-type/} is: the Mission runs from the definition it recorded at its creation. */
  static final String RECORDED_DEFINITION = "recorded_definition";
  /** Why {@code lanes.json} is not: Core writes it, and it decides the workspaces of the Mission's lanes. */
  static final String LANE_RECORD = "lane_record";
  /** Why a name of the Windows 8.3 alias form is not, at the top of a Mission's directory: it can be a protected name's. */
  static final String SHORT_NAME_ALIAS = "short_name_alias";
  static final String LANES = "lanes.json";
  /** Up to eight characters holding {@code ~} and a digit, and an extension of up to three: what Windows gives a long name. */
  private static final Pattern SHORT_NAME = Pattern.compile("(?=[^.]{1,8}(\\.|$))[^.~]*~[0-9]+(\\.[^.]{0,3})?");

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
  private final Lru<String, Optional<Definition>> definitionByTree = new Lru<>(20_000);
  private final Lru<String, Optional<DeclaredArtefacts>> declaredByDefinitionBlob = new Lru<>(256);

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
    // Under every spelling that folds to the name: on a case-insensitive file system STATUS.JSON names the same file.
    return EVENTS_RECORDS.contains(Eligibility.foldedForRules(artefactId)) ? Optional.of(EVENTS_RECORD) : Optional.empty();
  }

  @Override
  public Optional<String> notWritable(String artefactId) {
    // Under every spelling that folds to the name, as withheld: META.JSON names the record on a file system that folds case.
    String name = Eligibility.foldedForRules(artefactId);
    if (name.equals(RECORD)) {
      return Optional.of(UNDERTAKING_RECORD);
    }
    if (name.equals(LANES)) {
      return Optional.of(LANE_RECORD);
    }
    // Only the first segment can reach a protected name: they are all at the top of the Mission's directory.
    int slash = name.indexOf('/');
    if (SHORT_NAME.matcher(slash < 0 ? name : name.substring(0, slash)).matches()) {
      return Optional.of(SHORT_NAME_ALIAS);
    }
    return name.equals(DEFINITION_DIR) || name.startsWith(DEFINITION_DIR + "/") ? Optional.of(RECORDED_DEFINITION) : Optional.empty();
  }

  @Override
  public Optional<Definition> definitionOf(String undertakingTreeId) {
    return definitionByTree.get(undertakingTreeId, this::readDefinition);
  }

  private Optional<Definition> readDefinition(String undertakingTreeId) {
    Optional<Entry> directory = store.entry(undertakingTreeId, DEFINITION_DIR).filter(entry -> entry.kind() == EntryKind.TREE);
    if (directory.isEmpty()) {
      return Optional.empty();
    }
    List<Entry> recorded = store.children(directory.get().id());
    List<Entry> definitions = recorded.stream().filter(entry -> entry.kind() == EntryKind.FILE && entry.name().endsWith(DEFINITION_SUFFIX)).toList();
    if (definitions.size() != 1 || store.blobSize(definitions.get(0).id()) > Eligibility.MAX_BYTES) {
      return Optional.empty(); // none, or several: the Mission recorded no single definition to read
    }
    Entry file = definitions.get(0);
    String id = file.name().substring(0, file.name().length() - DEFINITION_SUFFIX.length());
    // The file's name is repository content, and it becomes an artefact id and the definition's name.
    if (id.isEmpty() || id.length() > MAX_PATTERN_LENGTH || !Eligibility.safeSegment(file.name())) {
      return Optional.empty();
    }
    Optional<DefinitionProvenance> provenance =
        recorded.stream()
            .filter(entry -> entry.kind() == EntryKind.FILE && entry.name().equals(PROVENANCE) && store.blobSize(entry.id()) <= Eligibility.MAX_BYTES)
            .findFirst()
            .flatMap(entry -> provenance(store.blob(entry.id())));
    return declaredByDefinitionBlob
        .get(file.id(), blobId -> DeclaredArtefacts.read(store.blob(blobId)))
        .map(declared -> new Definition(id, DEFINITION_DIR + "/" + file.name(), provenance, declared.declared(), declared));
  }

  /** The recorded provenance; empty when the file is no YAML mapping. Each value is a scalar, cut to size; anything else is left out. */
  static Optional<DefinitionProvenance> provenance(byte[] provenanceYaml) {
    Object document;
    try {
      document = new Yaml(new SafeConstructor(new LoaderOptions())).load(new String(provenanceYaml, StandardCharsets.UTF_8));
    } catch (YAMLException | IllegalArgumentException | ClassCastException unreadable) {
      return Optional.empty();
    }
    if (!(document instanceof Map<?, ?> recorded)) {
      return Optional.empty();
    }
    return Optional.of(
        new DefinitionProvenance(
            scalar(recorded.get("source")),
            scalar(recorded.get("activation")),
            scalar(recorded.get("revision")),
            scalar(recorded.get("governance_fingerprint")),
            scalar(recorded.get("source_fingerprint")),
            scalar(recorded.get("pack")),
            scalar(recorded.get("lifecycle_pack")),
            scalar(recorded.get("sha256"))));
  }

  /** A scalar of a YAML document as bounded text; empty for a blank, a collection or nothing. */
  private static Optional<String> scalar(Object value) {
    if (!(value instanceof String || value instanceof Number || value instanceof Boolean)) {
      return Optional.empty();
    }
    String text = String.valueOf(value);
    return text.isBlank() ? Optional.empty() : Optional.of(text.length() > MAX_TEXT ? text.substring(0, MAX_TEXT) : text);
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
   * What a recorded Mission Type definition declares about the files of its Missions: the entries that carry an
   * {@code artifact_key} and a {@code path_pattern} in the lists Core reads (the definition's
   * {@code expected_output_artifacts}; {@code expected_input_artifacts} and {@code expected_output_artifacts} of each
   * entry of {@code steps} and {@code on_demand_steps}), in document order, with what the entry itself says and nothing
   * added. The service keeps no list of file kinds, steps or templates of its own.
   */
  static final class DeclaredArtefacts implements Kinds {

    private static final Set<String> STEP_LISTS = Set.of("steps", "on_demand_steps");
    private static final String INPUTS = "expected_input_artifacts";
    private static final String OUTPUTS = "expected_output_artifacts";

    /** A glob over an artefact id, in segments. */
    private record Glob(String[] pattern) implements Matcher {
      @Override
      public boolean matches(String artefactId, Budget budget) {
        return budget.spend(artefactId.length() + 1L) && DeclaredArtefacts.matches(pattern, artefactId.split("/", -1), budget);
      }
    }

    private final List<Declared> declared;

    private DeclaredArtefacts(List<Declared> declared) {
      this.declared = declared;
    }

    List<Declared> declared() {
      return declared;
    }

    /** The declarations of a definition; empty when the bytes are no UTF-8 text holding a YAML mapping. */
    static Optional<DeclaredArtefacts> read(byte[] definitionYaml) {
      if (!Eligibility.isText(definitionYaml)) {
        return Optional.empty(); // the content route would refuse it
      }
      List<Declared> declared = new ArrayList<>();
      try {
        Object document = new Yaml(new SafeConstructor(new LoaderOptions())).load(new String(definitionYaml, StandardCharsets.UTF_8));
        if (!(document instanceof Map<?, ?> definition)) {
          return Optional.empty();
        }
        for (Map.Entry<?, ?> member : definition.entrySet()) {
          if (OUTPUTS.equals(member.getKey())) {
            collect(member.getValue(), Optional.empty(), Direction.OUTPUT, declared);
          } else if (STEP_LISTS.contains(member.getKey()) && member.getValue() instanceof List<?> steps) {
            steps.forEach(step -> collectStep(step, declared));
          }
        }
      } catch (YAMLException | IllegalArgumentException | ClassCastException unreadable) {
        // The parser lets a value that is not of the type it is tagged with escape as the converter's own exception.
        return Optional.empty();
      }
      return Optional.of(new DeclaredArtefacts(List.copyOf(declared)));
    }

    private static void collectStep(Object step, List<Declared> declared) {
      if (!(step instanceof Map<?, ?> mapping)) {
        return;
      }
      Optional<String> id = mapping.get("id") instanceof String name ? scalar(name) : Optional.empty();
      for (Map.Entry<?, ?> member : mapping.entrySet()) {
        if (INPUTS.equals(member.getKey())) {
          collect(member.getValue(), id, Direction.INPUT, declared);
        } else if (OUTPUTS.equals(member.getKey())) {
          collect(member.getValue(), id, Direction.OUTPUT, declared);
        }
      }
    }

    /** The declarations of one named list. Nothing below an entry is read, so a document that contains itself ends here. */
    private static void collect(Object list, Optional<String> step, Direction direction, List<Declared> declared) {
      if (!(list instanceof List<?> entries)) {
        return;
      }
      for (Object entry : entries) {
        if (declared.size() < MAX_PATTERNS
            && entry instanceof Map<?, ?> map
            && map.get("artifact_key") instanceof String key
            && map.get("path_pattern") instanceof String pattern
            && !pattern.isBlank()
            && pattern.length() <= MAX_PATTERN_LENGTH
            && key.length() <= MAX_PATTERN_LENGTH) {
          declared.add(
              new Declared(
                  key,
                  scalar(map.get("artifact_class")),
                  pattern,
                  Boolean.TRUE.equals(map.get("blocking")),
                  step,
                  Optional.of(direction),
                  map.get("template_path") instanceof String template && !template.isBlank() && template.length() <= MAX_PATTERN_LENGTH
                      ? Optional.of(DEFINITION_DIR + "/" + template)
                      : Optional.empty(),
                  // A trailing slash names a directory: everything below it.
                  new Glob((pattern.endsWith("/") ? pattern + "*/**" : pattern).split("/", -1))));
        }
      }
    }

    @Override
    public Optional<String> kindOf(String artefactId, Budget budget) {
      for (Declared entry : declared) {
        if (entry.matcher().matches(artefactId, budget)) {
          return Optional.of(entry.key());
        }
        if (budget.spent()) {
          break; // not known, which is not "no kind": the answer says null for this artefact and those after it
        }
      }
      return Optional.empty();
    }

    /**
     * A glob over path segments: a {@code **} segment matches any number of segments, a {@code *} within a segment any
     * run of characters. The pattern is repository content, so it is matched with the two-pointer algorithm (one
     * remembered star, no recursion, no regular expression): time is bounded by pattern length times path length. Every
     * step is charged to the budget of the answer that asks; when it is spent the answer is false.
     */
    static boolean matches(String[] pattern, String[] path, Budget budget) {
      int p = 0;
      int s = 0;
      int star = -1;
      int resume = 0;
      while (s < path.length) {
        if (!budget.spend(1)) {
          return false;
        }
        if (p < pattern.length && pattern[p].equals("**")) {
          star = p++;
          resume = s;
        } else if (p < pattern.length && segmentMatches(pattern[p], path[s], budget)) {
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
      return p == pattern.length && !budget.spent();
    }

    private static boolean segmentMatches(String pattern, String text, Budget budget) {
      int p = 0;
      int t = 0;
      int star = -1;
      int resume = 0;
      while (t < text.length()) {
        if (!budget.spend(1)) {
          return false;
        }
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
