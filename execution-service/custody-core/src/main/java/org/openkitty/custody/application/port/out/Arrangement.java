package org.openkitty.custody.application.port.out;

import java.nio.file.Path;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;
import java.util.Set;
import org.openkitty.custody.domain.Located;
import org.openkitty.custody.domain.Model.DefinitionProvenance;
import org.openkitty.custody.domain.Model.Direction;

/**
 * How one kind of undertaking is laid out in the material store. Every piece of knowledge about where an arrangement keeps
 * its undertakings, its record and its definition lives behind this port; the custody rules know none of it.
 */
public interface Arrangement {

  /** The contract's name of the arrangement, such as {@code mission}. */
  String name();

  /**
   * The undertakings a commit holds, by identity. Empty when the commit holds none; {@link MaterialStore.MaterialMissing}
   * when it cannot be read. An identity it holds twice is answered with one of the two, and is in {@link #contestedAt}.
   */
  Map<String, Located> undertakingsAt(String commitId);

  /** The identities more than one directory of a commit claims: which of them is the undertaking cannot be told. */
  Set<String> contestedAt(String commitId);

  /**
   * The directories of a commit whose record is there and cannot be understood (damaged, or over the read cap): which
   * undertaking each holds, if any, is not known. A record that names no identity is not one of them.
   */
  Set<String> unidentifiedAt(String commitId);

  /** Why the arrangement withholds an artefact that is otherwise eligible (another service's record); empty when it does not. */
  Optional<String> withheld(String artefactId);

  /**
   * Why an artefact that is served may not be written as an artefact; empty when it may. An arrangement keeps some of its
   * files for another act than an artefact edit: the record that establishes the undertaking's identity, and the
   * definition it recorded when it was created.
   */
  Optional<String> notWritable(String artefactId);

  /** What the undertaking's recorded definition calls its artefacts, read from the undertaking's own tree. */
  default Kinds kindsOf(String undertakingTreeId) {
    return definitionOf(undertakingTreeId).map(Definition::kinds).orElse(Kinds.NONE);
  }

  /**
   * The definition the undertaking recorded, read from the undertaking's own tree and from nowhere else; empty when it
   * records none, more than one, or one that cannot be understood.
   */
  Optional<Definition> definitionOf(String undertakingTreeId);

  /** The undertaking's directory in a working tree, relative to its root, when exactly one directory on disk holds the identity. */
  Optional<String> locateOnDisk(Path workingTreeRoot, String undertakingId);

  /**
   * The work one answer may spend on matching artefact ids against a definition's patterns, counted in steps of the
   * matcher: one per character or segment it compares. Patterns and names are repository content, and many long ones
   * multiply; an answer stops matching when its budget is spent and says so, instead of never answering. There is no
   * deadline by the clock: the same material gives the same answer on every machine.
   */
  final class Budget {
    /** The steps one computed answer may spend. Matching a hundred artefacts against a definition's patterns takes thousands. */
    public static final long STEPS = 50_000_000L;

    private long left;

    public Budget() {
      this(STEPS);
    }

    public Budget(long steps) {
      this.left = steps;
    }

    /** Spends steps; false when the budget does not cover them, and from then on. */
    public boolean spend(long steps) {
      if (left >= 0) {
        left -= steps;
      }
      return left >= 0;
    }

    public boolean spent() {
      return left < 0;
    }
  }

  /** What a definition calls an artefact; empty when it declares none, or when the budget was spent before a name was found. */
  @FunctionalInterface
  interface Kinds {
    Kinds NONE = (artefactId, budget) -> Optional.empty();

    Optional<String> kindOf(String artefactId, Budget budget);

    /** With a budget of its own: for one name, not for a listing. */
    default Optional<String> kindOf(String artefactId) {
      return kindOf(artefactId, new Budget());
    }
  }

  /**
   * A recorded definition, as far as custody answers from it. Every artefact id is relative to the undertaking.
   *
   * @param id the definition's name
   * @param artefactId the file that holds it
   * @param provenance what the undertaking recorded about where the definition came from; empty when it recorded nothing readable
   * @param declared every artefact declaration of the definition, in document order
   * @param kinds the name the first matching declaration gives an artefact
   */
  record Definition(String id, String artefactId, Optional<DefinitionProvenance> provenance, List<Declared> declared, Kinds kinds) {
    public Definition {
      Objects.requireNonNull(id, "id");
      Objects.requireNonNull(artefactId, "artefactId");
      Objects.requireNonNull(provenance, "provenance");
      declared = List.copyOf(declared);
      Objects.requireNonNull(kinds, "kinds");
    }
  }

  /**
   * One artefact a definition declares. {@code step} is empty for a declaration of the definition as a whole;
   * {@code direction} is empty when the definition does not say whether the artefact is taken in or put out;
   * {@code template} is the artefact id the declaration names as its template, unchecked.
   */
  record Declared(
      String key,
      Optional<String> category,
      String pathPattern,
      boolean blocking,
      Optional<String> step,
      Optional<Direction> direction,
      Optional<String> template,
      Matcher matcher) {
    public Declared {
      Objects.requireNonNull(key, "key");
      Objects.requireNonNull(category, "category");
      Objects.requireNonNull(pathPattern, "pathPattern");
      Objects.requireNonNull(step, "step");
      Objects.requireNonNull(direction, "direction");
      Objects.requireNonNull(template, "template");
      Objects.requireNonNull(matcher, "matcher");
    }
  }

  /** Whether an artefact id is one a declaration's pattern names; false, too, when the budget was spent before it could be told. */
  @FunctionalInterface
  interface Matcher {
    boolean matches(String artefactId, Budget budget);
  }
}
