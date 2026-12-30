package org.openkitty.custody.build;

import java.io.IOException;
import java.io.Writer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeSet;
import java.util.stream.Stream;
import org.gradle.api.DefaultTask;
import org.gradle.api.GradleException;
import org.gradle.api.file.DirectoryProperty;
import org.gradle.api.file.RegularFileProperty;
import org.gradle.api.tasks.InputDirectory;
import org.gradle.api.tasks.OutputFile;
import org.gradle.api.tasks.PathSensitive;
import org.gradle.api.tasks.PathSensitivity;
import org.gradle.api.tasks.TaskAction;
import org.yaml.snakeyaml.DumperOptions;
import org.yaml.snakeyaml.LoaderOptions;
import org.yaml.snakeyaml.Yaml;
import org.yaml.snakeyaml.constructor.SafeConstructor;
import org.yaml.snakeyaml.representer.Representer;

/**
 * Writes one dereferenced OpenAPI document from a contract module laid out as the Events contracts are: a root
 * {@code openapi.yaml} that maps each path to a file under {@code paths/}, and {@code schemas/}, {@code parameters/},
 * {@code responses/}, {@code headers/} and {@code examples/}, each listing its files in an {@code _index.yaml}.
 *
 * <p>Every {@code $ref} is a relative file path with an optional JSON pointer; it is replaced by what it names, and the
 * keys written beside it (a {@code description}) are laid over that. A reference that leaves the module, a file its index
 * does not list, a schema whose {@code title} is not its file name and a path file the root does not map fail the build.
 */
public abstract class BundleContract extends DefaultTask {

  private static final String REF = "$ref";
  private static final List<String> INDEXED = List.of("schemas", "parameters", "responses", "headers", "examples");

  private final Map<Path, Object> loaded = new HashMap<>();

  @InputDirectory
  @PathSensitive(PathSensitivity.RELATIVE)
  public abstract DirectoryProperty getModule();

  @OutputFile
  public abstract RegularFileProperty getBundle();

  @TaskAction
  public void bundle() throws IOException {
    Path module = getModule().get().getAsFile().toPath().toRealPath();
    for (String directory : INDEXED) {
      checkIndex(module.resolve(directory));
    }
    checkSchemaTitles(module.resolve("schemas"));
    Path root = module.resolve("openapi.yaml");
    checkPathFiles(module, root);
    Object document = resolve(load(root), root, module, new ArrayDeque<>());
    DumperOptions options = new DumperOptions();
    options.setDefaultFlowStyle(DumperOptions.FlowStyle.BLOCK);
    options.setWidth(120);
    options.setSplitLines(true);
    options.setLineBreak(DumperOptions.LineBreak.UNIX);
    Path target = getBundle().get().getAsFile().toPath();
    Files.createDirectories(target.getParent());
    try (Writer out = Files.newBufferedWriter(target, StandardCharsets.UTF_8)) {
      new Yaml(new SafeConstructor(new LoaderOptions()), new Representer(options), options).dump(document, out);
    }
  }

  private Object load(Path file) throws IOException {
    Object cached = loaded.get(file);
    if (cached == null) {
      if (!Files.isRegularFile(file)) {
        throw new GradleException("the contract refers to a file that does not exist: " + file.getFileName());
      }
      cached = new Yaml(new SafeConstructor(new LoaderOptions())).load(Files.readString(file, StandardCharsets.UTF_8));
      loaded.put(file, cached);
    }
    return cached;
  }

  /** A copy of the node with every reference replaced. Copies, so the written document repeats a schema and never aliases it. */
  private Object resolve(Object node, Path file, Path module, Deque<String> open) throws IOException {
    if (node instanceof List<?> list) {
      List<Object> copy = new ArrayList<>();
      for (Object item : list) {
        copy.add(resolve(item, file, module, open));
      }
      return copy;
    }
    if (!(node instanceof Map<?, ?> map)) {
      return node;
    }
    Map<String, Object> copy = new LinkedHashMap<>();
    if (map.get(REF) instanceof String reference) {
      Object target = follow(reference, file, module, open);
      if (target instanceof Map<?, ?> named) {
        named.forEach((key, value) -> copy.put(String.valueOf(key), value));
      } else if (map.size() == 1) {
        return target;
      } else {
        throw new GradleException("keys beside a $ref to something that is not an object: " + reference + " in " + file.getFileName());
      }
    }
    for (Map.Entry<?, ?> entry : map.entrySet()) {
      if (!REF.equals(entry.getKey())) {
        copy.put(String.valueOf(entry.getKey()), resolve(entry.getValue(), file, module, open));
      }
    }
    return copy;
  }

