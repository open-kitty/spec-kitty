---
title: "After the first increment: Core as a consumer, and what to extract next"
description: "Which of Core's reads the custody service can displace, in what order, and what is deliberately left."
doc_status: draft
updated: 2027-01-01
type: Explanation
audience: maintainers of Core
---

# After the first increment

The first increment serves an outside consumer. It is remediation of Core only
once Core reads through it and the displaced paths are retired
([retirement order](https://github.com/open-kitty/wayfinder/blob/main/docs/context/architect-clarifications-2026-12-29-retirement-compatibility-reachability.md)).
Three Core commands use it so far: `doctor coordination` reads (step 2); `setup-plan` and
`spec-commit` can write, opt-in (step 4). Where the service has built its side of a step, the
step says so. Source references are to Core `main` at `5c23e14b39`.

## Steps, in a workable order

1. **Core pins and starts the service.** A `pins/custody-service.source.yaml`
   beside the Events pins, and the service in Core's launcher
   (`specify_cli/services/launcher.py`). Built, and pinned at the first release,
   `custody-v0.6.0`: see [pinning and starting](#pinning-and-starting-step-1).
2. **Lookup by identity moves first.** Core finds Missions by walking
   `kitty-specs/*/meta.json` in a checkout, and patches the gap with
   `branch_only_mission_metas` (`missions/_read_path_resolver.py`), which reads
   `kitty/mission-*` branches. Operation Left Luggage counted six families of
   this lookup. `GET /undertakings` and `GET /undertakings/{id}` answer the
   same question from refs. Moving the read-side selector
   (`doctor identity`, handle resolution) displaces the walk; if callers do not
   move, the service is a seventh family.

   *31 December 2026:* the service now answers by handle
   (`GET /undertakings?handle=`, contract candidate 0.4.0), with the levels of
   Core's resolver. No caller in Core has moved. One run on Core's repository
   compared the two: [handle parity](handle-parity-2026-12-31.md). Of 4,318
   handles, 3,479 got the same answer; the 839 others have two causes (the
   service reads a longer start of an identity, and it sees undertakings that
   only another branch holds). The record also lists constructed cases the run
   does not exercise, one of which (a recorded name that shuts out an ambiguity
   Core would refuse) should be settled before a caller moves. Still open, and
   not decided here: a release of this service that Core can pin (step 1), who
   starts it (Wayfinder ES-3), and what the CLI does without it (ES-8).

   *1 January 2027:* the first caller moved (#8841). `spec-kitty doctor
   coordination` reads the Missions only a Mission branch holds through the
   contract: the undertakings list, each undertaking's holders, and a
   holder's `meta.json` by its artefacts link. `branch_only_mission_metas`
   and its helpers are deleted from `missions/_read_path_resolver.py`, with
   the tests of that ref walk. Core's side is
   `specify_cli/services/custody.py`: it uses a service addressed with
   `SPEC_KITTY_CUSTODY_URL` and `SPEC_KITTY_CUSTODY_TOKEN_FILE`, else one
   running for the repository (this launch contract's endpoint file), after
   the handshake names the repository and the health is `ready`. (It started
   nothing then; since step 1 it starts one when none runs.) Without a service the command reports that the scan was not
   performed; it does not read the branches itself. What the command still
   owns is the rule for which holder counts: a local `kitty/mission-*`
   branch, not a lane branch, that the Mission's own record names. Two other
   Python walks of `kitty/mission-*` refs remain in Core
   (`missions/unfinished.py`, `missions/planning_branch_holder.py`); they
   have not moved.
3. **Read-only document reads.** Commands that only read a Mission's documents
   (the review context, `agent tasks status`' document parts, the dashboard
   replacement) read by identity and revision instead of resolving a surface
   and opening a file.
4. **Then, and only with a write design, publication.** Core's commit router
   stays the custodian of writes unless the user opts in.

   *1 January 2027:* the write design exists (design disposition, D17) and
   the service implements it behind `--writes`: one commit on a local branch
   the caller names, by compare-and-swap on the revision it read (contract
   candidate 0.6.0). It deliberately does not decide placement: the caller
   names the branch, which for Core is what its placement seam resolves.
   The first caller is `setup-plan`, opt-in: see
   [the first write consumer](#the-first-write-consumer-step-4). The two
   conditions named here before it were: Core passes its
   protected branches at launch (`--protected-ref`, and whether the default
   branch is open), and decides which direction its performers use, inline
   content or a working draft (`fromWorkspace`). What the service does not do
   that Core's commit path does today is listed there under "Limits": no
   deletion, no hooks, no status or lifecycle bookkeeping beside the commit.
   The service never signs, while Core honours `commit.gpgsign`
   (`git/commit_signing.py`). Branch protection differs too: Core protects
   `main` and `master` plus the remote's default, or exactly the list in
   `.kittify/config.yaml`, with a per-mission scope; the service protects the
   remote's default plus its launch flags, so with `develop` as the default,
   `main` is writable unless Core names it.

## The first write consumer (step 4)

*1 January 2027:* with `SPEC_KITTY_CUSTODY_WRITES=1`, `agent mission setup-plan`
records `plan.md` through the service instead of `git commit`
(`specify_cli/coordination/custody_recorder.py`). Its commit holds
exactly one authored document and nothing beside it, which is why it is first.

- **Core keeps** placement, its protected branches, the check that the checkout
  holds the branch, and who the author is. The router and `preflight_commit` decide
  these first, unchanged.
- **Custody does** the revision check, the commit, the compare-and-swap of the branch
  and the checkouts that hold it. Core hands the text over inline.
  The performer still writes the file in its checkout.
- **Nothing falls back to git.** A refusal leaves the branch and the file as they were
  and carries the service's code. When the answer is lost, Core says the outcome is
  unknown, and when the checkout was left behind, how to bring it along first.
- **Refused before the service is asked**, because the service would silently drop it:
  commit signing, the user's own `pre-commit`, `prepare-commit-msg` or `commit-msg` hook,
  a clean filter or line-ending conversion of the file, an executable file, and text that
  is not UTF-8. Also a protected branch Core makes an exception for (`commit_to_target`, the
  operator's override): the service is told one list for the whole repository.
  A `post-commit` hook does not run and is not refused.

The Python path for `plan.md` is still the default. It goes when the service
can be the default: when Linux and Windows users get it without a new Java
requirement (below), when Windows can write to a branch a checkout holds, and
when signing and hooks have an answer.

### Any document of any Mission Type

*1 January 2027:* `spec-commit` records through the service too. It takes whatever files
the author's definition asks for, so this is the route that knows no methodology;
`setup-plan` stays tied to `plan.md` because that command is. Core tells its own records
from documents (`mission_records_among`: `meta.json`, `lanes.json`, `mission-type/`) and
names no document. A batch that holds a record, or a file outside the Mission's directory,
stays one git commit, and the command says so. The software-dev specify step is such a batch.

### Which documents, and what is next

The Operator's ruling of 1 January 2027 ([design disposition](./design-disposition.md), D17):
documents that belong to an undertaking's governance go through custody, such as `spec.md`,
`plan.md` and the work package descriptions; ordinary file commands stay ordinary unless there
is a good reason. So next are:

1. `spec.md` of the software-dev type, which needs a commit of its own (below);
2. `tasks.md` and the work package files, which `finalize-tasks` commits with `lanes.json` and
   `meta.json` in one batch.

Not settled by it: whether a Mission file that is no governance document, such as
`decisions/index.json` or a report, belongs in custody. `spec-commit` sends such a file today
when it is asked to commit it.

### What Core's commit calls are for

`commit_for_mission` and `safe_commit` are one mechanism with several purposes. This
sorts their callers by what the commit is for; only the first row is custody.

| Purpose | Callers | What it means for custody |
|---|---|---|
| Artefact custody and revision recording | `setup-plan` (`plan.md`); the analysis report (`record-analysis`, `report_transaction`); the retrospective record (`retrospect`, `_end_of_run_commit`); `write_seam` for documents | `plan.md` moved first. Reports and retrospectives are not settled by the ruling |
| Undertaking placement and branch selection | the routing inside `commit_for_mission`; `topology_settlement`; the scaffold commit of `mission create` | Stays in Core; custody takes the branch from its caller |
| Workspace preparation | `move-task` committing a lane's deliverables; the baseline test capture before a review | Code and run output, not documents; stays |
| Operational progression | the claim commit of `implement`; `next` in an owned checkout; the verdict revert; `decision`; acceptance records in `meta.json`; the lane pin; `kitty-ops/` records | Belongs with Events and coordination. Not to be moved to custody as it is |
| Contribution incorporation | consolidation bookkeeping (`bookkeeping_commit`, the post-consolidation write) | Stays with consolidation |
| Mixed | `spec-commit` when given `meta.json` (documents alone moved); `finalize-tasks` (documents with lanes and `meta.json`); the residual commit of `accept`; `BookkeepingTransaction`; `safe-commit` (files the user names); the `upgrade` baseline | Has to be split before its document part can move |

`spec.md` itself still goes to git in the software-dev type, because its prompt commits
`meta.json` beside it. The service refuses `meta.json` by design. Two commits in
that prompt (Open Packs) would move it; Core needs no change for it.

## A Mission Type it has never seen

*1 January 2027,* on the Architect's clarification that the executor is independent of the
methodology. `instrument-conservation` (`tests/_support/fixtures/workshop_pack`) has its
own steps, events, work states, roles, artefact names, directories, formats and templates,
and no `spec.md` or `plan.md`. `tests/cli/commands/test_unfamiliar_mission_custody_journey.py`
runs it from supply to landing with the ordinary commands, once with git and once with the
real service. Nothing in `src/` or in this service names the type.

**The service needed no change.** What it knows of a layout is in one adapter
(`MissionLayout`): Core's directory and Core's records. Expectations and templates are
read from the definition the Mission recorded, at the revision asked for.

**Core needed this much**, all of it a claim that was untrue for such a type: `mission create`
reported a `spec.md` that was not there, advised `/spec-kitty.specify`, and wrote a
`SpecifyStarted` row into the Mission's history. The duplicate check looked only for a
committed `spec.md`; it now looks for any committed document. In the custody run
`finalize-tasks` still commits the work files with git.

**Which revision applies.** The Mission keeps the definition, prompts and templates it
recorded at its creation; a later pack release does not change them, and the service
serves that copy. Guidance from Charter is the current one each time it is asked. Which
guidance revision a step was given is printed and not recorded (#8808).

**What still assumes a methodology**, seen on the way and not changed here:

- A name table in Core decides the branch of a file (`mission_runtime/artifacts.py`). With a
  coordination branch, an author's `traces/*.csv` is committed there while the other
  documents of the same step go to the target branch (#8849). With git the Mission runs on.
  Through the service such a document is refused: a separate coordination branch does not
  hold `meta.json`, which is how the service knows a Mission on a branch.
- Work has to be written as `tasks.md` and `tasks/WPnn-*.md`, whatever a definition calls it.
- A definition cannot say where an artefact is kept when that is not the Mission's own
  directory, nor whether a required output is also required when a step sends the Mission
  back. Core requires it on every way out. Both belong in Charter's contract (spec-kitty-charter#939).

## Pinning and starting (step 1)

*1 January 2027:* built on Core's side, on the Operator's disposition of that day
as relayed (wayfinder#204, a draft when this was written)
(reuse an addressed or running service, else start one on demand, refuse
truthfully otherwise, no Python alternative). `services/custody.connect` asks
Core's launcher, which now treats the custody service as the third service it
starts: no storage directory, no ledger worktree, and any running build that
speaks protocol major 1 is used whatever its release. A command that needs no
custody looks for nothing and needs no Java. The pin machinery knows the
`custody-v*` tag line, this repository, the jar-only release and its signer
workflow. The pin (`pins/custody-service.source.yaml`) names `custody-v0.6.0`.

Two things stay as they are on purpose: the pin does not record
`undertaking-custody-openapi-<ver>.yaml` (Core reads the contract from this
directory), and the version a running service reports is not compared with the
pin.

### Which runtime (ES-8, the distribution part)

Measured on Linux x64 with the build of #8840's head `7a9ac4f936`, one run each:

| | Jar on Java 27 | Native image (GraalVM 25) |
|---|---|---|
| Size | 25 MB and a Java runtime | 86 MB, nothing else |
| Start to published endpoint | 1.27 s | 0.04 s |
| Every route, a write, a stale write, `git fsck` after | as the contract says | the same status codes |

The native build is a feasibility trial, not a deliverable. It needed the GraalVM
Gradle plugin, reachability metadata recorded with the tracing agent over one
exercise run (a path that run does not take can still fail in the image), a
guard so that Spring's ahead-of-time step can start the application class, and
about 7 GB of memory for 52 s. Nothing of it is in this repository.

What it means for who uses Core today:

- **Linux (x64, arm64) and Windows x64** run the Events services natively, without Java. A
  jar-only custody service would be their first Java requirement.
- **macOS** already needs Java 25 for the Events services; custody adds nothing.

So a jar-only release is enough while custody is asked for only by commands that
can do without an answer or that someone opted into. Before a command every
Mission runs needs custody, Linux and Windows need a native build, or a Java
requirement someone decided on. The disposition also names a supplied Java
runtime. Wayfinder ADR-0010 (decision 3) excludes a bundled one today, so that
choice would reopen that decision. The service has run on Linux only: macOS and
Windows need a qualified journey before a release claims them; `custody-v0.6.0`
does not.

## Left where it is

- Progression, guards and status: operational coordination and Events.
- Worktrees, branches and Git primitives for execution: workspace
  infrastructure, in Core.
- The placement seam (`mission_runtime`): it decides where a write goes. The
  service's rule for which state is current (design disposition, D9) reads
  history and does not replace it; where the two disagree is a finding to
  record, not to paper over. The service's write operation takes the branch
  from its caller for the same reason.

## Questions this raises for Core

- **Offline and no-service work (ES-8).** Answered in direction on 1 January 2027: no
  alternative implementation in Python; a command that needs custody refuses
  truthfully without it. A CLI read that needs a resident JVM stays a cost:
  whether step 3 is worth it for the CLI's own reads, or only step 2, is open.
- **One launcher library.** This repository re-implements Events' launcher
  contract (D6). Three JVM services now share it; publishing it once is the
  cheaper end state (wayfinder#165).
- **Which branches a handle is asked of.** Core's resolver answers for one
  checkout. The service answers for every branch tip, so a stale release
  branch can make a handle ambiguous that Core resolves (three such handles in
  the recorded run). Whether a Core caller wants all branches, or a narrower
  question the contract does not have yet, is undecided.
- **Archived status files.** `status.events.jsonl` and `status.json` under
  `kitty-specs/` are Events' former records; the service refuses them. Core's
  retirement of those copies would let the rule go.
