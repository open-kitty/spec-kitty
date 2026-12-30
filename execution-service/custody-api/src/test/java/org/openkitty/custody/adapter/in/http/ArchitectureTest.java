package org.openkitty.custody.adapter.in.http;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.noClasses;
import static org.assertj.core.api.Assertions.assertThat;

import com.tngtech.archunit.core.domain.JavaClass;
import com.tngtech.archunit.core.domain.JavaClasses;
import com.tngtech.archunit.core.importer.ClassFileImporter;
import com.tngtech.archunit.core.importer.ImportOption;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import org.junit.jupiter.api.Test;

/**
 * The structure that matters (design disposition D14): the domain and the use cases know no adapter, no framework and no
 * transport; only the Mission-layout adapter knows where a Mission keeps its files; what the HTTP adapter writes never
 * enters the domain.
 */
class ArchitectureTest {

  private static final String BASE = "org.openkitty.custody";
  private static final String MISSION_LAYOUT = BASE + ".adapter.out.mission";

  private final JavaClasses production = new ClassFileImporter().withImportOption(ImportOption.Predefined.DO_NOT_INCLUDE_TESTS).importPackages(BASE);

  @Test
  void theDomainAndTheUseCasesDependOnNoAdapterNoFrameworkAndNoTransport() {
    assertThat(production.stream().map(JavaClass::getPackageName)).contains(BASE + ".domain", BASE + ".application", BASE + ".adapter.in.http", MISSION_LAYOUT);
    noClasses()
        .that()
        .resideInAnyPackage(BASE + ".domain..", BASE + ".application..")
        .should()
        .dependOnClassesThat()
        .resideInAnyPackage(BASE + ".adapter..", BASE + ".launch..", BASE + ".config..", "org.springframework..", "org.eclipse.jgit..", "jakarta.servlet..", "org.apache.catalina..", "tools.jackson..")
        .check(production);
    noClasses().that().resideInAPackage(BASE + ".domain..").should().dependOnClassesThat().resideInAPackage(BASE + ".application..").check(production);
  }

  @Test
  void theOutgoingAdaptersDoNotKnowTheHttpAdapterAndNothingButTheWiringKnowsBoth() {
    noClasses().that().resideInAPackage(BASE + ".adapter.out..").should().dependOnClassesThat().resideInAnyPackage(BASE + ".adapter.in..", "org.springframework..", "jakarta.servlet..").check(production);
    noClasses().that().resideInAPackage(BASE + ".adapter.in..").should().dependOnClassesThat().resideInAnyPackage(BASE + ".adapter.out..", "org.eclipse.jgit..").check(production);
  }

  /**
   * Where a Mission keeps its files is a string, which a dependency rule cannot see: the constant pool of every other
   * production class is read for the names.
   */
  @Test
  void onlyTheMissionLayoutAdapterNamesWhereAMissionKeepsItsFiles() throws IOException {
    List<String> naming = new ArrayList<>();
    int read = 0;
    for (JavaClass type : production) {
      if (type.getPackageName().startsWith(MISSION_LAYOUT)) {
        continue;
      }
      try (InputStream in = type.getSource().orElseThrow().getUri().toURL().openStream()) {
        String constants = new String(in.readAllBytes(), StandardCharsets.ISO_8859_1);
        read++;
        for (String name : List.of("kitty-specs", "meta.json", "mission-type", "status.events.jsonl")) {
          if (constants.contains(name)) {
            naming.add(type.getName() + " names " + name);
          }
        }
      }
    }
    assertThat(read).isGreaterThan(20);
    assertThat(naming).isEmpty();
  }
}
