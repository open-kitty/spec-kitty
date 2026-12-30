---
title: 'ADR: Core runs pack-supplied guard code only under a project grant'
description: 'An asset guard runs only under a project grant, from the Mission''s fingerprinted copy, under guard/1, as a bounded child process; its four outcomes stay distinct.'
status: Accepted
doc_status: active
kind: ADR
date: '2026-12-28'
updated: '2026-12-30T10:00:00Z'
---

# Core runs pack-supplied guard code only under a project grant

**Status:** Accepted (2026-12-28; proposed 2026-12-28). The Operator accepted it at the landing review
of PR #8640. The decision it records was already in force on `main`: the Operator accepted merging
PR #8626 without this record and asked for it afterwards.

**Date:** 2026-12-28

**Deciders:** the Architect (ruling of 21 December 2026, §3) and the Operator (ruling of
25 December 2026, Decision Moment `01MAQ8GM7J4SYNS2RZWYRC04YZ`), applied by Mission
`authored-states-and-asset-guards-01MAPJKZ` (S1b-α, umbrella #8538).

**Technical Story:** #8538, PR #8626 (WP02, WP03, WP04, WP11).

## Context

A Mission Type definition can attach a guard to a Work Package move or a step. A `builtin:`
guard is Core's own code. An `asset:` guard (`implemented_by: asset:<id>`) is code a pack
supplies, a script with an `executable` sidecar (`runtime`, `min_version`, `entry`, `args`).
To decide the move, Core has to run that code in the user's checkout, with the user's
privileges. Core had never run pack code before; until PR #8626 it refused every `asset:`
guard.

The governing rulings separate the questions this raises. The Architect's ruling of
21 December 2026, §3 (Wayfinder
`docs/context/architect-rulings-2026-12-21-definition-continuity-execution-trust-api.md`, as on
Wayfinder `main` at `fbbd769`: `doc_status: active` since `2eb3f4f`, verified by the Operator on
2026-12-28; its text is unchanged since `3e3f779`) says that registration, adoption, trust, authorisation and execution are distinct, and one
does not confer the next. Charter "establishes applicable governance … this does not confer
authority to execute an asset". Execution authority is established in the consuming context.
Core should reuse established isolation mechanisms rather than build a bespoke sandbox. When a
required guard cannot run, Core must truthfully distinguish unavailable, unauthorised, failed
and passed, and never claim that a check passed when it did not.

The Mission's first answer (Decision Moment `01MAPJMJK5NS7RS24Q4AFQV555`, 25 Dec) let a Charter
activation grant execution to the packs it serves. The Operator reversed that the same day
(`01MAQ8GM7J4SYNS2RZWYRC04YZ`, research D-1), because it contradicts §3.

## Decision

1. **The project's grant decides whether pack code runs.** Pack code runs only when the project granted
   execution to that pack at that revision (FR-007). A pack's source never confers a grant: not
   a Charter activation, and not a definition's `source`. There are two routes to a grant:
   - **Local supply:** `mission-type add <path> --trust-assets` or
     `init --mission-type <path> --trust-assets` (`by: supply_flag`). The grant is written into
     the supply record, `.kittify/mission-types/<id>/provenance.yaml`.
   - **Charter-served pack:** `mission-type grant <pack> --revision <rev>`
     (`by: project_grant`). The grant is recorded in `.kittify/execution-grants.yaml`, which is
     tracked with the project. It covers that revision only.

   A revision is the definition's digest (`sha256:<hex>`, the `revision` that
   `mission-type show` prints): the digest of the definition's files, fetched assets included.
   At create, a grant is copied into the Mission only for the revision it names.

   Both records are files in the repository and are meant to be committed:
   `.kittify/execution-grants.yaml`, the supply record that `--trust-assets` writes, and the
   Mission's copy. Whoever pulls them gets the grant, and the grant is in effect wherever those
   files are checked out. The grant is a project decision, not a protection against those who
   can commit to the project (Consequences).
