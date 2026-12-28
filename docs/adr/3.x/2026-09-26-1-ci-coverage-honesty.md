---
title: 'ADR: a green main/nightly must mean the tests actually ran'
description: 'CI now enforces coverage honesty — dark-suite enrolment, foreign-coverage and src-reachability guards, a nightly run-all lane, and release gated on a green nightly for that SHA.'
status: Accepted
doc_status: active
kind: ADR
date: '2026-09-26'
updated: '2026-12-28T00:00:00Z'
---

## Context and Problem Statement

The per-module CI selector (`scripts/ci/gate_selection.py`, fed by `ci-router.yml`)
keyed which module shards run on a push to **source roots** — a change under
`src/specify_cli/<x>/**` selected the `<x>` module — with **no model of which
source a given test exercises**. Two blind spots followed:

- **Cross-cutting / unenrolled suites were silently skipped on `main` pushes.**
  Whole test directories (`tests/agent`, `tests/specify_cli/live_work`,
  `tests/review`, `tests/upgrade`, and the `execution_context` family) were
  effectively never selected on ordinary `main` pushes, so a regression in code
  they cover could ship to a **green `main`** undetected.
- **`integration_tests_next` was a dead tier** — declared in the registry with
  roots `tests/integration/**` + `tests/next/**` but invoked by no workflow, so
  those suites ran nowhere.

