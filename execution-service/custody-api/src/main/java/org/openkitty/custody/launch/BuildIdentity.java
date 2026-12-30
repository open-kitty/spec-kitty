package org.openkitty.custody.launch;

import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.Objects;
import java.util.Properties;

/**
 * Which build this is (Open Packs DIRECTIVE_055): the version, the commit and the date Gradle stamped into the jar. A
 * value the build did not establish, or a jar without the stamp, is {@link #UNKNOWN}; nothing here guesses.
 */
public record BuildIdentity(String version, String commitSha, String buildDate) {

  public static final String UNKNOWN = "unknown";
  static final String RESOURCE = "custody-build.properties";

  public BuildIdentity {
    Objects.requireNonNull(version, "version");
    Objects.requireNonNull(commitSha, "commitSha");
    Objects.requireNonNull(buildDate, "buildDate");
  }

  /** The identity packaged with this code. */
  public static BuildIdentity packaged() {
    Properties stamped = new Properties();
    try (InputStream in = BuildIdentity.class.getClassLoader().getResourceAsStream(RESOURCE)) {
      if (in != null) {
        stamped.load(new InputStreamReader(in, StandardCharsets.UTF_8));
      }
    } catch (IOException unreadable) {
      stamped.clear(); // a stamp that cannot be read says nothing
    }
    return new BuildIdentity(value(stamped, "version"), value(stamped, "commit_sha"), value(stamped, "build_date"));
  }

  private static String value(Properties stamped, String key) {
    String value = stamped.getProperty(key, UNKNOWN).trim();
    // An unexpanded placeholder means the resource was not processed by the build.
    return value.isEmpty() || value.startsWith("${") ? UNKNOWN : value;
  }

  /** The one line {@code --version} prints. */
  public String line() {
    return Launcher.PROGRAM + " version " + version + " build " + commitSha;
  }
}
