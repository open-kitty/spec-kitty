# Spec Kitty Charter

> Created: 2026-01-27
> Version: 2.0.0
>
> This charter states the conventions for working on the Spec Kitty repository. Amendments are
> proposed by pull request and take effect when the Operator merges them; their history is in git.

## Purpose

Spec Kitty is building the operating system for Governed AI Delivery: it helps
individuals and teams reduce the time from agreed intent to a verified, useful result,
with human-led decision-making and accountability at the centre of the work. Changes are
judged by whether they shorten that path without weakening what it requires: a clear purpose, verification proportionate to
the risk of the work, and evidence that the result was useful.

This charter captures the technical standards, architectural principles, and development practices for Spec Kitty. All changes and pull requests should align with these principles.

### How this charter applies

- **It is read, not resolved.** Core does not read this file. This repository names no
  Charter provider (it has no `.kittify/charter/charter-service.json`), so
  `spec-kitty charter context` reports `CHARTER_PROVIDER_NOT_ESTABLISHED` here; contributors
  and agents read this charter directly.
- **Cited doctrine is guidance published in Open Packs.** The directives, procedures,
  tactics, styleguides and profiles named below (`DIRECTIVE_044`,
  `adversarial-squad-deployment`, ...) are published in Open Packs
  (`open-kitty/open-packs`). This charter states the rule; the cited artifact carries the
  detail. Core neither resolves nor activates them.
- **Purpose before proxy wins.** The engineering directive "Purpose before proxy"
  (`DIRECTIVE_056`, text in `AGENTS.md`) is binding. Where text in this charter conflicts
  with it, the directive wins and the text is amended. Mandatory checks, integrity
  protections and release requirements stay in force.

---

## Governing Principles

These bind every action; detail lives in the referenced doctrine and the sections below.

- **Single canonical authority.** Every rule, surface, and identity has ONE owning
  source. Reconcile (extend/reference) existing doctrine rather than add a second
  authority; prefer require-canonical + migration over no-canonical-field fallback
  branches; chase unification, not parity with a dead quirk. (Principle — reviewers
  weigh it; not an automated rejection.) → `DIRECTIVE_044`, `canonical-source-unification`.
- **Architectural alignment.** Respect the declared architecture — shared-package
  boundaries (external contract packages vs the internal runtime), the governance
  provider boundary, and the integrity of module seams. New surfaces align to the
  existing structure, not around it.
  → `DIRECTIVE_001` (architectural-integrity), the Architecture sections below.
- **Domain-driven splits + tiered rigour.** Model bounded contexts; keep aggregates
  well-formed; apply MORE rigour to core domain logic than to glue/IO.
  → `domain-driven-design` paradigm, `tiered-standards` + `aggregate-design-rules` styleguides.
- **ATDD-first.** Drive features outside-in from acceptance criteria, writing the test
  first where it gives useful feedback; the acceptance test is the contract. → `acceptance-test-first`, the ATDD-First Discipline section below.
- **Glossary & terminology adherence.** Use the canonical terms; keep domain language
  precise across specs, code, and docs; the terminology canon (Mission, not Feature) is
  enforced. → the Terminology Canon section below, `contextive` toolguide.

## Quality & Tech-Debt Standing Orders

Nine standing practices that keep spec-driven missions honest. Each rule below is
binding actionable guidance; the full how-to lives in the referenced doctrine
artifact. **Throughline:** never trust a green check, a clean diff, or a confident
summary — verify against live code, witness the bug in a real run, and let
independent adversarial perspectives try to break the work *before* it lands, at
the cheapest point in the lifecycle.

1. **Adversarial squad cadence.** Run a profile-loaded adversarial squad at the
   planning point-cuts the procedure defines, casting the profiles whose focus
   answers that point-cut's question. Optional and advisory, never a hard gate.
   → `adversarial-squad-deployment` procedure (the single owner of when, who,
   and how).
2. **Campsite cleaning & incremental debt paydown.** *Open* a mission/WP by
   campsite-cleaning the surfaces it will touch **first** — resolve their Sonar
   findings, extract/decompose over-long functions/files, refactor the methods
   about to change — *before* the functional change, as a tidy-first enabler
   (behavior-preserving, focused tests, a distinct preceding step; dispatch a
   campsite scout on god-surfaces). Then fold only *domain-matched* debt at each
   point-cut; debt that cannot be cleared in-mission becomes a tracked follow-up.
   → `DIRECTIVE_025`.
3. **Mission tracer files.** Seed three tracer files (tooling-friction, approach,
   design-decisions) at planning, append during implementation, assess at close —
   friction and rationale feed the next mission. → `mission-tracer-files` procedure.
4. **Test remediation & bug-fix discipline.** Judge the test, not git-blame
   (stale → re-pin, stub → delete, valid → fix the product); reproduce the defect
   through the pre-existing entry point and show the test detects it (it fails on the
   pre-fix sources); report the actual sequence and never retro-manufacture a red
   commit (Purpose before proxy); require live evidence over "looks fixed";
   use realistic data; never retry-to-green. → `DIRECTIVE_041`, `DIRECTIVE_034`.
5. **Architectural gate discipline.** A gate must name the guarantee it protects and
   who relies on it; a gate that cannot is not added, and one that no longer can is
   retired. Purpose before proxy governs how a gate verifies its guarantee.
   → `DIRECTIVE_056`.
6. **Canonical sources & unification.** Use canonical templates/skills/CLI, never
   improvise or copy an older mission; chase unification, not parity; a missing
   command is a gap to file upstream; guard the terminology canon. → `DIRECTIVE_044`,
   `canonical-source-unification`, `terminology-guard`.