This was root-caused in [#5034](https://github.com/spec-kitty/spec-kitty/issues/5034)
(epic [#4437](https://github.com/spec-kitty/spec-kitty/issues/4437)) after it
repeatedly cost maintainer landing passes: PRs #5029 and #5032 each un-masked a
backlog of pre-existing reds the moment their diff touched a path that finally
selected one of those shards. A green check no longer meant the tests had run.

## Decision

Make "green ⇒ the tests actually ran" an enforced property, in four parts:

1. **Coverage-honesty guards** (`scripts/ci/coverage_guard_lib.py`, enforced by
   `tests/architectural/test_foreign_coverage_guard.py` and
   `test_src_reachability_guard.py`) — shrink-only ratchets over a measured
   baseline (`.github/ci-foreign-coverage-baseline.json`). *foreign-coverage*
   requires every registry row's test dirs to exercise its own `roots:`;
   *src-reachability* pins a `truly-dark` set (a package imported by no test
   anywhere) and an `in-matrix-dark` set (tested only nightly). They fail only
   when coverage **regresses**, never vacuously.
2. **Enrol the dark suites** into `.github/ci-module-registry.yml` (`agent_utils`,
   `live_work`, `config`, `calibration`, `tasks_authoring`, `bootstrap`) with
   re-measured host shard timings, and fix the phantom-mirror authority bug in
   `test_gate_selection_authority` (it validated a non-existent `tests/agent_utils`).
3. **A nightly run-all `integration-next` lane** in `ci-nightly.yml` running
   `pytest tests/integration tests/next` regardless of paths, with
   **red → deduped-P0 escalation** (`scripts/ci/nightly_escalation.py`): one
   `priority:P0` issue per suite key, opened/updated on red and closed on green,
   fail-closed and token-redacted when the token/API is absent. This retires the
   dead `integration_tests_next` tier ([#4729](https://github.com/spec-kitty/spec-kitty/issues/4729)).
4. **Release gated on a green nightly** (`scripts/ci/release_nightly_gate.py`,
   wired in `release.yml`): `build-release`/`publish-pypi` are blocked unless the
   nightly for the **exact release SHA** is green; fail-closed on a missing,
   stale, red, or in-progress nightly.

## Consequences

- A green **nightly** now means the full suite ran; a masked per-push red cannot
  reach a published release, because release gates on that nightly.
- **Operator prerequisite:** `release.yml` dispatches the nightly via
  `workflow_dispatch`, which the default `GITHUB_TOKEN` cannot trigger. A repo
  secret **`RELEASE_NIGHTLY_DISPATCH_TOKEN`** (a PAT or GitHub App token) is
  required; without it the release gate fails closed and nothing publishes. This
  is intentional fail-closed behavior. `release.yml` (`Publish Release`) is the
  live release workflow, so the secret must be provisioned before the next tag
  release — see `RELEASE_CHECKLIST.md`.
- Per-push selection is **still path-filtered** (unchanged); this ADR closes the
  *honesty* gap (nothing is untested-by-construction, and release can't ship a
  masked red), not the *latency* gap. Promoting `tests/integration` to a per-PR
  lane is deferred to [#5037](https://github.com/spec-kitty/spec-kitty/issues/5037).
- The `in-matrix-dark` baseline records remaining nightly-only debt (e.g.
  `diagnostics`, imported only by `tests/e2e`) as an explicit, shrink-only ledger
  rather than a silent gap.

## Alternatives Considered

- **Run every module shard on every push.** Rejected: prohibitively slow/expensive
  for the common case, and it does not address `truly-dark` packages that no test
  exercises at all (the guards do).
- **Leave per-push selection as-is and rely on maintainers noticing.** Rejected —
  that is the status quo #5034 documents as failing: reds accumulated invisibly and
  surfaced only as landing-pass tax on unrelated PRs.

## Amendment (2026-10-01) — nightly architectural backstop, sharded battery, CI worker policy (mission ci-runtime-stabilisation, #5510)

This amendment appends to the accepted text above and does not edit it. It corrects one
Consequences claim, records what the mission `ci-runtime-stabilisation` shipped, and links
the contracts that hold the details:
[router two-authority amendment](../../../kitty-specs/ci-runtime-stabilisation-01M3TZH6/contracts/router-two-authority-amendment.md),
[battery partition](../../../kitty-specs/ci-runtime-stabilisation-01M3TZH6/contracts/battery-partition.md).

### Context

This amends the first Consequences bullet, "A green **nightly** now means the full suite
ran". That statement did not hold for `tests/architectural`. Before this amendment the
nightly reached the battery only through the interpreter shard that runs the
`fast or unit` selection, which is **18.6%** of the battery (the SC-003 baseline measured by
the mission). A red architectural gate outside that selection could therefore sit behind a
green nightly. Two open issues name the gap: [#4708](https://github.com/spec-kitty/spec-kitty/issues/4708)
("CI must actually execute the whole test suite") and
[#3265](https://github.com/spec-kitty/spec-kitty/issues/3265) (no unfiltered `main` backstop,
folded into this mission). The per-PR battery was also a single slow job that every code PR
waited on.

### Decision

1. **A nightly architectural backstop.** `ci-nightly.yml` gains the job
   `architectural-backstop`. It runs the full per-PR battery base command
   (`tests/architectural`, the base marker expression and the same deselects) with no
   partition plugin, on Python 3.12, with a 40-minute timeout, so it does not depend on the
   partition or gate-selection code being correct. It is listed in `nightly-summary.needs`.
   A red run fails the nightly conclusion, which `scripts/ci/release_nightly_gate.py` already
   reads for the release SHA, and it escalates through `scripts/ci/nightly_escalation.py`
   under the suite key `architectural`: one deduplicated `priority:P0` issue per key,
   triaged on file (type Bug, labels `priority:P0` and `from:ci`, milestone, and a native
   sub-issue link under [#5106](https://github.com/spec-kitty/spec-kitty/issues/5106)).
2. **A sharded per-PR battery with an always-on fast gate.** The battery is an always-on
   `architectural-fast` job plus `architectural-heavy` as one job key with a two-leg
   `include:` matrix (`--battery-part 1/2` and `2/2`). The registry
   `.github/ci-module-registry.yml` (`special_tiers.architectural`) is the single declaration
   of the fast roster, the shard count, the worker count and the base selection. The workflows
   carry literal copies of the worker count, the base marker expression and the deselects, and
   pin tests (`tests/ci/test_xdist_worker_policy.py` and the partition proof) keep those
   copies equal to the registry. Per-file timings in `.github/ci-shard-timings.json`
   feed the shared selector `scripts/ci/shard_select.py`. A static partition proof requires
   fast, leg 1 and leg 2 to be pairwise disjoint and to cover the base selection exactly.
3. **A CI worker policy.** Battery legs, the fast gate, the backstop and the Packs corpus job
   pass a literal `-n 4` and no `-q`, so xdist prints `created: 4/4 workers`.
   `tests/ci/test_xdist_worker_policy.py` fails on `-n auto` in those jobs. Local
   `make test-*` targets keep `-n auto`.
4. **A `ci_config` path group.** CI-configuration paths (workflows, composite actions,
   `scripts/ci/**`, `pytest.ini`, `pyproject.toml`, `Makefile`, the registry and the timings
   file) select the heavy battery and nothing else. This is amendment A1 of the linked
   contract. It reverses, for the battery only, the earlier rulings that CI-config changes
   gate no router job.

### Consequences

- The corrected guarantee holds for the architectural battery: a green nightly now means the
  full battery ran, because the backstop executes the whole per-PR base selection in one
  plain pytest invocation. Interpreter diversity stays with the interpreter matrix shards.
- The backstop is judged on its own job conclusion. The overall nightly conclusion also
  reflects unrelated suites, so it cannot show the backstop's health by itself.
- The per-PR battery stays a non-required check, as ADR 2026-09-23-1 requires. Both the
  `architectural-fast` job and the `architectural-heavy` legs are in the `needs` of
  `router-gate`, so a red in either turns the required `router gate` red. None of these jobs
  is itself a required context (a path-scoped job is never required, per ADR 2026-09-23-1).
- Measurements for the mission's non-functional requirements are recorded in the mission
  evidence file `kitty-specs/ci-runtime-stabilisation-01M3TZH6/evidence/ci-measurements.md`.

## Amendment 2026-12-25 — the shrink-only coverage-honesty guard is retired

**Operator decision, 2026-12-25** (Mission `orchestrator-api-retirement-01MAP9KQ`, #8569). The
withdrawal of the `orchestrator-api` interface
([`2026-12-25-1`](../4.x/2026-12-25-1-the-orchestrator-api-interface-is-withdrawn.md)) deleted
the only per-PR tests that imported two surfaces (`agent::specify_cli.acceptance` and
`specify_cli.missions.plan`). Both are still tested by CLI tests that run in the nightly, but
the guard of Decision part 1 went red on them. Asked to choose between enrolling the existing
tests, recording baseline debt or writing new per-PR tests, the operator answered: "Get rid of
the shrink-only coverage-honesty guard … This is covered by Sonar."

- **Retired:** Decision part 1. The guard tests
  `tests/architectural/test_foreign_coverage_guard.py`,
  `tests/architectural/test_src_reachability_guard.py` and `tests/ci/test_coverage_guards.py`,
  the baseline `.github/ci-foreign-coverage-baseline.json`, the guard's registry, routing (CI
  selection sense) and CI footprints, and the parts of `scripts/ci/coverage_guard_lib.py` only
  the guard used are deleted.
- **What covers the need now:** SonarCloud's coverage analysis (the per-PR `sonar-pr` report and
  the nightly `sonar.yml` scan) and the per-PR diff-cover gate in `ci-aggregate.yml`.
- **Unchanged:** Decision parts 2 to 4 (the enrolled suites, the nightly run-all
  `integration-next` lane with P0 escalation, and the release gate on a green nightly), and the
  2026-10-01 amendment. The last Consequences bullet, the shrink-only `in-matrix-dark` ledger,
  no longer holds: nightly-only debt is no longer recorded in a baseline.

## Amendment 2026-12-27 — escalation triage keeps a human's priority and sets no milestone

**Operator rulings, 2026-12-27** (#8614), given in the authoring session and relayed to the
lander as: "drop the milestone step, label new filings status:triage", with P0 Bug filing kept.
**Accepted** by the Architect first-hand in the Custodian Lab lander's session
(session_01E5wJU8tSDcj5XFeug4UgvZ) on 2026-12-28 ("Accept, fold, merge"). The escalation of
Decision part 3 still files a red mainline nightly suite as a `priority:P0` issue of type Bug; that severity policy stands. Two
parts of its triage on file (#5517) change:

- **A human's priority stands.** A bump of an open issue adds `priority:P0` only when the
  issue carries no `priority:*` label. Before, it re-added `priority:P0` beside a priority a
  person had set, unlike the type and parent, which it already left alone.
- **No milestone.** The script set the milestone `4.0.0 release scope`, closed since
  2026-12-21, so every filing since then only warned. It now sets no milestone and labels a
  new issue `status:triage` instead, which triage removes and the script never puts back; the
  triage pass assigns the milestone, as
  [`manage-issue-tracker.md`](../../development/how-to/manage-issue-tracker.md) already says
  for auto-filed issues. If GitHub files the issue without `status:triage`, the script warns
  and leaves the label to be added by hand; it never back-fills it.

## Amendment 2026-12-28 — shards are balanced by count; the shard timings are retired

**Operator ruling, 2026-12-28.** The scheduled recapture of `.github/ci-shard-timings.json`
(`ci-shard-recapture.yml`) had failed every day since at least 19 December, because the
personal access token its pull request needed was missing. The timings only weighted how
tests were split: every shard still ran every test it collected, and a test with no timing
took the median weight. Across 11 recent `CI Modules` runs the slowest shard of a module ran
at most 2.5 minutes longer than that module's average. Ruling: retire the recapture and the
timings, and balance shards by count.

- **Changed:** the 2026-10-01 amendment, Decision part 2, said per-file timings in
  `.github/ci-shard-timings.json` feed `scripts/ci/shard_select.py`. That file is deleted.
  The selector now balances by test count: a module row deals its collected tests
  round-robin (shard sizes differ by at most one), and the battery's heavy legs and the
  nightly `integration-next-shard-<N>` jobs place each file by how many test functions it
  defines, largest first onto the least-loaded shard (a static count read from the checkout).
- **Retired with it:** `ci-shard-recapture.yml`, the capture and recapture scripts, the roster
  budget re-derivation from the timings, and the gates that only checked the timings
  (`test_module_length_agreement.py`, `test_shard_capture_provenance.py`,
  `test_battery_roster_budgets.py`, the module skew check).
- **Unchanged:** the static partition proof (fast, leg 1 and leg 2 disjoint and covering the
  base exactly), the shard counts, the CI worker policy, and the fast roster with its
  `budget_seconds` (now a runtime warning threshold set by hand, still bounded by
  `max_file_budget_seconds`).
