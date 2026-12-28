package kitty.acceptance.environment;

import kitty.acceptance.driver.CliResult;

import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.function.Function;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Builds a project that holds a Mission, only by running the CLI (constraint C-002).
 *
 * <p>The sequence is the one a user follows: a git repository with a commit, {@code spec-kitty init},
 * {@code spec-kitty mission-type add} for each Mission Type the scenarios create (Core defines none),
 * a commit of whatever {@code init} and those adds left uncommitted, then
 * {@code spec-kitty agent mission create <slug> --json}. Since #7555 {@code init} commits its own
 * writes, so that middle commit is usually not needed; it is made only when the tree is dirty. Nothing
 * under {@code .kittify/} or {@code kitty-specs/} is written from here. Each step fails fast with the
 * command output, so a broken fixture never reads as a product failure.
 *
 * <p>A work package in a given lane is deliberately not built: it needs the specify, plan and tasks
 * chain, which an agent authors interactively and which the CLI cannot run as a few non-interactive
 * commands.
 */
public final class MissionFixture {

    private static final Duration GIT_TIMEOUT = Duration.ofSeconds(60);
    private static final Pattern MISSION_SLUG = Pattern.compile("\"mission_slug\"\\s*:\\s*\"([^\"]+)\"");

    /**
     * The Mission Types a scenario project is supplied with: {@code software-dev}, which every
     * fixture create names ({@link #MISSION_TYPE}), and {@code documentation}.
     */
    static final List<String> SUPPLIED_MISSION_TYPES = List.of("software-dev", "documentation");

    /**
     * The Mission Type each fixture create names. {@code mission create} refuses a create that names
     * none ({@code MISSION_TYPE_NOT_CHOSEN}): Core chooses no Mission Type for the user.
     */
    static final List<String> MISSION_TYPE = List.of("--mission-type", "software-dev");

    /** Where the Python tests' pin of the Open Packs definitions is recorded (its one authority). */
    private static final String PIN_MODULE = "tests/_support/mission_definition.py";
    private static final Pattern OPEN_PACKS_SHA = Pattern.compile("(?m)^OPEN_PACKS_SHA\\s*=\\s*\"([0-9a-f]{40})\"");
    /** One {@code "<mission-type>": "<pack>",} row of the pin module's {@code PINNED_PACK_OF} table. */
    private static final String PACK_OF_ROW = "(?m)^\\s*\"%s\"\\s*:\\s*\"([a-z0-9-]+)\"";

    private final Path workDir;
    private final Map<String, String> environment;
    private final Function<List<String>, CliResult> cli;
    private final Runnable gitRepoWithCommit;
    private boolean projectReady;

    /**
     * @param gitRepoWithCommit creates the throwaway repository with its seed commit (the world's
     *                          existing git fixture)
     * @param cli               runs a CLI command in the working directory through the driver
     */
    public MissionFixture(Path workDir, Map<String, String> environment, Runnable gitRepoWithCommit,
            Function<List<String>, CliResult> cli) {
        this.workDir = workDir;
        this.environment = environment;
        this.gitRepoWithCommit = gitRepoWithCommit;
        this.cli = cli;
    }

    /**
     * Sets up Spec Kitty in the repository once, so that every file {@code init} wrote is committed.
     *
     * <p>Since #7555 {@code init} commits its own writes, which leaves a clean tree, and a plain
     * {@code git commit} on a clean tree fails with "nothing to commit". The fixture commits only
     * what is still uncommitted (an opt-out, or anything {@code init} does not commit), and never an
     * empty commit, so the history stays what a user would have.
     */
    public void ensureProject() {
        if (projectReady) {
            return;
        }
        if (!Files.exists(workDir.resolve(".git"))) {
            gitRepoWithCommit.run();
        }
        succeed(List.of("spec-kitty", "init", "--non-interactive", "--ai", "claude"));
        for (String missionType : SUPPLIED_MISSION_TYPES) {
            // A pack keeps the lifecycle and guards a definition references beside its missions/, so the
            // type is supplied from its pack root, as the Python fixtures stage it (read_supply).
            succeed(List.of("spec-kitty", "mission-type", "add", pinnedPackRoot(missionType).toString(),
                    "--mission-type", missionType));
        }
        if (!git("status", "--porcelain").isBlank()) {
            git("add", "-A");
            git("commit", "-m", "set up spec-kitty");
        }
        projectReady = true;
    }

