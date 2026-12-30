package org.openkitty.custody.adapter.out.git;

import java.io.IOException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.eclipse.jgit.lib.FileMode;
import org.eclipse.jgit.lib.ObjectId;
import org.eclipse.jgit.lib.ObjectReader;
import org.eclipse.jgit.lib.Repository;
import org.eclipse.jgit.revwalk.RevCommit;
import org.eclipse.jgit.treewalk.CanonicalTreeParser;
import org.eclipse.jgit.treewalk.TreeWalk;

/**
 * Which trees the children of one directory had in the history of a commit. For every commit it has seen it keeps the
 * commit's parents and, for each child directory, the commits at which the child took a tree none of the commit's
 * parents had there. A tree was held in the history of a tip exactly when one of those commits is the tip or an ancestor
 * of it.
 *
 * <p>Everything kept is derived from commits and trees, which never change; in a shallow repository the history that can
 * be read does, and the owner discards this object when it is deepened. A tip is read once, down to the commits already
 * seen ({@link Ancestry}). One reading serves every child of the directory, where a walk filtered to one path costs as
 * much again for each.
 */
final class DirectoryPast {

  /** The most trees remembered for one child; the oldest seen are dropped first, and what is dropped is not found. */
  static final int STATES_PER_CHILD = 500;

  private static final int PARSED_TREES = 32;

  private final String directory;

  private final Ancestry ancestry;
  /** The directory's tree at each commit, by the commit's number; null when the commit has none. */
  private final List<ObjectId> directoryTrees = new ArrayList<>();
  private final Map<String, LinkedHashMap<ObjectId, List<Integer>>> introductions = new HashMap<>();
  private final LinkedHashMap<ObjectId, Map<String, ObjectId>> parsed =
      new LinkedHashMap<>(16, 0.75f, true) {
        private static final long serialVersionUID = 1L;

        @Override
        protected boolean removeEldestEntry(Map.Entry<ObjectId, Map<String, ObjectId>> eldest) {
          return size() > PARSED_TREES;
        }
      };

  /** @param directory the path of the directory whose children are followed; empty for the root */
  DirectoryPast(Repository repository, String directory) {
    this.directory = directory;
    this.ancestry = new Ancestry(repository, this::record);
  }

  /** Whether the child directory had that tree at the tip or at an ancestor of it. */
  synchronized boolean held(ObjectId tip, String child, ObjectId tree) throws IOException {
    int tipNumber = ancestry.numberOf(tip);
    List<Integer> introduced = introductions.getOrDefault(child, new LinkedHashMap<>()).get(tree);
    if (introduced == null) {
      return false;
    }
    for (int commit : introduced) {
      if (ancestry.reaches(tipNumber, commit)) {
        return true;
      }
    }
    return false;
  }

  private void record(ObjectReader reader, RevCommit commit, int number, int[] parentNumbers) throws IOException {
    ObjectId tree = directoryTree(reader, commit);
    List<String[]> taken = tree == null ? List.of() : taken(reader, tree, parentNumbers);
    directoryTrees.add(tree);
    for (String[] childAndTree : taken) {
      LinkedHashMap<ObjectId, List<Integer>> states = introductions.computeIfAbsent(childAndTree[0], child -> new LinkedHashMap<>());
      states.computeIfAbsent(ObjectId.fromString(childAndTree[1]), state -> new ArrayList<>(1)).add(number);
      if (states.size() > STATES_PER_CHILD) {
        states.remove(states.keySet().iterator().next());
      }
    }
  }

  private ObjectId directoryTree(ObjectReader reader, RevCommit commit) throws IOException {
    if (directory.isEmpty()) {
      return commit.getTree().copy();
    }
    try (TreeWalk at = TreeWalk.forPath(reader, directory, commit.getTree())) {
      return at != null && at.getFileMode(0) == FileMode.TREE ? at.getObjectId(0) : null;
    }
  }

  /** The child directories whose tree at this commit is none of the trees its parents have there: child and tree id. */
  private List<String[]> taken(ObjectReader reader, ObjectId tree, int[] parentNumbers) throws IOException {
    List<Map<String, ObjectId>> before = new ArrayList<>();
    for (int parent : parentNumbers) {
      ObjectId parentTree = directoryTrees.get(parent);
      if (tree.equals(parentTree)) {
        return List.of();
      }
      if (parentTree != null) {
        before.add(children(reader, parentTree));
      }
    }
    List<String[]> taken = new ArrayList<>();
    children(reader, tree)
        .forEach(
            (child, id) -> {
              if (before.stream().noneMatch(earlier -> id.equals(earlier.get(child)))) {
                taken.add(new String[] {child, id.name()});
              }
            });
    return taken;
  }

  private Map<String, ObjectId> children(ObjectReader reader, ObjectId tree) throws IOException {
    Map<String, ObjectId> known = parsed.get(tree);
    if (known != null) {
      return known;
    }
    Map<String, ObjectId> children = new HashMap<>();
    CanonicalTreeParser entries = new CanonicalTreeParser(null, reader, tree);
    for (; !entries.eof(); entries.next()) {
      if (entries.getEntryFileMode() == FileMode.TREE) {
        children.put(entries.getEntryPathString(), entries.getEntryObjectId());
      }
    }
    parsed.put(tree.copy(), children);
    return children;
  }
}
