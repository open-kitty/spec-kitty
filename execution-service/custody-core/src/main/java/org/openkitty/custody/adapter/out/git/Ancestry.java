package org.openkitty.custody.adapter.out.git;

import java.io.IOException;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.BitSet;
import java.util.Comparator;
import java.util.Deque;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.PriorityQueue;
import org.eclipse.jgit.lib.ObjectId;
import org.eclipse.jgit.lib.ObjectReader;
import org.eclipse.jgit.lib.Repository;
import org.eclipse.jgit.revwalk.RevCommit;
import org.eclipse.jgit.revwalk.RevWalk;

/**
 * The parents of every commit it was asked about, kept in memory. A tip is read once, down to the commits already seen,
 * so reading the history of one branch is most of the cost of reading all of them; a question about two commits is then
 * answered without the object database. Commits never change, so nothing kept here can be stale.
 *
 * <p>Not safe for use by several threads; its owner serialises the calls.
 */
final class Ancestry {

  /** Told of each commit once, after all its parents: its number, and its parents' numbers. */
  @FunctionalInterface
  interface Reading {
    void read(ObjectReader reader, RevCommit commit, int number, int[] parents) throws IOException;
  }

  private final Repository repository;
  private final Reading reading;
  private final Map<ObjectId, Integer> numbers = new HashMap<>();
  private final List<ObjectId> ids = new ArrayList<>();
  private final List<int[]> parents = new ArrayList<>();
  /** The longest path to a root commit: an ancestor always has a smaller one. */
  private final List<Integer> generations = new ArrayList<>();

  Ancestry(Repository repository, Reading reading) {
    this.repository = repository;
    this.reading = reading;
  }

  /** Reads the commit and every ancestor not yet seen, parents before children, and returns the commit's number. */
  int numberOf(ObjectId tip) throws IOException {
    Integer known = numbers.get(tip);
    if (known != null) {
      return known;
    }
    try (RevWalk walk = new RevWalk(repository)) {
      Deque<RevCommit> pending = new ArrayDeque<>();
      pending.push(walk.parseCommit(tip));
      while (!pending.isEmpty()) {
        RevCommit commit = pending.peek();
        if (numbers.containsKey(commit)) {
          pending.pop();
          continue;
        }
        boolean parentsSeen = true;
        for (RevCommit parent : commit.getParents()) {
          if (!numbers.containsKey(parent)) {
            walk.parseHeaders(parent);
            pending.push(parent);
            parentsSeen = false;
          }
        }
        if (parentsSeen) {
          pending.pop();
          record(walk.getObjectReader(), commit);
        }
      }
    }
    return numbers.get(tip);
  }

  private void record(ObjectReader reader, RevCommit commit) throws IOException {
    int[] parentNumbers = new int[commit.getParentCount()];
    int generation = 0;
    for (int i = 0; i < parentNumbers.length; i++) {
      parentNumbers[i] = numbers.get(commit.getParent(i));
      generation = Math.max(generation, generations.get(parentNumbers[i]) + 1);
    }
    int number = ids.size();
    // Nothing is kept of a commit until all of it was read: a failure leaves what was known as it was.
    reading.read(reader, commit, number, parentNumbers);
    ObjectId id = commit.copy();
    numbers.put(id, number);
    ids.add(id);
    parents.add(parentNumbers);
    generations.add(generation);
  }

  /** Whether the commit is the tip or an ancestor of it. Only commits no older in generation than it can lead to it. */
  boolean reaches(int tip, int commit) {
    int floor = generations.get(commit);
    if (generations.get(tip) < floor) {
      return false;
    }
    BitSet visited = new BitSet(ids.size());
    Deque<Integer> pending = new ArrayDeque<>();
    pending.push(tip);
    visited.set(tip);
    while (!pending.isEmpty()) {
      int at = pending.pop();
      if (at == commit) {
        return true;
      }
      for (int parent : parents.get(at)) {
        if (!visited.get(parent) && generations.get(parent) >= floor) {
          visited.set(parent);
          pending.push(parent);
        }
      }
    }
    return false;
  }

  /**
   * A merge base of two commits: the common ancestor of the highest generation, which no other common ancestor
   * descends from. Empty when the two share no history.
   */
  Optional<ObjectId> mergeBase(ObjectId one, ObjectId other) throws IOException {
    int first = numberOf(one);
    int second = numberOf(other);
    BitSet ofFirst = new BitSet(ids.size());
    Deque<Integer> pending = new ArrayDeque<>();
    pending.push(first);
    ofFirst.set(first);
    while (!pending.isEmpty()) {
      for (int parent : parents.get(pending.pop())) {
        if (!ofFirst.get(parent)) {
          ofFirst.set(parent);
          pending.push(parent);
        }
      }
    }
    BitSet queued = new BitSet(ids.size());
    PriorityQueue<Integer> newestFirst = new PriorityQueue<>(Comparator.comparing((Integer commit) -> generations.get(commit)).reversed());
    newestFirst.add(second);
    queued.set(second);
    while (!newestFirst.isEmpty()) {
      int at = newestFirst.poll();
      if (ofFirst.get(at)) {
        return Optional.of(ids.get(at));
      }
      for (int parent : parents.get(at)) {
        if (!queued.get(parent)) {
          queued.set(parent);
          newestFirst.add(parent);
        }
      }
    }
    return Optional.empty();
  }
}
