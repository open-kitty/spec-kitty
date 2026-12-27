---
title: Managing the Issue Tracker
description: 'Conventions for the Spec Kitty issue tracker: sub-issue parenting, dependencies, triage, functional milestones, and the label taxonomy.'
doc_status: active
kind: How-To
updated: '2026-12-27T00:00:00Z'
audience:
- profile: internal/maintainer
  guidance_text: Written for the Maintainer reader.
related:
- development/contributing
- guides/how-to/missions/keep-main-clean
- development/how-to/pr-landing
- development/reference/red-main-and-release-readiness
- adr/3.x/2026-07-17-1-red-main-is-honest-ci-is-release-authority
---

# Managing the Issue Tracker

This guide describes how Spec Kitty structures its GitHub issue tracker so the
work graph stays honest, machine-navigable, and free of the drift that
hand-maintained checklists cause. It is aimed at maintainers and agents doing
tracker hygiene — parenting issues, wiring dependencies, and pruning stale
rollups.

The rules exist because a misleading work graph is expensive: a real defect
parented under a release rollup is hidden when that rollup is closed, and a
dependency captured only as prose is invisible to every tool that reads the
tracker.

## Functional epics versus meta-trackers

The tracker has two distinct kinds of parent issue. Telling them apart is the
first decision in any hygiene pass.