    /**
     * Creates a coordination Mission and returns the full Mission slug the CLI assigned to it.
     *
     * <p>The topology is explicit because the scenarios that use this builder (abort, discard,
     * per-Mission status) are about a coordination Mission. Since #7282 a create without
     * {@code --topology} records an unsettled {@code single_branch} Mission instead: it switches the
     * checkout onto that Mission's topic branch and leaves its {@code spec.md} scaffold uncommitted.
     * A second such create is then refused with {@code WRITE_CHECKOUT_DIRTY}, and that refusal is
     * intended: the first Mission's untracked scaffold would otherwise follow the checkout onto the
     * second Mission's branch. A scenario about the default topology commits or discards the first
     * scaffold before the next create.
     */
    public String createMission(String slug) {
        ensureProject();
        List<String> create = new ArrayList<>(List.of("spec-kitty", "agent", "mission", "create", slug, "--json",
                "--topology", "lanes_with_coord"));
        create.addAll(MISSION_TYPE);
        CliResult result = succeed(create);
        Matcher matcher = MISSION_SLUG.matcher(result.stdout());
        if (!matcher.find()) {
            throw new IllegalStateException("No mission_slug in the output of 'mission create':\n" + result);
        }
        return matcher.group(1);
    }

    /**
     * The root of the pinned Open Packs pack that holds {@code missionType}
     * ({@code tests/_support/fixtures/open_packs/<sha>/packs/<pack>/}), at the revision and from the
     * pack {@value #PIN_MODULE} records ({@code OPEN_PACKS_SHA}, {@code PINNED_PACK_OF}), so both
     * suites supply the same definitions.
     */
    static Path pinnedPackRoot(String missionType) {
        Path repoRoot = CliUnderTest.findRepoRoot();
        String module;
        try {
            module = Files.readString(repoRoot.resolve(PIN_MODULE));
        } catch (IOException e) {
            throw new UncheckedIOException("Could not read the Open Packs pin in " + PIN_MODULE, e);
        }
        Matcher sha = OPEN_PACKS_SHA.matcher(module);
        if (!sha.find()) {
            throw new IllegalStateException("No OPEN_PACKS_SHA in " + PIN_MODULE);
        }
        Matcher pack = Pattern.compile(String.format(PACK_OF_ROW, Pattern.quote(missionType))).matcher(module);
        if (!pack.find()) {
            throw new IllegalStateException("No PINNED_PACK_OF row for " + missionType + " in " + PIN_MODULE);
        }
        Path root = repoRoot.resolve("tests/_support/fixtures/open_packs").resolve(sha.group(1)).resolve("packs")
                .resolve(pack.group(1));
        if (!Files.isDirectory(root.resolve("missions").resolve(missionType))) {
            throw new IllegalStateException("The pinned Open Packs pack does not hold " + missionType + ": " + root);
        }
        return root;
    }

    private CliResult succeed(List<String> args) {
        CliResult result = cli.apply(args);
        if (result.exitCode() != 0) {
            throw new IllegalStateException("Building the mission fixture failed at " + args + ":\n" + result);
        }
        return result;
    }

    private String git(String... args) {
        List<String> command = new ArrayList<>(List.of("git", "-c", "user.name=" + GitFixture.GIT_NAME,
                "-c", "user.email=" + GitFixture.GIT_EMAIL, "-c", "commit.gpgsign=false"));
        command.addAll(List.of(args));
        ProcessBuilder builder = new ProcessBuilder(command);
        builder.directory(workDir.toFile());
        builder.environment().clear();
        builder.environment().putAll(environment);
        ProcessRunner.Outcome outcome = ProcessRunner.run(builder, GIT_TIMEOUT, "git " + List.of(args));
        if (outcome.exitCode() != 0) {
            throw new IllegalStateException("git " + List.of(args) + " failed:\n" + outcome.output());
        }
        return outcome.output();
    }
}