7. **Git & workflow discipline.** PRs only, the operator merges;
   read intent before any high-risk op; isolate PR-touching agents in a worktree;
   no version numbers in scope. → `DIRECTIVE_045`, `pr-agent-worktree-isolation`.
8. **Mission hygiene.** Reviewer and implementer are distinct roles; every addressed
   issue gets an issue-matrix row + claim + tracker comment naming the mission;
   give implementers ownership-map leeway (no-overlap is the real guard); apply
   tiered rigour. → `planning-and-tracking` styleguide,
   `reviewer-implementer-role-separation`, `ownership-map-leeway`.
9. **Red-main & release discipline.** A red mainline is an honest signal of a
   known release-blocking (P0) defect — never green-wash it (no reverting an
   honest red, no declining a bug's reproduction test). Mainline CI status is the
   authoritative release gate: **red CI == no release**. When a P0 is filed or
   accepted, land a failing reproduction test; do not spend expensive QA or manual
   testing on a red base; work red main down as top priority. Transparency over
   convenience — it's broken, we hate it, but it's the truth, so we do not hide it.
   → `red-main-release-discipline` procedure, ADR `2026-07-17-1`.

### Reconciling change-scope tensions (small diff ↔ boy-scout ↔ locality)

Three rules each bound the size of a change from a *different* angle, and
by design they are **not fully compatible** — the tension is real and intentionally
left unresolved at the rule level, then reconciled per-change:

- **`change-apply-smallest-viable-diff`** (tactic) minimizes the *diff itself* — the
  smallest file set and smallest edit within each file that achieves the stated goal;
  stop once the goal is met.
- **`DIRECTIVE_025` Boy Scout Rule** licenses *opportunistic in-place improvement* of
  areas you already touched — fix the failing test/lint/type error surfaced there by
  default, and at planning point-cuts fold *domain-matched* debt. This pulls the change
  *larger*.
- **`DIRECTIVE_024` Locality of Change** minimizes *blast radius* — keep edits close to
  the problem, separate opportunistic cleanup from functional work, resist scope creep.

These genuinely pull in different directions, so no rule silently wins.
`RECONCILE_CHANGE_SCOPE_TENSIONS` (directive, advisory) is the
single place to weigh all three on a specific change, with this resolution order:

1. **Smallest-viable-diff picks the file set and edit size first** — the minimal files
   and minimal edit for the stated goal.
2. **Boy Scout Rule then governs cleanup strictly *inside* that file set** — fix
   touched-area breakage and apply proportional tidy-up, **without adding files** to the
   set chosen in step 1.
3. **Locality of Change is the brake** — it stops either rule from *growing the file
   set*. Any extension beyond the touched area must be directly connected to the goal,
   proportional, and carry a one-line rationale (a tracker reference for anything
   genuinely broad).

Record what was folded in and what was deferred, and why, in task/review context rather
than silently picking a side. The reconciler resolves the tension for a given change; it
does **not** retire, weaken, or supersede any of the three rules — all remain
independently valid. Note the interaction with Standing Order #2's
*tidy-first* sequencing: an opening campsite-clean is a **distinct, behavior-preserving
step that precedes** the functional change (and may legitimately open its own surfaces
for that purpose); the reconciliation order above governs the *functional* change that
follows. → `RECONCILE_CHANGE_SCOPE_TENSIONS`, `DIRECTIVE_024`, `DIRECTIVE_025`,
`change-apply-smallest-viable-diff`.

## Agent Operating Discipline

How agents and orchestrators should work so quality and context survive long missions.

- **Model discipline.** Match model strength to the task: the strongest model for hard
  judgment — sizing, fakeability, code-truth, review, architecture — and a cheaper model
  for grounded or mechanical passes. Never run high-stakes review or design on a light
  model. → `model-task-routing`.
- **Delegate to preserve context.** Use subagents for work that can run in an isolated
  context — a work package in its own worktree, a review against a fixed diff, a focused
  investigation — so the orchestrator's context stays clean. Each delegation LOADS the
  relevant doctrine profile (not merely a persona name). Compact after task pivots; do not
  combine architecture, debugging, and implementation in one long context.
  → `autonomous-operation-protocol`.
- **No full heavy-suite runs in mission work.** During implement, review,
  fold/rework, and closeout/pre-PR — by the orchestrator and every dispatched
  implementer/reviewer subagent — never run a full-directory or whole-repo
  sweep of `tests/architectural/`, an e2e/full-integration suite, a
  performance/stress/timing suite, or `make test-full`; run the targeted
  files, the specific named architectural gate files the change implicates,
  and the owning module's fast tier instead, and record commands + counts in
  the PR. CI (the module matrix, `ci-nightly`, the aggregate gate) owns the
  full/cross-cutting/nightly runs; exception only on an explicit operator
  request. This is this charter's own rule, named
  `NO_FULL_HEAVY_SUITES_IN_MISSION`; it reconciles with (not duplicates)
  `no-parallel-duplicate-test-runs` and `red-main-release-discipline`.

## Collaboration Strategy

How missions are executed between the operator (human-in-command) and the governed
agents working in session.

- **Dispatch a governed profile to run the mission.** The operator delegates mission
  execution to a governed orchestrator; planning and tracker work runs under
  `planner-priti` (profile LOADED, not a persona name). The orchestrator **claims** the
  mission's tickets (assign the operator + a comment naming the mission), **plans**
  (spec → plan → tasks, with an adversarial squad at each planning point-cut), and
  **runs** the implement→review loop to completion.
- **Issue branch first.** Completed mission work is opened from an
  `issue-<n>-<slug>` branch as a pull request targeting `main`, with compact history.
- **Draft PR first.** The implementer runs the required tests and self-review, then
  opens the PR as a draft; the lean modular CI and in-session reviewers (human or agent)
  own review.
- **The operator merges.** Implementers never merge. → git/workflow discipline
  (`DIRECTIVE_045`), Agent Operating Discipline above.

## Governance by Workflow Action

Quick map from workflow action to the rules that bind it (the cited doctrine carries
the detail; in a project with an established Charter provider,
`spec-kitty charter context --action <action>` returns what that provider puts in force).

- **Specify / Plan** — reconcile-don't-duplicate (check for an existing authority before
  adding one); run an adversarial squad at each planning point-cut (advisory, never a
  gate); fold only domain-matched debt; model bounded contexts with tiered rigour; assign
  no version numbers in scope.