2. **The fingerprinted copy detects accidental drift; it is not tamper-proof against
   committers.** At create, the Mission's copy of the definition
   (`kitty-specs/<mission>/mission-type/`) carries the executed assets under `assets/` and
   records the grant (`execution_grant`) in its `provenance.yaml`. The same file stores the
   record's fingerprint, a plain sha256 over the files and the grant
   (`runtime.next.mission_definition.recorded_digest`), with no key and no signature. A guard runs
   from that copy only, never from the pack's live source. When the copy is read
   (`frozen_definition`), a copy whose files or grant no longer match the stored fingerprint is
   refused and runs no guard (R2 below covers what the step path then does). At the move,
   `run_asset_guard_on` (`src/specify_cli/status/guards/evaluation.py`) checks only that a grant
   is present in the copy. It does not compare the grant's pack and revision with the copy's
   files: no run-time `grant.covers` check exists (#8643).
3. **guard/1 is the contract.** Core implements its side of Charter's released guard/1
   interface: `contract-packs-v0.1.0-rc.6`, unchanged in rc.7, with `guard-1.input` and
   `guard-1.output` (Charter ADR-0054, decisions 4, 5 and 7, as amended 25 Dec 2026). The
   input carries the guard's `definition`, its authored `config`, and `parameters`. Core fills
   `parameters` from a published, generic set of execution facts: `repository_root`,
   `mission_directory`, `work_package_id` and `workspace`, leaving out any it does not hold
   (`GuardInputs.parameters`). A Work Package move can supply all four; the step path
   (`runtime_bridge_engine.py`) supplies only `repository_root` and `mission_directory`. Core
   adds no Mission-Type-specific key (FR-006). Core builds the input and parses the output by
   hand to the shapes of the two schemas; it does not validate either against them. The
   contract Core implements is
   [`docs/contracts/guard-runner.md`](../../contracts/guard-runner.md); the runner is
   `src/specify_cli/status/guards/asset_runner.py`.
4. **The guard runs as a bounded child process** (`src/kernel/process_tree.py`, shared with the
   pre-review gate; research R-5):
   - **Command:** `<runtime executable> -I <entry> [args…]`, with no shell. The working
     directory is the recorded `assets/`. A `python` runtime is the running interpreter
     (`sys.executable`) when it meets `min_version`; any other runtime is unavailable. `-I`
     (isolated mode) keeps the entry's directory and the working directory off `sys.path`, adds
     no user site directory and reads no `PYTHON*` variable.
   - **An asset guard is one self-contained entry file.** The fingerprint covers the sidecar
     and the entry, so a module beside the entry is unverified code; under `-I` the guard
     cannot import it. A guard that splits its code across sibling modules does not run. This
     is a contract change for pack authors (`docs/contracts/guard-runner.md`).
   - **Environment:** minimal, with no credentials and no `SPEC_KITTY_*` variables. It carries
     `PATH`, `LANG` and `LC_ALL`, plus `SYSTEMROOT` on Windows.
   - **Input and output:** the input goes to stdin and the output is read from stdout, each
     capped at 1 MiB.
   - **Timeout:** the child runs in its own session (POSIX) or process group (Windows). It is
     killed as a tree at `limits.timeout_seconds` (30 s by default), with a grace period, so
     Core's wait ends within the limit plus 2 s. Only the wait is bounded: a grandchild that
     escaped the group is not killed (R3 below).
   - **No ceiling on the limit:** the pack author sets `limits.timeout_seconds`, which the
     definition reader accepts from 1 s to 86 400 s, a day
     (`src/runtime/next/lifecycle_definition.py`, `TIMEOUT_SECONDS_RANGE`). Core sets no ceiling
     of its own, so one `move-task` or `next` can wait up to a day on a guard. See the open
     questions.
   - **Timing:** the guard is evaluated before the status write, outside the ledger lock and
     the commit transaction, so a slow guard holds no lock, but it does hold the command.
5. **Four outcomes, kept apart and named** (FR-006):

   | Outcome | When | Refusal code |
   |---|---|---|
   | passed | exit 0, well-formed output, verdict `pass` | (none: admits the move) |
   | failed | exit 1, well-formed output, verdict `fail` | `GUARD_FAILED` |
   | unavailable | exit 2 or any other code, a timeout, a crash, missing or malformed or oversize output, a verdict that disagrees with the exit code, or a missing asset or runtime | `GUARD_UNAVAILABLE` |
   | unauthorised | no grant in the Mission's copy, so the guard is not run | `GUARD_UNAUTHORISED` |

   For a blocking guard, failed and unauthorised always refuse the move. Unavailable refuses
   unless the guard's definition sets `on_indeterminate: pass`, which is the definition's
   authored consequence (§3: "apply established consequences"). On a Work Package move, an
   asset guard that the moving door did not evaluate refuses, whatever `on_indeterminate`
   says.
6. **What is recorded but not enforced is reported** (FR-008). Core does not enforce a guard's
   `limits.network` or read-only repository access: the guard has the user's network and file
   access. Supply (`mission-type add`, `init`) prints a notice for each, in its human and JSON
   output (`runtime/next/definition_notices.py`). The codes are
   `GUARD_NETWORK_LIMIT_NOT_ENFORCED` and `GUARD_REPOSITORY_ACCESS_NOT_RESTRICTED`.

7. **The user is told before pack code runs** (Amendment 2026-12-30). Each time Core is about to
   start a pack's code (an asset guard, or a transition's `run` action), it prints a warning on
   stderr that names the pack, the script, and the file that holds the permission
   (`src/specify_cli/status/guards/run_warning.py`). It is printed on every run, so nothing has
   to be remembered per clone, and stdout, `--json` output included, is unchanged. It is a
   warning: it asks nothing and refuses nothing.