  private Object follow(String reference, Path file, Path module, Deque<String> open) throws IOException {
    int hash = reference.indexOf('#');
    String filePart = hash < 0 ? reference : reference.substring(0, hash);
    String pointer = hash < 0 ? "" : reference.substring(hash + 1);
    if (filePart.isEmpty() || filePart.contains("://") || filePart.startsWith("/") || filePart.contains("{") || filePart.contains("~")) {
      throw new GradleException("a $ref is a relative file path with an optional pointer: " + reference + " in " + file.getFileName());
    }
    Path target = file.getParent().resolve(filePart).normalize();
    if (!target.startsWith(module)) {
      throw new GradleException("a $ref leaves the contract module: " + reference + " in " + file.getFileName());
    }
    String key = module.relativize(target) + "#" + pointer;
    if (open.contains(key)) {
      throw new GradleException("the contract refers to itself: " + key);
    }
    Object node = load(target);
    for (String step : pointer.split("/")) {
      if (step.isEmpty()) {
        continue;
      }
      if (!(node instanceof Map<?, ?> map) || !map.containsKey(step)) {
        throw new GradleException("a $ref names nothing: " + reference + " in " + file.getFileName());
      }
      node = map.get(step);
    }
    open.push(key);
    try {
      return resolve(node, target, module, open);
    } finally {
      open.pop();
    }
  }

  private void checkIndex(Path directory) throws IOException {
    if (!Files.isDirectory(directory)) {
      throw new GradleException("the contract module has no " + directory.getFileName() + "/");
    }
    TreeSet<String> present = new TreeSet<>();
    try (Stream<Path> files = Files.list(directory)) {
      files.map(file -> file.getFileName().toString()).filter(name -> !name.equals("_index.yaml")).forEach(present::add);
    }
    TreeSet<String> listed = new TreeSet<>();
    if (load(directory.resolve("_index.yaml")) instanceof Map<?, ?> index && index.get("files") instanceof List<?> files) {
      files.forEach(name -> listed.add(String.valueOf(name)));
    }
    if (!present.equals(listed)) {
      throw new GradleException(directory.getFileName() + "/_index.yaml lists " + listed + " and the directory holds " + present);
    }
  }

  private void checkSchemaTitles(Path schemas) throws IOException {
    try (Stream<Path> files = Files.list(schemas)) {
      for (Path file : files.filter(candidate -> !candidate.getFileName().toString().equals("_index.yaml")).toList()) {
        String name = file.getFileName().toString().replaceFirst("\\.yaml$", "");
        if (!(load(file) instanceof Map<?, ?> schema) || !name.equals(schema.get("title"))) {
          throw new GradleException("the schema file " + file.getFileName() + " must carry the title " + name);
        }
      }
    }
  }

  private void checkPathFiles(Path module, Path root) throws IOException {
    TreeSet<String> mapped = new TreeSet<>();
    if (load(root) instanceof Map<?, ?> document && document.get("paths") instanceof Map<?, ?> paths) {
      for (Object item : paths.values()) {
        if (!(item instanceof Map<?, ?> entry) || entry.size() != 1 || !(entry.get(REF) instanceof String reference) || !reference.startsWith("paths/")) {
          throw new GradleException("the root maps each path to a file under paths/ and holds nothing else about it");
        }
        mapped.add(reference.substring("paths/".length()));
      }
    }
    TreeSet<String> present = new TreeSet<>();
    try (Stream<Path> files = Files.list(module.resolve("paths"))) {
      files.map(file -> file.getFileName().toString()).forEach(present::add);
    }
    if (!present.equals(mapped)) {
      throw new GradleException("the root maps the path files " + mapped + " and paths/ holds " + present);
    }
  }
}
