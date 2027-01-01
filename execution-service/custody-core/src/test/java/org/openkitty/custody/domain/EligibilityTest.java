package org.openkitty.custody.domain;

import static org.assertj.core.api.Assertions.assertThat;

import java.nio.charset.StandardCharsets;
import java.util.Optional;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

/** Which artefact ids are admitted before anything is read. */
class EligibilityTest {

  @ParameterizedTest
  @ValueSource(strings = {"spec.md", "tasks/WP01-custody-index.md", "contracts/a b/openapi.yaml", "..spec.md/x", "research/日本語.md"})
  void aRelativePathOfPlainSegmentsIsWellFormed(String id) {
    assertThat(Eligibility.wellFormed(id)).isTrue();
  }

  @ParameterizedTest
  @ValueSource(strings = {"", "/spec.md", "spec.md/", "a//b", ".", "..", "../spec.md", "tasks/../../x", "tasks/./x", "a\\b", "a\u0000b", "C:/x", "C:x"})
  void anythingThatCouldLeaveTheUndertakingIsNotAnArtefactId(String id) {
    assertThat(Eligibility.wellFormed(id)).isFalse();
  }

  @Test
  void anIdOverTheLengthLimitIsNotWellFormed() {
    assertThat(Eligibility.wellFormed("a".repeat(513))).isFalse();
    assertThat(Eligibility.wellFormed("a".repeat(512))).isTrue();
  }

  @ParameterizedTest
  @ValueSource(strings = {".env", ".git/config", "tasks/.hidden", "a/.b/c.md", "..spec.md/x"})
  void aDotSegmentIsRefused(String id) {
    assertThat(Eligibility.refusalByName(id)).hasValue(Eligibility.DOT_SEGMENT);
  }

  @ParameterizedTest
  @ValueSource(
      strings = {"deploy.pem", "tls/server.KEY", "id_rsa", "id_rsa.pub", "id_ed25519", "store.p12", "cert.pfx", "app.keystore", "credentials.json", "aws_credentials", "client_secret.json", "secrets.yaml", "api-token.txt", "TOKEN"})
  void aCredentialLikeNameIsRefused(String id) {
    assertThat(Eligibility.refusalByName(id)).hasValue(Eligibility.CREDENTIAL_NAME);
  }

  @ParameterizedTest
  @ValueSource(strings = {"spec.md", "tasks/WP09-websocket-token-provisioning.md", "tasks/WP04-provision-and-secrets.md", "contracts/credential-injection.md", "keys.md", "tokens/readme.md", "monkey.txt"})
  void authoredProseAboutCredentialsStaysEligible(String id) {
    assertThat(Eligibility.refusalByName(id)).isEqualTo(Optional.empty());
  }

  @ParameterizedTest
  @ValueSource(strings = {"", ".", "..", ".git", "../x", "a/b", "a\\b", "a\u0000b"})
  void aNameThatIsNoPlainSegmentIsNeverMadeAPath(String name) {
    assertThat(Eligibility.safeSegment(name)).isFalse();
  }

  @Test
  void aPlainNameIsASafeSegment() {
    assertThat(Eligibility.safeSegment("kitty-specs")).isTrue();
    assertThat(Eligibility.safeSegment("a..b")).isTrue();
    assertThat(Eligibility.safeSegment(null)).isFalse();
  }

  @ParameterizedTest
  @ValueSource(strings = {"\u017fecrets.yaml", "id_r\u017fa", "deploy.\uff50em", "API-TO\u212aEN.txt", "\uff0eenv"})
  void aCredentialLikeNameIsOneUnderEverySpellingThatFoldsToIt(String name) {
    assertThat(Eligibility.refusalByName(name)).hasValue(Eligibility.CREDENTIAL_NAME);
  }

  @Test
  void namesThatAreOneFileWhereCaseIsFoldedOrCharactersComposedFoldToTheSame() {
    assertThat(Eligibility.folded("Spec.MD")).isEqualTo(Eligibility.folded("spec.md"));
    assertThat(Eligibility.folded("cafe\u0301.md")).isEqualTo(Eligibility.folded("caf\u00e9.md"));
    assertThat(Eligibility.folded("STRASSE")).isEqualTo(Eligibility.folded("stra\u00dfe"));
    assertThat(Eligibility.folded("spec.md")).isNotEqualTo(Eligibility.folded("spec-2.md"));
    // A compatibility spelling is another file to a file system, and the same name to a rule.
    assertThat(Eligibility.folded("\uff4deta.json")).isNotEqualTo("meta.json");
    assertThat(Eligibility.foldedForRules("\uff2deta.j\u017fon")).isEqualTo("meta.json");
  }

  @Test
  void theMediaTypeComesFromTheExtension() {
    assertThat(Eligibility.mediaType("spec.md")).isEqualTo("text/markdown");
    assertThat(Eligibility.mediaType("meta.JSON")).isEqualTo("application/json");
    assertThat(Eligibility.mediaType("log.jsonl")).isEqualTo("application/x-ndjson");
    assertThat(Eligibility.mediaType("a.yaml")).isEqualTo("application/yaml");
    assertThat(Eligibility.mediaType("a.yml")).isEqualTo("application/yaml");
    assertThat(Eligibility.mediaType("a.csv")).isEqualTo("text/csv");
    assertThat(Eligibility.mediaType("a.txt")).isEqualTo("text/plain");
    assertThat(Eligibility.mediaType("dir.md/Makefile")).isEqualTo("text/plain");
  }

  @Test
  void textIsValidUtf8WithoutANul() {
    assertThat(Eligibility.isText("héllo ✓\n".getBytes(StandardCharsets.UTF_8))).isTrue();
    assertThat(Eligibility.isText(new byte[0])).isTrue();
    assertThat(Eligibility.isText(new byte[] {'a', 0, 'b'})).isFalse();
    assertThat(Eligibility.isText(new byte[] {(byte) 0xff, (byte) 0xfe})).isFalse();
    assertThat(Eligibility.isText("é".getBytes(StandardCharsets.ISO_8859_1))).isFalse();
  }
}