## Amendment 2026-12-30: the repository grant stands, and the user is warned

The Operator ruled on 30 December 2026: "go for the repository based grant, because that will
make teamwork a lot easier and allow people to do cross-platform development with the same
provisioned scripts. I would, however, like to warn the user about what is going on."

- This record supersedes [ADR 2026-08-13-4](../3.x/2026-08-13-4-executable-doctrine-runs-only-from-trusted-publishers.md),
  which kept consent in the user's home and let a repository file only pin a hash. Issue #2540,
  its implementation, is superseded with it.
- Decision 7 is added. The Operator chose a warning on every run over one per clone.
- What the superseded record asked for and this one leaves open is tracked elsewhere: the
  run-time grant check (#8643), grants for existing Missions (#8636) and confinement (#2541).

## Consequences

- **The real barrier is write access to the repository.** The fingerprint is a plain sha256
  stored beside the files it covers, and the grant is a file too. Anyone who can commit to
  `kitty-specs/<mission>/mission-type/` or `.kittify/execution-grants.yaml` can write an asset,
  an `execution_grant` and a matching fingerprint, and the copy then reads as intact. Checking
  out such a branch and running `next` or `move-task` runs that author's code with your
  privileges. The grant records a project decision and the fingerprint catches accidental
  drift; neither protects against someone who can commit. Review a change to these paths as
  you would review code you are about to run.
- **A grant is trust in the bytes, not a safety check.** A granted guard runs with the user's
  privileges and can reach the network and write the checkout. The grant and the fingerprint
  bound which code runs; they say nothing about what it does. §3's note on the Operator's pack
  publishing direction applies: checksums verify correspondence to expected bytes, not safety
  or authorisation.
- **The grant store is execution authority, not governance** (Wayfinder ADR-0007, read with
  §3). §3 places execution authority in the consuming context; `.kittify/execution-grants.yaml`
  and the supply record are that context's record of it. They are not a governance source:
  Core resolves no governance from them, a Charter activation does not write them, and Core
  keeps no fallback that grants execution when they are absent. An ungoverned project grants
  the same way a governed one does.
- **Re-supplying or upgrading a pack needs a new grant.** A Charter-served pack at a later
  revision is unauthorised until the project grants that revision.
- **An existing Mission keeps the grant state it was created with** (FR-007, by design). See
  the open questions.
- **No Mission without a recorded definition changes behaviour.** Every path that runs pack
  code needs a granted pack with an asset guard.
- **Known gaps, found in the landing review of PR #8626 and being fixed in follow-up PRs under
  S1b-α:**
  - **R1, isolation mode (fixed by PR #8637).** The runner ran `[sys.executable, entry, …]`
    without `-I`, so a module planted beside the entry could shadow the standard library and
    run while the digest still matched: the digest covers the definition's files, not the
    interpreter's import path. Reproduced in scratch. PR #8637 runs the guard with `-I`, which
    makes an asset guard one self-contained entry file (decision 4). Core's whole virtual
    environment stays importable.
  - **R2, step guards that were not evaluated.** On the step path
    (`runtime_bridge_engine.py`), an asset guard that was never evaluated passes under
    `on_indeterminate: pass`. Causes include an unreadable or tampered recorded copy, or a guard
    missing from the copy. Work Package moves refuse in the same case. A related finding, not
    ruled: step guards have two sources, because the step path falls back to the frozen
    template (issue #8635). Fix: PR #8639.
  - **B, an asset that cannot be fetched at create.** When the Charter provider cannot serve a
    guard's asset at create, the asset is dropped without a notice. The guard is then
    unavailable at every move, and under `on_indeterminate: pass` the move goes through.
    Fix: PR #8641 (the create refuses with `CHARTER_GUARD_ASSET_UNAVAILABLE`).
  - **R3, the Windows tree kill.** At timeout, the first, polite step runs `taskkill /T`
    without `/F`. Console children ignore it, so `taskkill` fails, and the fallback then
    terminated only the direct child. That orphaned its grandchildren, so the later
    `taskkill /T /F` could no longer reach them. The code predates PR #8626: it came from the
    pre-review gate. Fix: PR #8642 (every Windows request is `taskkill /PID <pid> /T /F`). Two
    limits remain on Windows: a grandchild whose parent already exited is not reached, and
    nothing kills the rest of the group once the child has exited by itself. On every
    platform, a grandchild that leaves the group itself (`setsid`) is beyond the group kill.
    The runner bounds Core's wait for these; it does not claim to kill them. Separately,
    `run_windows_taskkill` waits on `taskkill` with no timeout (#8645).

## Alternatives rejected

- **No execution:** keep refusing every `asset:` guard, the state before PR #8626. It is the
  safest option, and it stays the outcome for any pack the project has not granted. As the
  only option it was not adopted: §3 holds that executable assets are legitimate pack material
  and asks for unavailable, unauthorised, failed and passed to be kept apart. A Core that can
  never run a guard reduces that to "unavailable" for good, so a definition's guard could only
  pass under `on_indeterminate: pass` or always refuse.
- **A separate or isolated interpreter.** Today the guard runs under Core's own
  `sys.executable`, with Core's whole virtual environment importable. PR #8637 (R1) added `-I`,
  which drops the script directory, the user site and `PYTHON*` variables, but the virtual
  environment stays importable. A dedicated interpreter or virtual environment per pack would
  narrow what a guard can import. It was not adopted for this decision because it isolates
  imports only: the guard keeps the user's files, network and privileges, so it does not change
  the trust boundary (Consequences). It would also add an interpreter to provision and
  version for each pack.
- **Established OS isolation mechanisms** (bubblewrap on Linux, `sandbox-exec` on macOS, Job
  Objects on Windows, or a container). These are the kind of established mechanism §3 asks Core
  to reuse instead of building its own. They were not adopted now because none is available on
  all three platforms Core supports, the macOS one is deprecated, a Job Object bounds process
  lifetime and resources but confines neither files nor network, and a container needs a
  runtime the user may not have. Each would also need its own configuration of what the guard
  may read and reach. They stay open (Open questions), and until one is adopted Decision 6
  reports what is not enforced.
- **A bespoke sandbox** (network and file-system confinement built by Core). §3 rules against
  prescribing one and asks Core to reuse established mechanisms. A portable sandbox for Linux,
  macOS and Windows would be a large, security-critical component that Core would own alone.
  The unenforced limits are therefore reported (Decision 6), not faked.
- **Trust by provenance** ("activation is trust": a Charter activation, or a pack's origin,
  grants execution). This was the first answer to `01MAPJMJK5NS7RS24Q4AFQV555` and the earlier
  spec. It was rejected in `01MAQ8GM7J4SYNS2RZWYRC04YZ` because §3 says Charter's governance
  "does not confer authority to execute an asset".
- **A project-wide list of trusted packs** in Core configuration (an option of
  `01MAPJMJK5NS7RS24Q4AFQV555`). §3 allows standing trust scoped to a source or a pack. Core
  chose grants scoped to a pack and revision, recorded with the Mission's copy, so that a grant
  covers exactly the code that runs and a new revision has to be granted again. A standing
  list would let a changed pack run under an old decision.
- **Only Charter-served packs run assets; locally supplied asset guards stay refused** (an
  option of `01MAPJMJK5NS7RS24Q4AFQV555`). Rejected because it makes provenance the barrier,
  and it leaves a project with no Charter provider no way to run its own guards.

## Open questions

- **Adding a grant after a Mission is created** (#8636). Today a grant reaches only Missions
  created after it, because the Mission records the grant at create. Whether, and how, an
  operator may grant an existing Mission's recorded copy (a recorded act against its
  fingerprint) is undecided.
- **Re-checking authority under the lock** (#8634). Edge and step authority, and asset guard
  verdicts, are decided before the ledger lock and not re-checked under it. No authority
  resolver is bound yet, so nothing is refused today. It needs a decision before a resolver is
  bound.
- **A run-time `grant.covers` check** (#8643). At the move, Core checks that the copy carries a
  grant, not that the grant's pack and revision name the copy's files (Decision 2).
- **A Core ceiling on `limits.timeout_seconds`.** Whether Core caps the author's limit below a
  day, or lets the operator do so, so that one move cannot wait for hours (Decision 4).
- **`taskkill` has no timeout** (#8645). On Windows, Core's wait on the tree kill itself is not
  bounded.
- **Network and repository-access enforcement.** Whether Core, a host mechanism or the
  consuming environment ever enforces `limits.network` and read-only repository access, for
  example through one of the OS mechanisms in Alternatives. Until then, Decision 6 stands.

## References

- Architect ruling, 21 Dec 2026, §3 (Wayfinder
  `docs/context/architect-rulings-2026-12-21-definition-continuity-execution-trust-api.md` on
  `main` at `fbbd769`; active since `2eb3f4f`, verified by the Operator on 2026-12-28).
- Wayfinder ADR-0007, `docs/adr/0007-core-executes-work-and-consumes-established-governance.md`.
- Follow-up fixes under S1b-α: PR #8637 (R1, merged), PR #8639 (R2), PR #8641 (B), PR #8642 (R3).
  Open issues: #8634, #8635, #8636, #8643, #8645.
- Decision Moments `01MAQ8GM7J4SYNS2RZWYRC04YZ` and `01MAPJMJK5NS7RS24Q4AFQV555` of Mission
  `authored-states-and-asset-guards-01MAPJKZ`: spec FR-006 to FR-008, research R-5 and D-1,
  plan IC-06 and IC-07. These records are on the Mission branch, not yet on `main`; the
  substance this record needs is restated above.
- The guard runner contract, copied to `main` from the Mission's `contracts/guard-runner.md`:
  [`docs/contracts/guard-runner.md`](../../contracts/guard-runner.md).
- Code: `src/specify_cli/status/guards/asset_runner.py`, `src/specify_cli/status/guards/evaluation.py`,
  `src/kernel/process_tree.py`, `src/specify_cli/core/execution_grants.py`,
  `src/runtime/next/definition_notices.py`.
- [`docs/architecture/definition-driven-execution.md`](../../architecture/definition-driven-execution.md).