- **Implement** — acceptance-test-first where it gives useful feedback, and a fix's test
  shown to detect the defect through the pre-existing entry point; add a gate only for a
  named guarantee (Standing Order #5); use canonical sources (no improvise); keep the
  terminology canon; append the mission tracer files.
- **Review** — reviewer ≠ implementer; validate against the diff's full targeted
  test surface (every file/module the change touches, not a hand-picked subset of
  it) plus the specific named architectural gate files it implicates — never a
  full `tests/architectural/`/e2e/performance/`test-full` sweep during mission
  work (`NO_FULL_HEAVY_SUITES_IN_MISSION`, under Agent Operating Discipline); verify no duplicate authority, no
  dead code, and live evidence; apply tiered rigour; grant ownership-map
  leeway (no-overlap is the real guard).
- **Merge** — PRs only, the operator merges; isolated PR-review
  agents; issue-matrix + tracker hygiene.

## Writing, Communication & Diagramming Doctrine

These rules bind agent-authored prose, documentation, and diagrams; the full how-to
lives in each referenced artifact. Enforcement levels are noted where they bind harder
than advisory.

- **Audience-oriented writing.** Any artifact meant for a human reader must name its
  target persona *before* drafting and calibrate vocabulary, detail, and structure to
  that reader — not to the author's own familiarity. Prefer persona-specific variants
  over one artifact that serves everyone and therefore no one. Pick a reader from the
  published persona catalog rather than inventing one ad hoc. → `DIRECTIVE_047`
  (advisory), `writing-audience-catalog` tactic (+ audience personas:
  software-engineer, line-manager, nontech-educator, automation-agent,
  agentic-framework-core-team), `plain-language` + `professional-communications`
  styleguides.
- **Documentation structure.** Builds on the common-docs doctrine
  (`DIRECTIVE_042`, `common-docs` styleguide, `common-docs-*` tactics). One document is
  exactly one Divio quadrant (Tutorial / How-To / Reference / Explanation), declared in
  frontmatter; every non-decorative image/diagram carries descriptive alt text; every
  page carries an `updated: YYYY-MM-DD` freshness date (pages without one are treated
  as stale); code is the source of truth and docs mirror *shipped* behaviour (a
  doc/code disagreement is a doc defect). → `divio-type-discipline`,
  `docs-accessibility`, `docs-freshness-sla`, `publication-authority` styleguides.
- **Diagramming.** Model and reason about architecture with the C4 model's progressive
  zoom — System Context → Container → Component → Code — so each diagram serves one
  audience at one level instead of one all-in-one picture. Draw only the levels that
  earn their keep. This composes with the Mermaid and PlantUML rendering
  toolguides and the `architecture-diagram-review-checklist` tactic. → `USE_C4_MODEL_TECHNIQUES`
  (lenient-adherence), `mermaid-diagramming` + `plantuml-diagramming` toolguides.
- **Communication governance.** Cite the current canonical version of any versioned
  artifact (glossary, spec, doctrine, released document), never a cached/stale copy —
  stale analysis is confidently wrong, not merely lower-quality. A specialist agent
  opens with a short role/scope declaration so a mismatch can be caught early.
  Authentication credentials (tokens, keys, passwords, session cookies) must never be
  logged, echoed, or written into output, errors, or artifacts. → `DIRECTIVE_048`
  version-governance (**required**), `DIRECTIVE_049` agent self-introduction (advisory),
  `DIRECTIVE_050` credential-handling (**required**).
- **Supporting workflows.** Run continuous term capture/triage against the living
  glossary so terminology drift is caught early rather than in a big periodic cleanup;
  every factual claim in a research output is traceable to a named source (an unsourced
  claim is a hypothesis and must be labelled one). → `glossary-maintenance-workflow`
  procedure, `research-citation-discipline` styleguide.
- **Writing specialist profiles.** Governed delegation of writing work uses the
  specialist profiles: `comms-cleo` (professional communications), `diagram-daisy`
  (diagramming), `analyst-annie` (analysis), `lexical-larry` (glossary/terminology),
  `minutes-mahad` (meeting minutes), `scribe-sally` (documentation), and
  `synthesizer-sam` (synthesis).

## Technical Standards

### Languages and Frameworks

**Python 3.11+** is required for all CLI and library code.

**Key dependencies:**
- **typer** - CLI framework
- **rich** - Console output
- **ruamel.yaml** - YAML parsing (frontmatter)
- **pytest** - Testing framework
- **mypy** - Type checking (strict mode)

### Testing Requirements

- **pytest** with **90%+ test coverage** for new code
- **mypy --strict** must pass (no type errors)
- **Integration tests** for CLI commands
- **Unit tests** for core logic
- **Run only the affected test packages, not the full suite, whenever the change is scoped to a known surface.** The repository's test suite has ~17,000 tests and a full run is expensive in wall-clock time and orchestrator context budget. Per-WP and per-PR validation should target the directories that bound the change (e.g., `tests/specify_cli/audit/` for an audit-detector change, `tests/status/` for a status-model change). The full `pytest tests/` gate is reserved for: (a) post-merge mission-level validation against the merged mission branch, (b) explicit cross-cutting changes that touch shared infrastructure, and (c) release-candidate verification. Each WP must declare its targeted test surface in the WP prompt's validation section so reviewers can confirm scope. This applies with particular force to the computationally heavy suites (architectural, e2e, performance/stress/timing) — see `NO_FULL_HEAVY_SUITES_IN_MISSION`.

### Performance and Scale

- CLI operations must complete in **< 2 seconds** for typical projects
- Git operations should be efficient (no unnecessary clones/checkouts)

### Deployment and Constraints

- **Cross-platform:** Linux, macOS, Windows 10+
- **Python 3.11+** (no legacy Python 2 support)
- **Git required** (all worktree features depend on Git)
- **Verifiable release artifacts** via automated release workflow: every release is identifiable,
  accessible, verifiable (checksums) and consumable with standard Python tooling. The current
  provider is an operational choice (ADR [`2026-12-15-1`](../../docs/adr/4.x/2026-12-15-1-distribution-moves-from-pypi-to-github-releases.md)), not a charter constraint.

---

## Architecture: Governance and Mission Types

### Core consumes governance; it holds none

- **Charter supplies governance.** Charter (`spec-kitty-charter`) establishes and supplies
  a project's governance through its published contract. Core consumes it through its
  provider seam (`specify_cli.core.governance_provider`, `specify_cli.core.charter_provider`)
  and the `openkitty-charter-client` package (the optional `charter` extra). Charter is a
  service Core consumes, not a layer of Core: no Charter code is vendored, and Core never
  launches Charter. The Charter release Core pins is recorded in
  `pins/charter-service.source.yaml`; the release that qualifies 4.0.0 is tracked in #8410.
- **The provider pointer decides whether a project is governed.** A project whose
  `.kittify/charter/charter-service.json` names an activation (`activation_id`,
  `revision`, optional `on_unavailable`) is governed through Charter. A project without
  it is ungoverned, an ordinary and supported arrangement: its Missions run, and the
  guidance commands say that no provider is established.
- **Core reads no local governance.** Core holds no packs, doctrine, activation or
  glossary of its own, and reads none of the files earlier governance machinery wrote
  (under `.kittify/charter/` other than the pointer, `.kittify/charter-packs/`,
  `.kittify/glossaries/`, or `.kittify/overrides/` other than `workflows/`). Do not
  reintroduce local resolution, layering, defaults or fallbacks for governance (Wayfinder
  ADR-0007). Reusable doctrine is contributed to Open Packs; project-specific material
  becomes a project-local pack that Charter establishes.
- **One consultation per operation; thin reads.** An operation consults the provider at
  most once, within the client's timeouts. `spec-kitty charter context` and
  `spec-kitty agent profile show` return the provider's answer or its named state, never
  anything local. Core's step-scoped delivery is one route to governance; direct Charter
  consultation and a harness's own guidance are others.
- **When the provider is unavailable.** An operation that needs the provider's input
  (`agent mission create`; `next`, `agent action implement` and `agent action review`)
  refuses with a `CHARTER_*` code; an unreadable pointer counts as unavailable, and
  operations that do not need the input stay usable. `on_unavailable: report` lets the
  last three continue with the gap stated. `report` is a transitional arrangement for
  4.0.0 that departs from Keystone decision D7, as the Architect's disposition of
  21 December 2026 records (Wayfinder
  `docs/context/architect-disposition-2026-12-21-unavailable-provider-transitional.md`;
  open decision open-kitty/wayfinder#83). Work continued under `report` is not shown to
  adhere to governance, and Core adds no fallback governance. `report` is retired when
  #83 is decided or Charter publishes a policy for continuing without an answer.

### Mission Types are supplied, not bundled

- **Core bundles no Mission Type and pins no pack.** The CLI wheel ships no pack, and Core
  fetches none. A project supplies each Mission Type definition explicitly
  (`spec-kitty init --mission-type <path>`, `spec-kitty mission-type add <path>`), or, in a
  project connected to Charter, Charter supplies it.
- **A Mission runs only from the definition recorded at its creation.**
  `agent mission create` records the definition in the Mission
  (`kitty-specs/<mission>/mission-type/`), and every later step reads that copy; changing
  the supplied definition afterwards does not change a Mission already created. Core
  records the copy's digest but does not yet compare it, so an edit to the recorded copy
  takes effect without notice (Wayfinder `docs/architecture/observed-implementation.md`).
- **Definition-driven execution is the intended architecture, not yet the current one.**
  Core is to execute the definitions it is supplied, invoking only what a definition
  declares. Operation Clockwork and Operation Crossroads found that it does not yet: Core
  executes the supplied step list, prompts and file checks, but still selects behaviour by
  step name (a step named `implement` turns on work packages; other step names carry
  built-in checks), keeps the Work Package lifecycle fixed in code, and refuses a
  definition that names a lifecycle. Such incumbent specialisations, including the
  `software-dev` step ids, the `research` and `documentation` special cases, and the
  transitional limitations listed in `docs/guides/how-to/installation/upgrade-to-4-0.md`,
  describe the current implementation; they are not architectural requirements. Intent
  and evidence are in Wayfinder (`open-kitty/wayfinder`):
  `docs/architecture/domain/operational-coordination.md` (Definition-driven execution),
  the Architect's ruling of 22 December 2026
  (`docs/context/architect-ruling-2026-12-22-lifecycle-outcomes-and-executable-capabilities.md`,
  curated with the Crossroads findings in Wayfinder #137),
  `docs/architecture/observed-implementation.md`, and the Crossroads record
  (`docs/research/operation-crossroads-2026-12/README.md`, Wayfinder #136).
- **Change definitions upstream.** Mission Type definitions and their step prompts and
  templates are changed in Open Packs or through the project's Charter provider. Core's own
  command shells, operating skills and scaffold templates live in
  `src/specify_cli/assets/`; agent copies are generated by `spec-kitty init` /
  `spec-kitty upgrade` and are not edited by hand.
- **Test pins are test facts.** Test fixtures supply a pinned copy of the Open Packs
  definitions (`tests/_support/mission_definition.py`); that pin is not a runtime pin.

### Module layers

The enforced layer chain is `kernel <- {runtime, mission_runtime} <- specify_cli`. Its
single source of truth is the enforced pair: the `pyproject.toml` wheel package list
(`tests/architectural/test_pyproject_shape.py`) and the layer rules with their subpackage
allowlists (`tests/architectural/conftest.py`, `tests/architectural/test_layer_rules.py`).
Every other module map is a derived view.

---

## Architecture: Shared Package Boundaries

### External Contract Packages

`spec-kitty-events` is a true external package dependency of the Spec Kitty CLI. Treat it like a normal third-party Python library with Spec Kitty-owned governance:

- Consume released artifacts from the package's supported distribution channel through the normal dependency graph.
- Do not vendor its source into the CLI package.
- Do not commit path dependencies, editable installs, or moving branch refs for production or release builds.
- Use SemVer-compatible dependency ranges in library/package metadata where compatibility allows; keep exact artifact resolution in lockfiles and release records.
- Validate cross-repo behavior with consumer tests and compatibility fixtures rather than forcing every sibling package to release in lockstep.

`spec-kitty-events` owns event envelopes, payload schemas, committed fixtures, replay helpers, and event compatibility rules.

**Events services (ADR `2026-10-29-1`).** `spec-kitty-events` also owns the events
domain's Java services: the Mission Status Read API, the Mission Write API / event-log write
core, the shared `domain-model` and `event-log` libraries, and the `mission-status` and
`mission-write` contracts. It releases them on a separate `service-vX.Y.Z` line (a JVM jar,
native binaries for the targets its owner builds, contract bundles and conformance fixtures,
each with a sha256). Core consumes `spec-kitty-events` as two artifact kinds:

- **the Python package**, a SemVer range plus `uv.lock`;
- **the pinned service build**, which core pins with one lockfile per service
  (`pins/<service>.source.yaml`: tag, commit and per-asset sha256), bumped only through
  `spec-kitty service vendor`. The read-service pin is `pins/read-service.source.yaml`.

The `spec-kitty-cli` wheel stays pure: it ships the pins, never a service binary. The CLI
fetches the host binary on first need, executes it only when its digest matches the pin, and
fails closed with a named code and remedy when it cannot. There is no Python fallback writer.
Core reads and writes status only through the Events read and write services and their released
clients. The CLI launches both, bounded by a configured root, and never addresses ledger files,
their location or their persistence, which the services own (Operator rulings, 25 Dec 2026). The
client side that stays in core: the EventBridge port, the service launcher and the pinned clients.
`make dev-setup` fetches the pinned extras only, CI jobs fetch through the `sync-services`
action, and `release.yml` verifies the service pins before it builds. Core holds no copy of
the services or their contracts (only the five handoff fixtures `contracts/fixtures/fixture_0*.json`);
`tests/architectural/test_events_cutover_absent.py` keeps them absent. Java work on these
modules is done in `spec-kitty-events`. `docs/architecture/event-ledger-writers-and-readers.md`
stays frozen in core; corrections to it are made in `spec-kitty-events` (ADR `2026-10-29-1`
D-1). Still open: the write-service pin (it waits for a `spec-kitty-events` release carrying
`command-cli`) and binding the EventBridge to the launcher (#6195).

Charter is reached only as a service, through the provider seam and the optional
`openkitty-charter-client` package (see Architecture: Governance and Mission Types).

### Internal Runtime Boundary

Mission runtime behavior is CLI-owned implementation code, not an external shared dependency for the CLI release path.

- Runtime code used by `spec-kitty next` and mission execution should live inside this repository.
- CLI runtime code may consume `spec-kitty-events` as an external package contract where needed.
- The CLI must not require the standalone `spec-kitty-runtime` PyPI package at runtime.
- Do not add release gates that require publishing `spec-kitty-runtime` before the CLI can ship.
- If SaaS needs analogous mission execution behavior, establish an explicit SaaS-owned boundary or a new shared contract through a reviewed issue before reintroducing a shared runtime package.

### Development Workflow Requirements

For external package contract changes:

1. Change the owning package repository first.
2. Publish or prepare a versioned package artifact with compatibility notes.
3. Update CLI dependency constraints or lockfiles to consume that artifact.
4. Run CLI consumer tests that cover the changed contract.
5. Do not merge temporary path, git, branch, or editable-install overrides.

---

## Architecture: Branch and Release Strategy

### Current Branch Strategy (4.x)

**Active development** happens on `main`. The current line is **4.x**: the 4.0.0 cycle is at
release-candidate stage; the release line from rc9 to 4.0.0 is the **Legacy** closure (see Release Versioning below). The cycle's intent is declared in
[`docs/changelog/4.0.0.md`](../../docs/changelog/4.0.0.md). Milestones follow Core's
functional model (M1–M13), and deferred work carries the `status:deferred` label with a
"Reopen when:" line; the closed release milestones, such as CLI 4.x stable, are not reused.
Core's tracker guide
([`docs/development/how-to/manage-issue-tracker.md`](../../docs/development/how-to/manage-issue-tracker.md))
holds the working detail.

**Branch layout:**
- **`main`** — Active development. All new features, bug fixes, and releases target `main`.
- **`remotes/origin/1.x-maintenance`** — Historical. The 1.x local-only CLI is in maintenance mode. Only security and critical bug fixes are accepted.

### Release Versioning

- **4.x** — Current active line: governed delivery from agreed intent to a verified result. **4.0.0 is released when the qualified journeys work.** There is no deadline, and the release number is not an engineering constraint: work is not classified as a release blocker, or waived, to meet a scope. Release candidates ship to early adopters off `main` in the meantime, and red-CI-no-release (Standing Order #9) holds per release candidate. **What qualifies the Legacy line (rc9 → 4.0.0):** (a) **local CLI integrity** — the CLI never reports success while it loses, overwrites or strands local work; (b) **the release-process controls** — red-CI-no-release (Standing Order #9), the required checks, and the owner-and-controller-executed publication steps of `RELEASE_CHECKLIST.md`; and (c) **Charter's governed journey** — Core 4.0.0 is qualified against a released Charter service, as issue #8410 records (its conditions and qualifying composition live there, not here). **Events-service integration is not part of that qualification and is deferred**, as is further service integration such as the mission-status API backend (ADR `2026-10-01-2`); that is successor-architecture work that continues after 4.0.0. Team Kitty is **"Multiplayer Mode"**, the **consumer** side of the open-core Mission Status Read API: consumer-side UI/multiplayer surfaces built on that API, and the status produce seam (`status/adapters.py`), may be built; hosted surfaces (hosted auth, the hosted backend, the SaaS surface) are not part of open-core and are not built unless the operator asks (ADR `2026-10-06-1`).
- **3.x** — Closed. The last release was **3.2.7** (2026-09-10). Documents scoped to 3.2.x/3.3.x are historical records.
- **1.x** — Historical maintenance branch. YAML activity logs, local-only operation, no spec-kitty-events dependency.

### Development Principles

- All new features target `main`
- Breaking changes are allowed during pre-release alpha/beta cycles
- The `spec-kitty agent mission branch-context --json` command resolves the deterministic branch contract for any mission
- Do not hardcode branch names in templates or scaffolding; use the resolved branch context

### Programme PR Workflow

**All changes must land on `main` through a pull request. Direct pushes to `main` are never allowed — not for mission merges, hotfixes, doc updates, or any other reason.**

GitHub enforces it: the `main` rulesets require a pull request, forbid force-pushes and
deletion, require linear history and resolved review threads, and require three status
checks (`Clean install verification`, `router gate`, `CI Modules gate`). They require no
approving review count; the operator merges. The PR shape is
[`.github/PULL_REQUEST_TEMPLATE.md`](../../.github/PULL_REQUEST_TEMPLATE.md) and the landing
steps are in [PR landing](../../docs/development/how-to/pr-landing.md).

### Agent Push Authorization (binding)

Agents are **not allowed** to push directly to `origin/main` under any circumstances. This includes `spec-kitty consolidate`.

**Required workflow for mission merges:**
1. Run `spec-kitty consolidate` locally — this merges lane branches into local `main`.
2. Create the ticket branch: `git checkout -b issue-<n>-<slug>`
3. Push it: `git push origin issue-<n>-<slug>`
4. Open a PR targeting `main`: `gh pr create --title "..." --body "..."`
5. Do **not** merge it; the operator owns that step.

**Required workflow for all other changes (hotfixes, docs, config):**
1. Start work on a named branch, never on `main` directly.
2. Push the branch and open a PR.
3. Never push `main` directly.

**When `safe_commit` refuses on a locally guarded branch, agents must:**
1. Use the mission lane branch/worktree as intended by the workflow.
2. If planning artifacts need to land on `main`, create an `issue-<n>-<slug>` branch instead of bypassing the guard.
3. Never silently work around the guard with raw git commands or `SPEC_KITTY_ALLOW_PROTECTED_BRANCH_COMMITS=1`.

---

## Code Quality

### Pull Request Requirements

- Use the exact PR body sections of `.github/PULL_REQUEST_TEMPLATE.md`.
- Run the tests the repository's test policy requires (`AGENTS.md`, "Test policy") and open
  complete work as a draft PR.
- Implementers never merge; the lean modular CI and in-session reviewers (human or
  agent) own review, and the operator merges.

**Readable and consistent PRs are binding** (directive `046-readable-consistent-prs`). Every mission branch / PR an agent hands the operator must be:

- **Linear** — rebased onto the current upstream base and compacted into a small set of logically-sliced commits (rebase over merge; a non-reordering, behaviour-preserving snapshot chain per the `clean-linear-commit-history` tactic, never an interactive reorder).
- **Consistent / complete** — the intended scope is finished; only genuinely high-effort / mission-sized work is deferred, and only as a tracked follow-up with a rationale.
- **Independently reviewed** — the aggregate diff has had an independent review before, or in parallel to, opening the draft PR, with real findings folded in while it is still a draft; an adversarial review squad is the recommended mechanism (not a mandated gate). The review is proportionate to the risk of the change. The PR describes the review actually performed (what it derived from the evidence, reproduced or challenged, and who produced, assessed and accepts the work) and any limitation that materially affects confidence in its conclusions. A same-model or delegated review (for example a subagent of the implementing session) is not inherently non-independent, and a different model, profile or session does not by itself make a review independent; "independent" is never stated unqualified (`DIRECTIVE_046`, see also open-kitty/open-packs#424; Purpose before proxy).

The standing close-out sequence that produces such a PR — accept → resolve issue verdicts → aggregate review squad → local merge → compact history → rebase onto upstream → draft PR + pre-merge squad → hand off — is captured as the `mission-wrap-up-sequence` procedure. The operator, not the agent, performs the mainline merge (`045-prs-only-and-read-intent`).

### Code Review Checklist

- Tests added for new functionality
- Type annotations present (mypy --strict passes)
- Docstrings for public APIs
- No security issues (credentials, secrets handling)
- Breaking changes documented in a changelog fragment (`docs/changelog/unreleased/`)

### Quality Gates

- Required pytest surface passes (targeted packages for scoped changes; full suite only for the cases named in Testing Requirements)
- Type checking passes (mypy --strict)
- No regressions in existing functionality
- Documentation updated (README, CLI help text)

### Documentation Standards

- **CLI commands:** Help text must be clear and include examples
- **Public APIs:** Docstrings with parameter types and return values
- **Breaking changes:** Update migration guide in docs/
- **Architecture decisions:** Capture in ADRs (`docs/adr/4.x/`)

### Branch-Intent Terminology Governance

- Use **`repository root checkout`** for the non-worktree checkout where planning commands run.
- Use **`current branch`**, **`target branch`**, **`planning_base_branch`**, and **`merge_target_branch`** for branch semantics.
- Do **not** use **`main repository`**, **`main repo`**, or **`main repository root`** in user-facing docs or prompts.
- Do **not** use **`main`** as a generic default branch name. Only use `main` when the actual branch is `main`.
- When a document needs to talk about location and branch in the same sentence, name both explicitly instead of implying one from the other.

### Identifier Safety Rules

1. Database names, lane identifiers, and other storage-facing slugs generated from user, branch, lane, mission, or tracker input must remain ASCII-only and deterministic. Sanitizers must use an explicit ASCII allowlist such as `[A-Za-z0-9_]` or opt Python regular expressions into ASCII semantics with `re.ASCII`; do not rely on default Unicode `\w` or `\W` behavior for database-safe identifiers.
2. Any change to identifier normalization or slug sanitization must include regression coverage for non-ASCII input, including at least one accented Latin example and one case that proves the produced storage identifier is `.isascii()`.

---

## User Customization Preservation

### Ownership Boundaries for Mutating Flows

- This section governs **Spec Kitty development itself**. It is a maintainer rule for the Spec Kitty codebase and release process; it does not stand in for the governance a user's own project establishes through its Charter provider.
- Package-owned mutation flows (`init`, `upgrade`, install/remove/sync commands, shipped-asset refresh, and migrations) must treat user-authored custom commands, custom skills, and project overrides as **user-owned assets** by default.
- No mutating flow may overwrite, delete, rename, or chmod a user-owned customization unless the exact path is explicitly package-managed or manifest-tracked.
- Name-based heuristics alone are not sufficient proof of package ownership. Broad matching of `spec-kitty.*` command names creates a real risk of clobbering user-authored slash commands that were never shipped by Spec Kitty.
- When package-managed files share a directory with user-authored files, cleanup and migration logic must scope destructive changes only to known package-owned paths and leave unknown or third-party files untouched.
- If ownership cannot be proven from manifest data or an explicit managed-path contract, the safe behavior is to preserve the file and emit a warning instead of deleting or rewriting it.

### Proof Trail

- `src/specify_cli/skills/command_installer.py` codifies the boundary for shared skills roots: third-party paths under `.agents/skills/` are never touched unless they are manifest-owned.
- `src/specify_cli/upgrade/migrations/m_3_1_2_globalize_commands.py` is the motivating hazard: broad `spec-kitty.*` filename matching can incorrectly classify user-authored custom slash commands as shipped assets and remove them.
- Any future migration, installer, or cleanup path that mutates user-visible command or skill directories must document its ownership proof and show why it cannot hit custom user files.

---

## Local Docker Development Governance (`spec-kitty-saas`)

The SaaS repository serves the hosted Team Kitty product, which is no longer actively
supported. This section binds only work the operator explicitly requests there. When such
work touches the SaaS repository, all contributors and agents must use a two-mode Docker workflow:

1. **`dev-live` mode** for active implementation loops
- Live code volumes
- Django autoreload
- Vite dev server
- Primary commands: `make docker-app-up-live`, `make docker-app-down-live`

2. **`prod-like` mode** for pre-merge and pre-deploy validation
- Image-based parity stack
- Primary commands: `make docker-app-up`, `make docker-auth-check`, `make docker-app-down`

Mandatory gate:
- A `prod-like` authenticated preflight must pass before considering SaaS integration work complete.

Operational reference:
- `spec-kitty-saas/docs/docker-development-modes.md` (sibling SaaS repo checkout)

---

## Central CLI-SaaS API Contract

- Hosted backend work (hosted auth, the hosted backend, the SaaS surface) is not done unless the operator asks (ADR `2026-10-06-1`); consumer-side work on the Mission Status Read API is not hosted work. Any change that alters the hosted wire surface must still update the contract below.
- The published current-state CLI↔SaaS contract lives at `../spec-kitty-saas/contracts/cli-saas-current-api.yaml`.
- Any CLI change that alters hosted routes, request/response bodies, auth headers, websocket behavior, sync payloads, or tracker control-plane semantics must update that contract in the same change.
- ADRs, PRDs, and roadmap notes may describe future APIs, but the authoritative reference for what the CLI actually speaks to SaaS today is that contract file.

---

## Tracker Ticket Assignment Rule

1. When an agent starts implementing work from a tracker-backed issue for this repository, the agent must assign that ticket to the Human-in-Charge (HiC) before or as part of beginning the implementation. For Spec Kitty today, GitHub issues are the active tracker case and must follow this rule.

## Pre-existing Failure Reporting Rule

1. When an agent encounters pre-existing test failures while working in this repository, the agent MUST open a GitHub issue reporting them before treating those failures as accepted baseline context or continuing past them. The issue must include the command run, the relevant failure summary, and why the agent believes the failures are pre-existing rather than introduced by its current change.

---

## Governance

### Amendment Process

Any maintainer can propose amendments via pull request. Changes are discussed under the
standard PR review process, and an amendment takes effect when the Operator merges it.
State each amendment as the convention that now holds; do not add dated change notes to
this file, since its history is in git.

**For major architectural changes:**
1. Write ADR (Architecture Decision Record)
2. Open PR with ADR + implementation
3. Discuss trade-offs and alternatives
4. Merge after review

### Compliance Validation

Code reviewers validate compliance during PR review. Charter violations should be flagged and addressed before merge.

### Exception Handling

Exceptions discussed case-by-case. Strong justification required.

**If exceptions become common:** Update charter instead of creating more exceptions.

---

## Attribution

**Spec Kitty** derives from GitHub's [Spec Kit](https://github.com/github/spec-kit). As the Spec Kit MIT license requires, `LICENSE` keeps GitHub's original copyright notice (`Copyright GitHub, Inc.`) next to Spec Kitty, Inc.'s, and both notices ship with every copy, including the wheel.

**License:** MIT for Spec Kitty's own code. See [`LICENSE`](../../LICENSE). Third-party components bundled in this repository (HumanLayer's `show-me` skill, MIT) keep their own terms; see [`NOTICE`](../../NOTICE).

---

## Terminology Canon (Mission vs Feature)

- Canonical product term is **Mission** (plural: **Missions**).
- `Feature` / `Features` are prohibited in canonical, operator, and user-facing language for active systems.
- Hard-break policy: do not introduce or preserve `feature*` aliases (API/query params, routes, fields, flags, env vars, command names, or docs) when the domain object is a Mission.
- Use `Mission` / `Missions` as the only canonical term in active codepaths and interfaces.
- Historical archived artifacts may retain legacy wording only as immutable snapshots and must be explicitly marked legacy.

### Regression Vigilance

The `--feature` → `--mission` rename is a recurring source of regressions, because:
1. New code copies from old code that still uses `feature` as variable names (the internal Python parameter name is `feature` even when the CLI flag is `--mission`)
2. Error messages and guidance strings are written ad-hoc without checking the canon
3. Subagent-implemented code may not see this charter

**Hyper-vigilance rules:**
- Every PR that adds a new `typer.Option` or `argparse.add_argument` for a mission slug MUST use `--mission` as the primary name. `--feature` is only acceptable as a hidden secondary alias.
- Every PR that adds an error message mentioning a CLI flag MUST reference `--mission`, not `--feature`.
- Every PR that adds a command example in templates or docstrings MUST use `--mission`.
- Code reviewers MUST grep for `--feature` in new/changed lines and reject any non-alias usage.
- The upstream contract at `src/specify_cli/core/upstream_contract.json` lists `--feature` as a **forbidden CLI flag** for new code. This is authoritative.

---

## Allowlist Policy (binding)

(a) An architectural allowlist exists only where a named guarantee needs it. A gate whose
guarantee holds without exemptions has no list, and a list that empties goes, with its
loader. A site that is not on a list fails the gate. A stale entry, one that no longer
matches anything, never fails a gate: a gate may report it, and whoever finds it removes
it in the same change, because a path-keyed entry left in place would exempt a file later
created at that path without review. No tooling is built to maintain allowlists. Gates
that still fail on a stale entry are brought into line under #8399.

(b) An allowlist entry names an owner and the condition under which it ends. It carries
a date only where someone will act on that date.

(c) No size cap, central baseline file, shrink quota, drain date or "target 0 by a
release" commitment governs a list. A list ends when the ending conditions of its entries
are met.

---

## `__all__` Declaration Convention (binding per C-007)

Every module under `src/kernel/` MUST declare `__all__`.
The symbol-level dead-code gate (`tests/architectural/test_no_dead_symbols.py`)
walks `__all__` and asserts every name has at least one caller in `src/`.

Future expansion to other subpackages is a per-mission scope decision.

---

## ATDD-First Discipline (binding per C-011)

Every implementation work package delivers acceptance tests that pin the
user-observable behaviour it delivers, and those tests must be able to detect
its absence: they fail on the WP's `planning_base_branch` sources and pass on
the WP's final commit. The reviewer verifies that red→green, by running the
tests against the base sources.

Write the acceptance test first where that gives useful feedback, design
discovery or defect reproduction; for a bug fix it usually does. A separate,
earlier test commit is not required, and one is never manufactured after the
fact to look test-first. Report the actual development sequence and evidence
in the WP and the PR.