- A **functional epic** is a real domain or slice of work. It owns
  **native GitHub sub-issue children** and has a body that describes the work
  (see [Epic bodies](#epic-bodies-describe-work-not-children)).
- A **meta-tracker** is a convenience rollup — a release go/no-go list, a
  stabilization checklist, or a dashboard view. Its body is a checklist that
  *references* issues owned elsewhere, and it has **no native children of its own**.

**Parents are native sub-issues only**, in the Core, Charter and Open Packs trackers
(Op record `01MACX3X`). The `epic` and `meta-tracker` labels are legacy:
do not apply them to new issues, and do not rely on them to find a parent. Older
issues still carry them until they are reworked.

The Op records cited for these conventions (`01MACX3X`, `01MAD0F9`, `01MAD180`,
`01MAD4YE`) are kept under
[`kitty-ops/` on the triage records branch](https://github.com/open-kitty/spec-kitty/tree/80b4a84e58a749afcdf3077cfa1693602d0b675c/kitty-ops).

**The distinguishing test is native children, not the title.** An issue titled
`Umbrella: …` that owns native sub-issues is a functional epic; an issue that
holds only a body checklist of items homed under other epics is a
meta-tracker. Judge by the sub-issue graph, never by the name.

Parent functional issues under functional epics only. Never parent a real
work item under a meta-tracker. A triaged issue gets a parent only when a functional
epic exists for it, and a child need not share its parent's milestone.

## Parent and child are native sub-issue links

Express the parent/child relationship as a **native GitHub sub-issue link**, not
as a `## Children` checklist in the parent's body. Body checklists duplicate the
relationship and silently drift out of sync.

Use the REST endpoints: agent sessions cannot call GraphQL. `sub_issue_id` is the
child's numeric **database** id (`.id`), not its issue number.

```bash
CID=$(gh api repos/OWNER/REPO/issues/<CHILD> --jq .id)
gh api -X POST repos/OWNER/REPO/issues/<PARENT>/sub_issues -F sub_issue_id="$CID"
```

List a parent's children with `gh api repos/OWNER/REPO/issues/<PARENT>/sub_issues`.

**Single-parent constraint.** GitHub allows an issue only one parent; a second
link attempt returns HTTP 422. To **reparent**, remove the old link first, then
add the new one:

```bash
gh api -X DELETE repos/OWNER/REPO/issues/<OLD_PARENT>/sub_issue -F sub_issue_id="$CID"
gh api -X POST repos/OWNER/REPO/issues/<NEW_PARENT>/sub_issues -F sub_issue_id="$CID"
```

## Execution order is blocked_by, not prose

Encode sequencing as native `blocks` / `blocked_by` dependencies **between
children**, not as a `#A → #B → #C` sequence in the epic body. An epic body
should carry no ordering prose that a tool cannot read.

```bash
# issue_id is the BLOCKING issue's numeric database id
gh api --method POST repos/OWNER/REPO/issues/<BLOCKED>/dependencies/blocked_by -F issue_id=<BLOCKER_DB_ID>
```

For a strangler sequence of children, wire each step `blocked_by` its
predecessor so the ready-to-start item is always unambiguous.

### Each relationship says one true thing

- **`blocked_by`** records a genuine dependency: this issue cannot proceed until that
  one lands. When the blocker is a pull request, a release or something outside the
  trackers, use `status:blocked` and a `**Depends on:**` line at the top of the body.
- **A sub-issue** records genuine decomposition: the child is part of the parent's work.
  An issue is not a sub-issue merely because another issue makes it obsolete.
- **Supersession** is recorded with references and closure evidence: the superseding
  issue links the superseded one, and the superseded one is closed with a comment that
  names what replaced it. An issue that will be superseded once another lands carries
  a `**Supersede when:**` line naming it, until then.
- **A claim** on in-flight work is the assignee, or a comment when the owner is an agent
  session or an Op. There is no claim label. Pending (#8604): Open Packs still has
  `status:claimed` until its labels are next updated; do not apply it.

## Epic bodies describe work, not children

An epic body is a functional description, not a child enumeration. Every epic
body must convey:

- **Why** — the problem or motivation.
- **For whom** — which users or roles benefit.
- **Intended effect** — the outcome once the epic is done.

Preserve substantive rationale; drop mechanical checklists (the sub-issue graph
already records the children).

## Meta-tracker lifecycle

- Do not create new meta-trackers; for release timing use the tools in
  [Milestones are functional](#milestones-are-functional). An existing one keeps its legacy label.
- Its body checklist is by design. Do **not** audit a meta-tracker for
  "no in-body children" and do **not** native-link its checklist entries — the
  real issues live under their own epics.
- **Close a meta-tracker once it holds zero native sub-issues.** Its purpose is
  spent when the work it references is tracked under proper epics. Close it with
  an audit comment, and explicitly note any residual free-text checklist items
  so nothing silently vanishes.

## Filing children from an epic

When you decompose an epic into issues:

- **Match the epic's own stated breakdown** — file exactly the slices the body
  names, in the order it names them. Do not invent scope the epic did not
  specify; flag anything too vague to file cleanly instead of guessing.
- **Ground each slice in the real code first.** If a named slice already shipped,
  record that with evidence rather than filing a phantom "to-do" ticket that
  misrepresents completed work as pending.

## File an issue in the repository that owns the concern

Four concerns do not live in this repository. File an issue about any of them
in the repository that owns it, not here:

| Concern | Repository |
| --- | --- |
| Doctrine content: directives, tactics, styleguides, toolguides, procedures, paradigms, agent profiles as content, mission-step prompts and templates, pack manifests and DRG fragments | `open-kitty/open-packs` |
| The charter service: pack registration and composition, the DRG model and its relations, artifact kinds and schemas, profile resolution and the mission-type API | `open-kitty/spec-kitty-charter` |
| The events domain: the envelope and payload schemas, the `spec_kitty_events` reducers and conformance fixtures, the `mission-status` and `mission-write` contracts and the Java read and write services | `open-kitty/spec-kitty-events` |
| The documentation toolkit: the doc-kitty Astro/Starlight integration, its themes, diagrams, validators, generated reference and agent surfaces | `open-kitty/doc-kitty` |

File it here when the change lands in this repository. That covers the CLI and
runtime, migrations, `charter.activation`, the in-core Python charter code until it is
retired, and how core consumes the other three: the pins, `make sync-packs`, the
`charter.offering.api` seam, the event emitters and the conformance checks.

The intended architecture and the research behind it live in `open-kitty/wayfinder`;
file those there too.

When a concern has a half in each, file each half where it lands and link the two.
A bug users hit today in core's Python stays here, even when the owning repository
will later replace that code. A new capability for the charter service, or a change
to pack content, goes to the owning repository from the start.

A triage pass that finds a misfiled issue applies the same rule. If the issue can be
moved, recreate it in the owning repository with a `Moved from open-kitty/spec-kitty#N`
header, its full body and a summary of its comments. Then close the original as
`not_planned` with a link forward. (Recreate because GitHub's native transfer is
GraphQL-only, which agent sessions cannot use.) While a
move is pending, mark the issue with the `home:*` label of its right home
(`home:core`, `home:charter`, `home:open-packs`, `home:events`, `home:wayfinder` or `home:doc-kitty`),
and remove the label once it has moved. `home:core` means the right home is
`open-kitty/spec-kitty`; this tracker carries it too. If only half of it belongs elsewhere, split it: open
the other half there, and put a "Scope narrowed" note at the top of the original. The
operator ruled this on 2026-11-12, after the scope-migration sweep of the open core
issues (Op records `01M776T1`, `01M77BZ3`).

## Triaging issues: type, severity, and release-blocking bugs

Every open issue carries two orthogonal classifications a triage pass must get
right: **what kind of thing it is** (native type) and **how urgent it is**
(priority). They are set independently and mean different things. A third,
independent axis — **which code domain it lives in** — is carried by the
`domain:*` labels; assign it from
[Domain labels](#domain-labels--which-code-domain-the-work-routes-to) rather
than guessing a surface, since that section keys each label to the enforced
Modularity SSOT.

### Native type is the kind carrier

Set the GitHub **native issue type** — `Task`, `Bug`, or `Feature` (the tokens
are case-sensitive: `gh api -X PATCH repos/OWNER/REPO/issues/<N> -f type=Bug`). `Feature` here is GitHub's
native issue-type name, not Spec Kitty terminology; the domain object is always
a Mission. The type is the *sole* kind
carrier; the old `bug` label was retired repo-wide and must not be reintroduced.
A capability request wearing a bug title is a `Feature` (retype it, don't leave
it as a `Bug`). The `enhancement` label and the whole `type:*` label family are
retired for the same reason; the issue templates set the native type directly.

Choose the type by what the issue asks for:

- **`Bug`**: the product is wrong against a stated contract (its documentation, an ADR,
  a spec, or behaviour it has promised). In Wayfinder, a deviation from approved
  architecture is a `Task`; see its governance page.
- **`Feature`**: a new capability.
- **`Task`**: any other work. A pending decision is a `Task` with `triage:needs-decision`.

An epic that only groups defects or tasks is not a `Feature` merely because it is a
parent; type it by what it delivers. When you replace a kind label, set the type first,
then remove the label, so the issue never has neither.

### Priority, and what makes a P0

Priority is a label (`priority:P0` … `priority:P3`). **`priority:P0` on a `Bug`
means a release-blocking defect** — and, per
[ADR 2026-07-17-1](../../adr/3.x/2026-07-17-1-red-main-is-honest-ci-is-release-authority.md),
that has teeth: **an open P0 bug is expected to red mainline**, mainline CI is the
authoritative release gate, and **red CI means no release**.

Because a P0 bug halts the release train, calibrate it deliberately. A bug is P0
if it trips any of:

- **Data/state corruption or loss** — overwrites recorded results, poisons/drops
  events, wrong-authority or split-brain committed writes.
- **Silent wrong result / false success** — a command reports success but skips or
  loses work (especially damning under the honesty ADR).
- **Core workflow broken with no workaround** — cannot implement / review / merge /
  accept / commit a mission; a deadlock or hang with no escape hatch.
- **Blocks release** directly, or a **security** exposure (credentials/secrets).

**The escalation test — irreversibility × silence × false-success.** The four
triggers above share one shape: a defect is P0 when it can **destroy or lie
without telling the operator**. Weigh three aggravating axes — is the damage
*irreversible* (data/state loss, wedged mission with no escape), does it happen
*silently* (no error surfaced), and does the tool *claim success anyway* (exit 0,
"done", a fabricated record). A fault that scores on these axes is P0 even when it
feels borderline; a fault that is bounded, loud, and recoverable is not.

Downgrade below P0 when a clear workaround exists, the fault is edge-case-only,
cosmetic/UX, confined to a dev-assist command, or the exposure is bounded and
sophistication-gated (a narrow race window, an attack needing privileged local
position). **Do not inflate P0** — crying wolf devalues the red-mainline signal.
But **do not under-call** a genuine corruption, hang, or false-success:
**when a real destructive/silent/false-success defect is borderline, escalate.
Red main is the safety net, not the failure** (ADR 2026-07-17-1) — an honestly
red mainline on a genuine P0 is the system working, not breaking. Escalation to
P0 is an operator decision.

**The operator-betrayal class is the archetypal P0.** The most damning defects
this project ships are the ones where *Spec Kitty fights its own operator* — the
tool reports success while skipping, losing, or fabricating work: a `--fix` that
exits 0 repairing nothing, a `merge` that prints "cleaned up" while every delete
was refused, a `close` that commits a fabricated completion record, an `init`
that silently deletes user-authored missions, a `finalize` that wedges the
mission with no escape. These are almost always surfaced by *running Spec Kitty on
Spec Kitty* (label them `catfooding`), and under the honesty ADR they are
release-blocking by default: a tool the operator cannot trust to tell the truth
about its own actions is not shippable. Treat operator-betrayal defects as P0
unless a concrete argument downgrades them.

Priority on a **non-bug** means something else: a `priority:P0` `Feature`/`Task`
is the priority of *planned work*, not a release-blocking defect — it does not
imply a red mainline.

### A P0 bug should carry a failing reproduction test

Per the ADR, when you file or accept a P0 bug, land an **issue-pinned red-first
reproduction test** so CI honestly reflects the blocker instead of only asserting it.
Mark it `@pytest.mark.p0_repro(issue=N)`, reproduce the defect through the
pre-existing entry point, and say in the docstring that it is an intentional red-first P0
reproduction. It must fail because of the product defect, not because of a test error: a
false red corrupts the signal it exists to give.

`p0_repro` tests run **only** in the nightly `p0-repro` lane. They never run in a PR's CI,
so PRs land on green while the nightly, and therefore the release, stays blocked until the
fix lands. The fix PR removes the marker. Do **not** use `regression` (per-PR guards for
bugs that are already fixed) or `quarantine` (built never to run) for an open P0.
Expensive QA and manual testing wait for green, and maintainers prioritize red recovery.
See the [red-main policy](../reference/red-main-and-release-readiness.md#where-the-reproduction-runs-the-nightly-p0-repro-lane).

### What "good first issue" means here

`good first issue` is **not** a difficulty or seniority signal — this project's
contributor base is senior by default. It marks a **good entry point into the
codebase**: a self-contained issue that teaches a subsystem while carrying **low
customer and blast-radius impact**, so someone new to the repo can land it
without first absorbing deep cross-cutting context.

Reach for it when an issue is well-scoped, has a clear deliverable, and touches a
peripheral or tooling surface rather than a load-bearing one. One guardrail: if a
`good first issue` could still alter a **blocking or shared gate** (or otherwise
carry real blast radius despite being a good entry point), require maintainer
concurrence on the chosen approach **before** implementation — normal PR review
then covers the rest.

### Running a triage pass over a batch of issues

A maintainer pass over a batch of open issues (by default those created in the last
7 days) is run by the `issue-triage-pass` procedure, which the `issue-triage` pack skill
starts. The orchestrator fixes the work list and the code baseline, dispatches triage
subagents that load the `planner-priti` profile, re-checks every issue before each write,
and puts the flagged items to the operator. The rules above are what each subagent
applies. These points are easy to miss:

- **Never set `priority:P0` in a pass.** Name the criterion the issue meets and flag
  it; escalation is the operator's decision.
- **Leave `status:*` alone, with one exception.** They are workflow state set by a
  person (see [Issue workflow-state labels](#issue-workflow-state-labels)). The exception is
  `status:triage`: once an issue's triage decisions are applied, remove it. Triage alone
  adds no other status label in its place (`triage:*` sub-labels stay). A flagged issue keeps
  `status:triage` until the operator's ruling is applied. Report any other status label
  that looks stale.
- **Check liveness against the canonical remote.** Judge "still exists" or "already
  shipped" against `main` of `open-kitty/spec-kitty`, fetched now, not a fork's
  `origin/main`, which can lag far behind. While a large removal PR is open, also
  check its branch: an issue whose surface that PR removes is closed through the PR
  (`closes #N` in its body, with the operator's confirmation), not ahead of it.
- **Give every issue a functional milestone.** Propose the one whose "Done when"
  the issue serves (see [Milestones are functional](#milestones-are-functional)), and
  flag it when the fit is unclear. An issue that fits none is either a close candidate
  or evidence that a milestone is missing; put it to the operator.
- **For a large batch, assess read-only and apply centrally.** Subagents write their
  verdicts to files; the orchestrator re-checks each issue and applies the writes after
  the operator confirms closes, transfers, body edits and P0 escalations.

## Milestones are functional

A milestone names a **capability or outcome**, defined by what is true when it
closes ("Done when …"), never by a release number (Op records `01MAD0F9`, `01MAD180`). The
version in an M1 or M2 title names the release that the outcome qualifies.
**Give every open issue exactly one milestone.** The triage pass assigns one to
auto-filed issues, such as nightly-red issues, which arrive without one. An issue that
fits none is a close candidate or shows that a milestone is missing. Each milestone's
description on GitHub carries its full "Done when".

| Milestone | Done when (short) |
| --- | --- |
| M1 Core consumes governance (4.0.0rc10) | Core consumes governance through the Charter client, including declared requirement kinds, and transitional limitations are recorded |
| M2 Governed Charter integration qualified (4.0.0) | Core passes the governed Charter integration qualification and no open P0 Bug remains |
| M3 Missions land honestly | A Mission lands and records its landing on every supported topology, target and clone arrangement with spec-kitty commands alone |
| M4 Review and approval say what happened | Approvals, review independence, guards and attestations record the review actually performed, with an unforced route for every legitimate case |
| M5 Upgrade and project identity | Every project state is identified and has a supported upgrade or salvage route |
| M6 Release and distribution integrity | Release artefacts, tags, checksums and install routes are reproducible, verifiable and cannot resolve foreign packages |
| M7 Successor architecture | Keystone D8 definition-driven execution and Events-service integration; not a 4.0.0 gate |
| M8 CI and verification tell the truth | Every gate and lane runs what it claims, every red is escalated, routing has no holes, and every test can fail when the product breaks |
| M9 Agent harnesses and skills | Each supported harness installs, renders and runs the Mission loop with no writes outside the project, and deprecated harnesses are marked |
| M10 Cross-platform parity | Windows and macOS keep the guarantees Linux has |
| M11 Operator experience and authoring | Messages, remedies, help, docs and authoring steps lead to the next correct action |
| M12 Maintainable core | Structural liabilities are assessed and either retired, remediated or explicitly accepted; retained constraints and verification protect identifiable, relevant guarantees without obstructing legitimate evolution |
| M13 Responsive CLI | Startup imports only what the invoked command needs, `next` reads and reduces the event log once per invocation, and `summary`, `doctor` and `status` scale linearly with Mission count, proven by a benchmark with a threshold |

M1 and M2 are release-qualification milestones: they hold only the issues their "Done
when" names. A P0 `Bug` keeps its functional milestone; do not move it to M2 for being
P0. Otherwise, when two milestones fit, choose the most specific functional milestone.

**Reading M12** (Op record `01MAD4YE`). Challenge whether a mechanism is
needed before improving it; retiring an unnecessary ratchet is a valid outcome. Delete
unnecessary code before improving its coverage, typing or internal structure. Preserve the
legitimate guarantee, not necessarily its incumbent implementation, and add no replacement
enforcement machinery by default. Issue counts and ratchet values can inform the assessment
but are not completion criteria. An issue's presence in M12 is no commitment to implement
the solution it originally proposed.

**Release timing is not a milestone.** Which issues must close before a given
release, and when it ships, is planned in GitHub Projects or on the docsite's
planning pages. A milestone says what an issue is for, not when it ships.

The release-numbered and non-delivery milestones (`4.0.0 release scope`,
`CLI 4.x stable`, `4.x Work`, `5.0 successor architecture`, `Infra & Enablers`,
`Backlog`, `Live Work NOW (post-launch)`, `Operations hardening`, `2.1 release`,
`0.15.0 - 1.x Quality Bugfixes`) and every 3.x milestone are closed. Do not reopen or
reuse them; an issue whose text points at one needs re-homing to a functional
milestone.

### Milestones in the other trackers

The same conventions hold in every tracker: a milestone names an outcome and carries a
"Done when" description, and no milestone is release-based. Milestone identifiers (such
as Core's `M1` … `M13`) are optional per repository; a repository that uses them uses them
on every milestone. Charter keeps its own milestone model. Wayfinder has no mandatory
milestones. Each tracker proposes and maintains its own milestones.

## Label taxonomy

Six trackers share one label vocabulary: Core (`open-kitty/spec-kitty`), Charter
(`spec-kitty-charter`), Open Packs (`open-packs`), Events (`spec-kitty-events`),
Wayfinder (`wayfinder`) and Doc Kitty (`doc-kitty`). The Operator ruled the first five on
22 December 2026 (recorded on
[#8404](https://github.com/open-kitty/spec-kitty/pull/8404#issuecomment-7958630500)) and
added Doc Kitty on 27 December 2026 (Op record `01MAVP8S`). This guide is the one
definition of the shared set. The other trackers' docs point here and describe only their
own labels. No manifest or sync mechanism copies the set between repositories.

**The shared set**, with the same name and meaning in every tracker; colour and description
are aligned as each tracker's labels are next updated (#8604):

- the native type (`Bug` / `Feature` / `Task`);
- `priority:P0` … `priority:P3`;
- `status:triage`, `status:ready`, `status:blocked`, `status:deferred`;
- the `triage:*` labels (Wayfinder omits `triage:repro-needed` and
  `triage:needs-investigation`, which concern code defects);
- `home:core`, `home:charter`, `home:open-packs`, `home:events`, `home:wayfinder`,
  `home:doc-kitty`;
- `follow-up`, `duplicate` (Wayfinder closes duplicates with the native close reason
  only), `pr:pause-ci` and `pr:p0-repro` where CI reads them, and optionally
  `good first issue`, `feedback-welcome` and `design-spike`.

**Priority.** Every open issue carries exactly one priority in the delivery trackers
(Core, Charter, Open Packs, Events, Doc Kitty). In Wayfinder a priority reflects
architectural triage; Wayfinder's governance page qualifies only P0, since Wayfinder
releases nothing.

**Each tracker's own families** are its routing and automation labels: Core's `domain:*`,
`from:*` (Core-only), `legacy:*`, concern and classification labels below; Charter's
`domain:*` and `slice:*`; Open Packs' `domain:*` and the `charter:*` labels its CI reads;
Events' `squad:*` and `status:frozen-event-horizon`; Wayfinder's `area:*`, `impact:*` and
`needs:*`; Doc Kitty's `domain:*`; and the labels a tracker's own workflows read. A
`domain:*` value means a routing family of that repository only. Retired process
labels are deleted, including from closed issues. A `legacy:*` label survives only for a
retired code area, as context for its closed issues. Pending (#8604): Open Packs still has
the retired `status:claimed`, `help wanted`, `invalid` and `wontfix`, and the legacy
`epic`, until its labels are next updated; apply none of them to new issues.

The rest of this guide states Core's convention for each label (Op record `01MACX3X`).

Two orthogonal axes carry the load and are documented above: the **native type**
(`Bug` / `Feature` / `Task` — the sole kind carrier) and **priority**
(`priority:P0`…`priority:P3`). Labels never encode kind. The `bug` and
`enhancement` labels and the whole **`type:*` label family** (`type:bug` /
`type:feature` / `type:chore` / `type:fix` / `type:finding` / `type:flake` /
`type:thesis`) duplicated the native issue type as a parallel, drift-prone kind
carrier and are **retired**: the native GitHub type is the single canonical
authority for kind. These labels are deleted. If one reappears, strip it and set the
native issue type. Mark a pending decision with `triage:needs-decision`, not a
`type:*` label (see
[Triage-state labels](#triage-state-labels--transient-hygiene-state-not-classification)).
Beyond type and
priority, labels fall into the families below. Apply as many as genuinely apply; a `catfooding` `reliability` `Bug` at
`priority:P2` is a normal, well-triaged issue.

### Classification labels — what *kind of work* it is

These describe the nature of the work independently of the subsystem. They are
orthogonal to native type (a `catfooding` issue is still a Bug, Feature, or Task).

- `catfooding` — **Doctrine Catfooding**: dogfooding Spec Kitty's own
  quality/doctrine practices. Applied to defects and frictions surfaced by
  *running Spec Kitty on Spec Kitty* — a live mission session that exercises the
  specify → plan → tasks → implement → review → merge loop and reports where the
  tool fought its own operator. This is the dominant classifier for the
  post-convergence dogfooding backlog; expect clusters of `catfooding`
  `workflow`/`git`/`usability` issues that circle a single root cause.
- `tidy-up` — Campsite / declutter / degodding cleanup surfaced *during other
  work* (the boy-scout residue a mission couldn't fold in-line). Use it, not
  `cleanup`.
- `tech-debt` — Accumulated lint, type-checking, static-analysis, and
  code-quality debt.
- `design-spike` — Design or research needed before implementation (it absorbed the
  former `research` label). Optional in the other trackers. A decision still pending is
  marked `triage:needs-decision`, not with a design label.

### Domain labels — *which code domain* the work routes to

`domain:*` labels route an issue to the **code domain** it lives in. The domain
set is keyed to the **Modularity SSOT** — the enforced pair CI actually defends,
not this prose:

- **Module inventory** — `pyproject.toml`
  `[tool.hatch.build.targets.wheel].packages`, guarded by
  `tests/architectural/test_pyproject_shape.py`.
- **Import direction** — the `landscape` fixture in
  `tests/architectural/conftest.py` + `tests/architectural/test_layer_rules.py`,
  whose enforced chain is
  `kernel <- {runtime, mission_runtime} <- specify_cli` (the `charter` and `glossary`
  layers left with their packages in 4.0.0).

Every prose module map — this section,
[`docs/architecture/00_landscape/README.md`](../../architecture/00_landscape/README.md),
`docs/architecture/04_implementation_mapping` — is a **derived view**; on any
conflict the enforced pair wins. Because the top `specify_cli` module is large, a
few `domain:*` labels route to its high-traffic sub-packages rather than to the
whole application layer.

**Selection rule.** Pick the `domain:*` whose code the fix will actually edit;
apply every domain that genuinely applies (a change spanning modules carries one
label per surface it really touches). A `domain:*` answers *which module*,
independently of native type, priority, and the cross-cutting concern labels
below.

| Label | Code domain (SSOT module / sub-package) |
|-------|------------------------------------------|
| `domain:kernel` | `src/kernel/` — zero-dependency foundation primitives (root layer) |
| `domain:governance-provider` | `src/specify_cli/core/governance_provider.py` + `core/charter_provider.py` and the Charter client pin — how Core consumes governance from its Charter provider |
| `domain:runtime` | `src/runtime/next/_internal_runtime/` — canonical mission control loop |
| `domain:mission-runtime` | `src/mission_runtime/` — artifact-placement seam (PlacementSeam, resolver port, identity, lifecycle_phase) |
| `domain:cli` | `src/specify_cli/cli/` — control-plane / CLI command surface |
| `domain:invocation` | `src/specify_cli/invocation/` — dispatch & profile-invocation routing (Op lifecycle) |
| `domain:decisions` | `src/specify_cli/decisions/` + `cli/commands/decision.py` — Decision Moment flow, models, emit |
| `domain:status` | `src/specify_cli/status/` + `lanes/` + `coordination/` + `workspace/` + `state/` — status event-log & lane state machine; `state/` is the project-scoped state-surface contract and `doctor` state-root checks |
| `domain:consolidation` | `src/specify_cli/consolidation/` — lane consolidation, retention, preflight (formerly `domain:merge`) |
| `domain:skills` | `src/specify_cli/skills/` — command/skill rendering, install, and the command-skills manifest |
| `domain:upgrade` | `src/specify_cli/upgrade/` (incl. `upgrade/migrations/`) + `cli/commands/upgrade.py` — `spec-kitty upgrade`: version detection, migration registry/runner, redeploying generated commands and skills |
| `domain:review` | `src/specify_cli/review/` + `cli/commands/review/` — WP review cycle, verdicts, arbiter, the pre-review transition gate (`gate_registry`, `pre_review_gate`), and the `spec-kitty review` mission-review gates |
| `domain:acceptance` | `src/specify_cli/acceptance/` — the `accept` gate: acceptance matrix, verify, `summary_core` path conventions |
| `domain:contracts` | `src/specify_cli/contracts/` + `docs/contracts/` — payload / handoff-packet contract registry |
| `domain:docs` | `docs/` + `scripts/docs/` + `src/specify_cli/docs/` + `cli/commands/docs.py` — documentation content, docs build/freshness tooling, and the `docs query` retrieval index |
| `domain:ci` | GitHub Actions workflows (`.github/workflows/`) + `scripts/ci/` — pipeline, gate selection, coverage aggregation |
| `domain:onboarding` | first-run setup spanning modules (init, charter, remote, first mission) |
| `domain:git` | `src/specify_cli/git/` + `src/kernel/git/` — git operations, worktree / topology helpers |
| `domain:schema-versioning` | `src/specify_cli/schemas/` — event / payload schema versioning and `spec-kitty-events` consumption |
| `domain:status-api` | the Mission Status Read/Write API service (in spec-kitty-events `service/` since #6915; core pins it in `pins/read-service.source.yaml`), its contract and its consumers (successor of the removed dashboard, #5530; formerly `domain:dashboard`) |

> `domain:ci`, `domain:docs`, `domain:onboarding` and `domain:status-api` name a
> *workflow surface* or service outside the Python Modularity SSOT rather than a
> single package. They are still domain labels because they
> answer *where the work lives* for routing — unlike the concern labels below,
> which name a quality/experience axis that can attach to any domain.

### Legacy labels — history only

`legacy:sync` (the local sync transport, deleted in The Convergence, ADR
[`2026-09-06-1-convergence-retirement-and-client-repo-inversion`](https://github.com/open-kitty/spec-kitty/blob/e1ff192fa07e67ff972a08590b149716cbac3e97/docs/adr/3.x/2026-09-06-1-convergence-retirement-and-client-repo-inversion.md))
`legacy:hosted` (the hosted Team Kitty client packages and the auth
package, removed in #6164; formerly `domain:hosted`) and `legacy:tracker` (the
tracker integration, retired by ADR 2026-12-17-1; formerly `domain:tracker`),
`legacy:charter` (the in-core governance package, deleted in 4.0.0;
formerly `domain:charter`), `legacy:glossary` (the glossary pipeline, deleted in 4.0.0;
formerly `domain:glossary`), `legacy:agent-profiles` (in-core profile loading, deleted
in 4.0.0; formerly `domain:agent-profiles`) and `legacy:orchestrator` (the
`orchestrator-api` contract, withdrawn in 4.0.0, #8569; formerly `domain:orchestrator`) mark
closed issues for history.

> Pending (#8604): `domain:charter`, `domain:glossary`, `domain:agent-profiles` and
> `domain:orchestrator` keep their names until Core triage re-homes their open issues
> (Op `01MAVP8S`); until then, apply none of them to new issues.

Never apply the `legacy:*` labels; re-home any live issue to the
`domain:*` label whose code the fix edits. Do not use the non-namespaced labels
`dashboard`, `saas`, `agent-profiles`, `schema-versioning` or `git`. A `legacy:*`
label exists only for a retired *code area*; retired *process* labels are deleted
outright.

Do not use the coordination labels `ready-for-squad`, `squad:*`,
`needs:implementer`, `ci:green` / `ci:red`, `status:claimed`, `taken-by-human`,
`stage:*` or `build-kitty:*`. Where an issue or pull request mentions one, it carries
no meaning.

### Cross-cutting concern labels — *what quality/experience axis*, not a code domain

These name a concern that spans modules; they are **not** `domain:*` labels and
do not route to one package. Apply them alongside a `domain:*` label.

- `reliability` — Runtime reliability, resiliency, observability, incident
  prevention.
- `usability` — Ergonomics of any operator-facing surface: messages, flags,
  output, defaults.
- `workflow` — The mission loop itself (specify → plan → tasks → implement →
  review → consolidate) behaves wrongly or awkwardly.
- `windows` — Windows-specific issues (a platform axis, not a module).

### Triage-state labels — transient hygiene state, not classification

These record *where an issue sits in triage*. Remove them once resolved; they are
working state, not a permanent property.

- `triage:maybe-duplicate` — Suspected duplicate pending confirmation (as opposed
  to the confirmed `duplicate`).
- `triage:needs-revision` — Scope/spec needs rework before action. It does not mark a
  guessed priority: an issue whose priority is still a guess is untriaged
  (`status:triage`).
- `triage:stale` — Reproduce and close if no longer valid.
- `triage:repro-needed` — Reported against behavior that may already be fixed;
  needs live re-reproduction before implementing.
- `triage:needs-investigation` — Root cause is not yet adjudicated. The defect is
  real (often a confirmed red), but which layer owns it is unknown — e.g. a red
  test that could be a stale fixture/seed *or* a genuine product bug. Blocks final
  homing (parent/priority) until an investigation or debugger pass resolves the
  root-cause axis; remove it once the cause is known.
- `triage:needs-decision` — A human (operator or maintainer) must make a call
  before anyone implements; the body states the options. Formerly `type:decision`.

Apply at most one `triage:*` label per triage cycle.

### Provenance labels — who surfaced it

These record where an issue came from. Provenance is orthogonal to type,
priority and domain.

- `from:ci` — Filed by CI automation (`scripts/ci/nightly_escalation.py`). Code
  writes and searches for it; never remove it by hand.
- `from:qa` — Found by a human QA tester.
- `from:dev` — Found during development.
- `from:squad` — An adversarial-squad finding (the `adversarial-squad` skill).

### PR-workflow labels — for pull requests, not issues

These live on pull requests, not issues.

- `pr:p0-repro` — the PR lands the red-first reproduction test for a confirmed open
  P0 `Bug`. Reference the issue with `Refs #<n>`, not `Closes`, and mark the test
  `@pytest.mark.p0_repro(issue=<n>)` (see
  [A P0 bug should carry a failing reproduction test](#a-p0-bug-should-carry-a-failing-reproduction-test)).
- `pr:needs-refresh` — PR branch drifted from `main`; rebase/refresh before review
  or merge.
- `pr:needs-revision` — PR has unresolved review findings that must be addressed
  before it can merge.
- `pr:kept-for-reference` — Kept open for reference/history; not intended to merge
  as-is.
- `pr:deferred` — Held under a declared freeze; the label-gated CI jobs
  (`ci-windows.yml`, `check-spec-kitty-events-alignment.yml`,
  `release-readiness.yml`) are skipped until it is removed.
- `pr:skip-ci` — Intentionally skip CI for this PR (docs / manual review only).
- `pr:pause-ci` — Pause CI and block merge until the label is removed; see
  [Pausing a PR's CI](pr-landing.md#pausing-a-prs-ci-prpause-ci).

### Lifecycle & community labels

- `feedback-welcome` — Community feedback & brainstorming welcome; comment
  ideas/objections, no code needed.
- `good first issue` — a good *entry point* (see
  [What "good first issue" means here](#what-good-first-issue-means-here)); not a
  difficulty signal.
- `release` — Release engineering: tagging, publishing, release-pipeline
  integrity. Release and launch *scope and timing* live in GitHub Projects or the
  docsite's planning pages, not in labels or milestones.
- `follow-up` — Filed by a Mission, an Op or a squad as follow-up to landed work.
  Each one is assessed on its own merits; there is no automatic close.
- `home:core`, `home:charter`, `home:open-packs`, `home:events`, `home:wayfinder`, `home:doc-kitty` —
  the issue's right home is that repository and a move is pending (see
  [File an issue in the repository that owns the concern](#file-an-issue-in-the-repository-that-owns-the-concern)).
  Remove it once the issue has moved.
- `duplicate` — A confirmed duplicate; pair it with the native "Close as
  duplicate". `invalid`, `wontfix`, `question` and `help wanted` are retired:
  use the native close reason "not planned", or a `triage:*` label.
- Route docs work with `domain:docs`, not a `documentation` label. Doctrine prose
  belongs in `open-kitty/open-packs`.

### Legacy grouping labels

`epic` and `meta-tracker` are legacy: parents are native sub-issues only (see
[Functional epics versus meta-trackers](#functional-epics-versus-meta-trackers)).
Do not apply them to new issues.

## Issue workflow-state labels

The issue-side `status:*` labels are workflow state. All six trackers share them, with
the meanings below. Events also has its own `status:frozen-event-horizon`, and Open Packs
still has the retired `status:claimed` (pending, #8604):

| Label | Meaning |
| --- | --- |
| `status:triage` | New, untriaged work. The filer or the issue form sets it; triage removes it |
| `status:ready` | Triaged, de-duplicated, and resolvable without a pending decision; ready to pick up |
| `status:blocked` | Blocked on something a native `blocked_by` link cannot name (external or non-issue); prefer `blocked_by` |
| `status:deferred` | Open but not scheduled; the body's **Reopen when:** line names the trigger (formerly `deferred`) |

Set `status:ready` when the issue is ready to pick up: triaged, de-duplicated and not
waiting on a decision. Triage alone does not set it.

**When you defer an issue, add `status:deferred` and put a `**Reopen when:**` line at
the top of the issue body, above the original text.** Deferred means chosen not to do
now; blocked (`status:blocked` or `blocked_by`) means it cannot proceed until something
else lands.

**Defer or close.** Keep an issue open with `status:deferred` when the work is still
wanted but not now. Close it as `not_planned` when it is not wanted; a closed issue
carries no reopen trigger. Close an issue whose need has gone on the evidence that it
has gone, not because related work is still in progress.

**A defect that remains only in an older release** is closed as `completed` once it is
repaired on `main`. The closing comment names the fix and says whether a release
carries it yet: "Repaired on main in #N; first released in vX.Y.Z", or "Repaired on
main in #N; not yet released". Close it as `not_planned` only when no repair is wanted.

Who is working an issue is recorded by its GitHub assignee, not by a label. Assign
yourself when you start, and unassign yourself when you stop. An agent session or an Op
records its claim in a comment instead.

## See also

- [Contributing to Spec Kitty](../contributing.md) — pull-request and maintainer workflow.
- [Keep main clean](../../guides/how-to/missions/keep-main-clean.md) — branch and merge discipline.
- [PR landing](pr-landing.md) — the fork-PR landing runbook, incl. red classification.
- [Red main and release readiness](../reference/red-main-and-release-readiness.md) — what a red main means and the release gate.
- [ADR 2026-07-17-1 — Red main is honest signal; CI is the release authority](../../adr/3.x/2026-07-17-1-red-main-is-honest-ci-is-release-authority.md).
