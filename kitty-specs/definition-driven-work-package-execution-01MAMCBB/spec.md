# Mission Specification: Definition-driven work-package execution

**Mission Branch**: `kitty/mission-definition-driven-work-package-execution-01MAMCBB`
**Created**: 2026-12-24
**Status**: Draft
**Input**: Commission "Definition-driven work-package execution" (24 December 2026). Authorised by the Operator; architectural coordination K4::Navigator; implementation owned by Cloud Kitty. It is relayed by the Root Dispatcher with the Lab's four conditions, the Lab's scope change (this Mission also owns step-transition guard evaluation, formerly Crossroads II's I4), and the Operator's answers of 24 December 2026. Those answers are: open the Mission now; draft the Events change for review; the architectural ruling on consolidation integrity, quoted under Constraints; G-A belongs to this Mission as an Open Packs change. Evidence: Operation Departure (2b); Crossroads, Clockwork, Afterimage and Front Door II in Wayfinder.

## Intent Summary

- **Primary actor:** a person running an undertaking under a Mission Type whose work-package lifecycle someone else authored: a pack author through Open Packs, a governed project through Charter, or an ungoverned project that supplies a definition explicitly.
- **Trigger:** the definition declares its own work-package lifecycle, Mission-level transitions with guards, step moves and completion conditions. Core is asked to run it.
- **Outcome:** Core runs the undertaking as written:
  - Work Packages start in the authored initial state and move only along authored edges whose guards pass.
  - Steps are entered and left by authored transitions and completion conditions.
  - The undertaking concludes in authored terminal states with authored outcomes, recorded truthfully and recoverable from a fresh checkout.
  - Consolidation keeps its integrity guarantees without relying on lane or step names.
- **Rules that always hold:**
  - What Core cannot execute is refused by name, never silently dropped or translated into the incumbent lanes.
  - No universal lane vocabulary, review methodology or completion predicate is imposed on a definition that does not declare it.
  - Lifecycle legality is decided by coordination (Core). Events records facts. Charter supplies definitions.
- **Boundary:** Core consumes and executes definitions. It does not author them (Open Packs), establish or validate them (Charter), or own the record's integrity (Events).

## Domain Language

| Term | Meaning | Avoid |
|---|---|---|
| work-package lifecycle | The lifecycle a Mission Type references for its Work Packages (Charter ADR-0089 d.1): initial state, states, terminal states with optional outcome, transitions with events and guards | "lanes" for an authored lifecycle; "lane machine" |
| move | A step's declared Work Package edge (ADR-0089 d.4) | "transition" for a step's declaration |
| completion condition | A step's `completes_when`: the step may be left only while every Work Package is in one of its states (ADR-0089 d.5) | "done check" |
| Mission-level transition | A step's declared transition to another step or `end`, on an event, with guards (ADR-0050 d.8) | "back-edge" for every transition |
| terminal progression | A Work Package or the undertaking has reached a terminal state | "fulfilment" |
| outcome | The author-defined identifier a terminal state declares (ADR-0089 d.12) | "status" |
| fulfilment | The undertaking's declared requirements and completion conditions hold | "acceptance" |
| acceptance | An authorised decision that the result is accepted | "done" |
| operational provenance | Attributable records of actual decisions, reviewed content, execution baselines and contribution boundaries, independent of state and step names | "lane stamp" |
| incumbent lifecycle | Core's nine-lane software-development lifecycle, from now on only as authored in Open Packs' foundation `work-package` lifecycle | "the lifecycle" |

## User Scenarios & Testing *(mandatory)*

### User Story 1: a research undertaking runs on its own lifecycle (Priority: P1)

A researcher runs the Crossroads `architectural-research` Mission Type with the `research-inquiry` lifecycle on a real question, one Work Package per line of inquiry:
- Each line starts `proposed` and moves to `investigating`, then `challenged`.
- It goes back to `investigating` when the challenge asks for more evidence (`more_evidence`).
- It ends `accepted` or `rejected` once an opposed review is recorded.
- The `challenge-findings` step returns to `investigate` while any line is still `proposed` or `investigating`, and moves on to `publish-findings` once every line is terminal.
- The undertaking concludes.

**Why this priority**: this is the commission's demonstration and Departure (2b)'s failing journey. Without it nothing is definition-driven.

**Independent Test**: run the journey on a released build, with the definition supplied (standalone) and through Charter. Every move is the authored one, the record shows the authored states, and the undertaking concludes with its authored outcomes. The test interrupts the run, resumes it from a fresh clone, and gets the same standing.

**Acceptance Scenarios**:

1. **Given** a Mission created from the definition, **When** its Work Packages are created, **Then** each stands in `proposed`, not `planned`.
2. **Given** a line in `investigating` with no cited evidence, **When** it is moved to `challenged`, **Then** the move is refused because guard `evidence-cited` fails, and nothing is recorded.
3. **Given** a line in `challenged`, **When** the reviewer asks for more evidence, **Then** it moves back to `investigating`, and the step follows `more_evidence` back to `investigate`.
4. **Given** a line in `challenged` whose challenge was performed by the same actor that investigated it, **When** it is moved to `accepted`, **Then** the move is refused because guard `opposed-review-recorded` fails.
5. **Given** every line `accepted` or `rejected`, **When** the step is left, **Then** the authored `sufficient` transition is taken, and acceptance reports each line's terminal state and outcome as authored.
6. **Given** an interruption mid-journey, **When** the run continues from a fresh clone, **Then** the standing of every line and the current step are reconstructed from the committed record and the recorded definition, and no step is re-issued.

### User Story 2: ordinary software development keeps working, now as an authored lifecycle (Priority: P1)

A developer runs `software-dev`. Its lifecycle is Open Packs' foundation `work-package` lifecycle, referenced by the Mission Type, and Core no longer carries it in code. Implement, review, rework, approval, consolidation and acceptance behave as they do today. Consolidation's integrity guarantees hold:
- the approved claim is bounded by reviewed content;
- unrelated work is preserved;
- an approval's scope is respected.

**Why this priority**: removing Core's fixed machine must not break the product's main journey.

**Independent Test**: the existing software-dev journeys (single_branch and lanes_with_coord) pass from the authored lifecycle with the fixed matrix removed. The test also confirms that a definition with a deliberately changed edge changes Core's behaviour accordingly, which proves the matrix is really read from the definition.

**Acceptance Scenarios**:

1. **Given** software-dev referencing the foundation lifecycle, **When** a WP is implemented, reviewed and approved, **Then** each move is checked against the authored edge and its guards, and consolidation lands it.
2. **Given** a commit to a lane after its approval, **When** consolidation runs, **Then** it is refused as today (`LANE_MOVED_AFTER_APPROVAL` or its successor). The refusal is decided from the recorded approval decision and its reviewed content, not from the lane name `approved`.
3. **Given** a definition whose lifecycle omits an edge Core used to allow, **When** that move is attempted, **Then** it is refused by name.

### User Story 3: an undertaking without work packages concludes on its own terms (Priority: P2)

An author runs a literary undertaking that declares no work-package lifecycle. It runs its steps by authored transitions, lands and is accepted without any Work Package, and nothing asks for `approved` or `done`.

**Why this priority**: #8500's route must stay and must be decided by what the definition declares, not by the absence of files.

**Independent Test**: run a non-WP definition end to end. It lands without lanes or WP files, and acceptance judges its declared requirements only.

**Acceptance Scenarios**:

1. **Given** a definition with no `work_package_lifecycle`, **When** the Mission runs, **Then** no Work Package can be created, and the non-WP landing route is chosen because the definition declares no lifecycle.
2. **Given** such a Mission in flight from before this change (#8501, ruling B), **When** it continues, **Then** it keeps its route.

### User Story 4: what Core cannot run is refused by name (Priority: P2)

A pack author supplies a definition with something Core does not execute, for example an `asset:` guard or an unknown builtin guard. Core refuses it at create, naming the field and the reason, and runs nothing partially.

**Independent Test**: each planted fixture is refused with its code, and no Mission is created.

### Edge Cases

- A Mission created before this change, recorded with no lifecycle, runs under the incumbent lifecycle as it was recorded then. History is not rewritten. An undertaking does not move to another lifecycle without an authorised decision.
- A definition change after creation does not change a running Mission (it runs from its recorded copy, Afterimage Q4).
- A guard that cannot evaluate follows its authored `onIndeterminate`. When none is authored, the move is refused.
- A step's `completes_when` holds while the Mission has no Work Package (ADR-0089 ruling 6).
- Two Mission-level transitions on one event are chosen between by their guards. If more than one passes, or none does, the step is not left and the refusal says why.
- Rework within an existing contribution and abandonment followed by a new contribution stay distinguishable without lane names.
- An authored lifecycle without a review step: consolidation imposes no review.
- Artifacts resolved under `kitty-specs/<m>/` rather than the repository root (Departure (2b) item 5).

## Requirements *(mandatory)*

### Functional Requirements

| ID | Requirement | Status | Delivery | No-op passable? |
|----|-------------|--------|----------|-----------------|
| FR-001 | Core accepts and records, in the Mission's recorded definition, the work-package lifecycle as Charter serves it or as a standalone definition supplies it: initial state, states, terminal flags, outcomes, transitions with events and guards, added guards. It also records the steps' moves and completion conditions, and guarded Mission-level transitions. The by-name refusal #8524 introduces is removed deliberately. | Proposed | [build] | no |
| FR-002 | Core refuses at create, by name, any part of a definition it cannot execute (an `asset:` guard, an unknown builtin guard, an unsupported field), and creates nothing. | Proposed | [build] | no |
| FR-003 | A Work Package's permitted moves are the recorded lifecycle's edges whose guards pass. It starts in the authored initial state. Core holds no fixed lane matrix. | Proposed | [build] | no |
| FR-004 | Core evaluates the builtin guards a definition names, on Work Package edges and on Mission-level transitions, with authored `config` and `onIndeterminate`. Evidence a guard needs (for example of approval or independent review) is supplied through the execution context, and guards record no side effects. | Proposed | [build] | no |
| FR-005 | Which steps operate on Work Packages, and when a step may be left, come from the steps' declared moves and completion conditions, never from a step id such as `implement` or `review`. | Proposed | [build] | no |
| FR-006 | The Mission-level transition taken, with the event and the guard outcomes, is recorded in the committed progression record (#8497). | Proposed | [build] | no |
| FR-007 | Acceptance judges the undertaking's declared requirements, completion conditions and terminal states. It reports terminal progression, outcome, fulfilment and acceptance separately, and never requires `approved` or `done` unless the definition declares them. | Proposed | [build] | no |
| FR-008 | Consolidation's integrity guarantees (approved claim bounded by reviewed content, preservation of unrelated work, the scope of an approval) are decided from operational provenance: recorded decisions, reviewed content, execution baselines and contribution boundaries. They don't depend on state or step names. Where an essential fact cannot be recorded today, the specific deficiency is identified and the smallest remedy proposed in the right component. | Proposed | [build] | no |
| FR-009 | The choice between the work-package and non-WP routes (landing, acceptance) comes from whether the definition declares a work-package lifecycle, not from the presence of `tasks/WP*.md` or `lanes.json`. | Proposed | [build] | no |
| FR-010 | A Work Package's history records authored state names with a reference to the definition it was made under, and is reconstructed from a fresh clone. | Proposed (depends on spec-kitty-events 13.0.0, #377, in progress) | [build] | no |
| FR-011 | Open Packs' `software-dev` (and `plan`/`research` where they use Work Packages) references the foundation `work-package` lifecycle and declares moves and completion conditions. It is released before Core stops carrying the fixed machine. | Proposed | [build] | no |
| FR-012 | Displaced mechanisms are removed, not hidden behind compatibility layers: the fixed lane matrix, step-name-dependent selection, hard-coded completion predicates, incumbent-lane operational reporting, and assurance tests that only preserve incumbent representations. Legitimate consumer guarantees are preserved. | Proposed | [build] | no |
| FR-013 | The other Departure findings are triaged by consumer impact. At least the path-convention assumption that blocks research acceptance and the misleading governance-absence responses are fixed or filed. | Proposed | [build] | no |

### Non-Functional Requirements

| ID | Requirement | Status |
|----|-------------|--------|
| NFR-001 | The demonstrations run on a released build, with no manual event appends, lane translation or bypassed obligations: research-inquiry (US1), software-dev (US2) and a non-WP literary undertaking (US3). | Proposed |
| NFR-002 | Every refusal names its code and the field, edge or guard concerned. 100% of planted unsupported-definition fixtures are refused with nothing written. | Proposed |
| NFR-003 | Each slice lands on main as an independently useful PR. No integration branch lives longer than one slice. | Proposed |
| NFR-004 | Existing Missions created before this change keep running: an in-flight software-dev Mission completes, consolidates and is accepted unchanged. | Proposed |

### Constraints

| ID | Constraint | Status |
|----|------------|--------|
| C-001 | Lands after #8524 (draft #8529). FR-001 removes #8524's refusal deliberately. | Fixed |
| C-002 | Events stays at 12 until spec-kitty-events 13.0.0 (#377, commissioned by the Operator 24 Dec 2026) is released on GitHub and the Operator confirms the bump. No lane-mapping adapter or competing ledger. The Events service is consumed through its intended client per C-009. | Fixed |
| C-003 | Operator's architectural ruling, 24 Dec 2026: no special lifecycle fields that identify approval or window-opening transitions, and no inferring them from guards. It distinguishes methodological obligations (Charter definitions and guards), operational provenance (independent of state and step names) and execution integrity (Core). Guard evidence comes through the execution context, and guards record no side effects. Rework stays distinct from abandonment without lane vocabulary. No review methodology is imposed where none is declared. | Fixed |
| C-004 | Charter's contract is not extended to accommodate incumbent consolidation machinery. Genuine Charter questions go to the Lab through the Root Dispatcher. | Fixed |
| C-005 | Keep #8497's progression record and merge driver, #8500's non-WP acceptance and landing, and #8501's in-flight continuation (ruling B). | Fixed |
| C-006 | Merge and release authority stays with the Operator. Slices land through the Core lander. | Fixed |
| C-007 | Working assumptions until the Lab rules: Work Packages are created executor-side by Core's WP-creation command, usable in any step. Decision of 24 Dec 2026 (Operator: "Accept"): Core runs `asset:` guards under guard/1 (Charter ADR-0054 d.4 and d.7), from explicitly trusted packs only, with a timeout, failing closed; builtins are Core's checks and implemented as Core defines them (ADR-0054 d.6). This replaces the earlier refusal of `asset:` guards. | Fixed |
| C-008 | Operator's ruling, 24 Dec 2026, on consolidation and lifecycle progression: Core does not unconditionally move a consolidated Work Package to `done` or look for an equivalent terminal state. A successful consolidation is an attributable operational fact about the content incorporated. Where the authored lifecycle declares a transition in response to that occurrence, Core evaluates and executes it according to the definition and its guards; otherwise consolidation doesn't advance the lifecycle. Successful consolidation and successful lifecycle progression stay distinct, and when the first succeeds but the second can't proceed, the record shows both outcomes. | Fixed |
| C-009 | Operator's ruling, 24 Dec 2026, on Events integration: investigate and attempt consumption of the existing Events service through its intended client now. Exercise real recording and retrieval of contribution boundaries, admission decisions, consolidation outcomes and lifecycle progression wherever the existing contract supports them. Coordinate genuine contract deficiencies with the Events owner. Prefer coherent integration over further Core-owned event semantics or provenance machinery. No wholesale Events rewrite, competing ledger or compatibility layer. Where the existing client can't support the journey, demonstrate the deficiency and return it for architectural disposition. | Fixed |
| C-010 | Operator, 24 Dec 2026 (E-1): landing is the action of the lifecycle transition. The authored `approved -> done` edge names `land` as its transition action, and Core performs the landing as that action, under the edge's guards. Core raises no reserved event. Charter rc.10 transitions carry no action (ADR-0050 d.15–16, accepted but not built), so this waits on Charter; it is returned to the Lab as a contract gap. | Fixed |
| C-011 | Operator, 24 Dec 2026 (E-2, "the edge's guards"): an admit counts only when the authored guards on its move passed. With no guard authored, an admit with basis "none" stands. | Fixed |
| C-012 | Operator, 24 Dec 2026 (E-3, "not yet"): no `override` fact in Events 13.0.0; `--force` behaves as today. | Fixed |
| C-013 | Operator, 24 Dec 2026 (Q-L, "Record by migration"). The upgrade writes the foundation lifecycle into the record of each Mission recorded before this change, once, as an authorised amendment with provenance. The user supplies the Open Packs definition, or Charter supplies it in a governed project. Without it, `upgrade` refuses and names exactly what to supply: the pack, the release and the command. Afterwards one rule applies everywhere, and Core keeps no frozen copy of the incumbent lane rules. | Fixed |
| C-014 | Operator, 24 Dec 2026 (Q-P, "Umbrella + slices"): this Mission is the umbrella and carries the spec, plan and research, landed as a planning PR. Each slice runs as its own Mission citing these requirements, with its own review, consolidation and PR. | Fixed |

### Key Entities

- **Recorded definition:** the Mission's copy of its Mission Type, with lifecycle, guards, moves and completion conditions, and a fingerprint.
- **Work Package standing:** its current authored state, derived from the record and interpreted under the recorded definition.
- **Progression record:** committed facts of step transitions taken (#8497).
- **Operational provenance:** approval decisions with the reviewed content they cover, execution baselines (work windows) and contribution boundaries.

## Success Criteria *(mandatory)*

| ID | Criterion | Delivery | No-op passable? |
|----|-----------|----------|-----------------|
| SC-001 | The Departure (2b) research undertaking concludes on its own terms: every line ends `accepted` or `rejected` through authored moves, at least one back-edge is taken, and the record shows only authored state names. | [build] | no |
| SC-002 | No Core source file contains a fixed work-package lane matrix, or selects behaviour by a step id. | [build] | no |
| SC-003 | Software-dev and non-WP journeys pass unchanged, including the consolidation refusals that protect reviewed content. | [ratchet] | yes (paired with SC-001's positive control) |
| SC-004 | A fresh clone reconstructs the same standing for each journey. | [build] | no |

## Assumptions

- Charter contract 0.2.0-rc.10 (already pinned) serves everything FR-001 needs.
- The Crossroads specimen's guards `evidence-cited` and `opposed-review-recorded` can be specified as builtins with semantics Core implements. If their semantics aren't written anywhere, that becomes a question for the Lab.
- The research-inquiry demonstration (SC-001, FR-010) completes only once spec-kitty-events 13.0.0 (#377) is released and Core is bumped to it.

## Dependencies

- #8529 (lands first).
- spec-kitty-events 13.0.0 (#377, filed and commissioned 24 Dec 2026; implemented in a separate Cloud Kitty session).
- An Open Packs release carrying FR-011.
- The Lab's answers on G-B and G-D.
