package org.openkitty.custody.domain;

import java.util.Collection;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;
import java.util.function.BiPredicate;
import java.util.regex.Pattern;

/**
 * Which undertakings a handle names. A handle is what a person or an agent types: an identity, the start of one, the
 * name an undertaking's own record gives it, or that name without its decorations. It is not an identity: several
 * undertakings may answer to one, and then all of them are named; choosing is the consumer's.
 *
 * <p>The levels are asked most specific first and the first that names anything answers. They are those of Core's
 * resolver ({@code specify_cli.context.mission_resolver}), so that Core can ask here instead of walking a checkout.
 * A handle shaped like an identity or the start of one is asked only as that. Core does the same for 26 and for 8
 * characters; here the start of an identity may also be 9 to 25 characters, so a name of 9 to 25 characters of
 * {@code 0-9A-Z} and nothing else, which Core would find as a name, is not found by it here.
 */
public final class HandleLadder {

  /** The level that answered, with the value the contract writes for it. */
  public enum Level {
    /** The handle is the undertaking's identity. */
    IDENTITY("identity"),
    /** The identity starts with the handle. */
    IDENTITY_PREFIX("identity-prefix"),
    /** The handle is a name of the undertaking: one its own record gives it, or that of the directory that holds it. */
    HANDLE("handle"),
    /** The handle is such a name without its leading number, without its own identity tail, or without both. */
    PLAIN_HANDLE("plain-handle"),
    /** The handle is the leading number of such a name. */
    NUMBER("number");

    private final String wire;

    Level(String wire) {
      this.wire = wire;
    }

    public String wire() {
      return wire;
    }
  }

  /** The identities a handle names, newest first, and the level that named them; no level when it names nothing. */
  public record Answer(Optional<Level> level, List<String> identities) {
    public Answer {
      Objects.requireNonNull(level, "level");
      identities = List.copyOf(identities);
    }
  }

  public static final Answer NOTHING = new Answer(Optional.empty(), List.of());

  /** The start of an identity that sets it apart in branch and directory names. */
  private static final int TAIL = 8;

  private static final int IDENTITY_LENGTH = 26;
  private static final Pattern IDENTITY_SHAPED = Pattern.compile("^[0-9A-Z]{" + TAIL + "," + IDENTITY_LENGTH + "}$");
  private static final Pattern NUMBERED = Pattern.compile("^(\\d{3})-(.+)$");
  private static final Pattern DIGITS = Pattern.compile("^\\d+$");

  private HandleLadder() {}

  /**
   * @param given the handle asked for
   * @param namesByIdentity by identity, every name of the undertaking: those its records give it and those of the directories that hold it
   */
  public static Answer ask(String given, Map<String, ? extends Collection<String>> namesByIdentity) {
    Objects.requireNonNull(given, "given");
    if (IDENTITY_SHAPED.matcher(given).matches()) {
      return given.length() == IDENTITY_LENGTH
          ? at(Level.IDENTITY, namesByIdentity, (identity, name) -> identity.equals(given))
          : at(Level.IDENTITY_PREFIX, namesByIdentity, (identity, name) -> identity.startsWith(given));
    }
    Answer named = at(Level.HANDLE, namesByIdentity, (identity, name) -> name.equals(given));
    if (named.level().isPresent()) {
      return named;
    }
    return DIGITS.matcher(given).matches()
        ? at(Level.NUMBER, namesByIdentity, (identity, name) -> number(name).filter(given::equals).isPresent())
        : at(Level.PLAIN_HANDLE, namesByIdentity, (identity, name) -> given.equals(unnumbered(name)) || given.equals(plain(identity, name)));
  }

  private static Answer at(Level level, Map<String, ? extends Collection<String>> namesByIdentity, BiPredicate<String, String> answers) {
    List<String> identities =
        namesByIdentity.entrySet().stream()
            .filter(held -> held.getValue().stream().anyMatch(name -> answers.test(held.getKey(), name)))
            .map(Map.Entry::getKey)
            .sorted(Comparator.reverseOrder())
            .toList();
    return identities.isEmpty() ? NOTHING : new Answer(Optional.of(level), identities);
  }

  private static Optional<String> number(String name) {
    var numbered = NUMBERED.matcher(name);
    return numbered.matches() ? Optional.of(numbered.group(1)) : Optional.empty();
  }

  /** The name without a leading three-digit number. */
  private static String unnumbered(String name) {
    var numbered = NUMBERED.matcher(name);
    return numbered.matches() ? numbered.group(2) : name;
  }

  /** The name without a leading number and without the undertaking's own identity tail; another identity's tail is part of the name. */
  private static String plain(String identity, String name) {
    String unnumbered = unnumbered(name);
    String tail = "-" + identity.substring(0, Math.min(TAIL, identity.length()));
    return unnumbered.endsWith(tail) ? unnumbered.substring(0, unnumbered.length() - tail.length()) : unnumbered;
  }
}
