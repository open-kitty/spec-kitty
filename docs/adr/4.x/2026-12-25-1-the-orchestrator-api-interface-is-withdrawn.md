---
title: 'ADR: the orchestrator-api interface is withdrawn'
description: 'The orchestrator-api command group, its contract and design authoring are removed with no replacement write API; programmatic readers use --json on ordinary commands.'
status: Accepted
doc_status: active
kind: ADR
date: '2026-12-25'
updated: '2026-12-26T00:00:00Z'
---

# The orchestrator-api interface is withdrawn

**Status:** Accepted (2026-12-26; proposed 2026-12-25). The operator accepted it at the landing review of PR #8578.

**Date:** 2026-12-25

**Deciders:** Stijn Dejongh (operator), through decisions D1 to D5 of Operation Ghost Protocol
(Mission `orchestrator-api-retirement-01MAP9KQ`, #8569). The Architect's record of the same
withdrawal is proposed in Wayfinder as open-kitty/wayfinder#150; it is a proposal, not an
approved Wayfinder decision.

## Context

`spec-kitty orchestrator-api` was a second door onto capabilities the ordinary CLI already has:
implement, review, status transitions, accept, consolidate, decisions and `next`. Its commands
answered in a JSON envelope versioned by a contract (last at `3.3.0`), checked by
`core/contract_gate.py` against `core/upstream_contract.json`.

Keeping the door cost more than a second spelling of each command:

- **A second, weaker landing executor.** `consolidate-mission` and `accept-mission` landed a
  Mission without the claim gate, the rollback door or the consolidation lock that
  `spec-kitty consolidate` has. Each safety rule added to `consolidate` needed a compensating
  check on the API path (an up-front approved-bound check, a duplicated bookkeeping preflight,
  envelope extensions such as `data.preflight_error_code`), and several stayed recorded
  residuals ("the orchestrator-api path has no rollback door").
- **API-only entry points inside consolidation**, kept only so the second executor could call
  them.
- **Design authoring** (`specify_cli.design`), which let an external client submit
  specification, plan and task content and left per-clone receipts that `next` and
  `agent mission finalize-tasks` checked.
- **A contract ledger** that drifted (1.35 to 1.40 to 2.0.0, with two breaking changes sharing
  2.0.0), a CI lane, about 50 test files and two bundled skills.

Its consumers are gone. `spec-kitty-orchestrator` and `spec-kitty-mcp` are being archived, so
breaking them is accepted (D2). "Orchestrator 2" is not a client of this interface (D4).

## Decision

1. **The interface is withdrawn, with no replacement write API and no compatibility layer**
   (D1). The `spec-kitty orchestrator-api` command group and its verbs, the `orchestrator_api`
   package, its contract (`3.3.0`), `core/contract_gate.py` and `core/upstream_contract.json`
   are removed. `spec-kitty orchestrator-api` is an unknown command. Its command paths are
   declared removed, so the removed-command scan refuses tracked source text that still names
   them.
2. **Consolidation has one executor.** The entry points only the API called are removed:
   the `pre_mutation_safety_preflight` alias, `approved_bound_refusal`, `refusal_codes`,
   `persisted_retarget_refusal`, the claim-free other-Mission form and its `mission_branch`
   field, and the `origin_gated` parameter. `spec-kitty consolidate` behaves as before.
3. **Design authoring is retired** (D3). `src/specify_cli/design/`, `status/design.py` and the
   design receipt gates in `next` and `agent mission finalize-tasks` are removed.
4. **The Charter served-definition check stays where every Mission starts** (D3).
   `agent mission create` refuses a definition Charter served under another Mission Type id
   (`MISSION_DEFINITION_ID_MISMATCH`), refuses when Charter cannot supply the definition, and
   records the served definition's digest. The design-context read that also ran this check is
   gone.
5. **The two bundled skills are retired** through the retired-skill path:
   `spec-kitty-orchestrator-api-operator` and `spk-integrate-orchestrator-api`.
6. **Recorded history stays readable.** A `meta.json` that records acceptance mode
   `"orchestrator"`, and status rows the API wrote (claims with no `agent` key), are read as
   before. No reader branches on the mode.

This record supersedes
[`2026-10-07-2` governed planning application seam and status integration](2026-10-07-2-governed-planning-application-seam.md),
whose subject, the external design lifecycle, no longer exists.

## Consequences

- **Programmatic readers use `--json` on ordinary commands today**, for example
  `spec-kitty agent tasks status --json` and `spec-kitty next --json`. The intended read
  interface is the Mission Status Read API
  ([`2026-10-01-2`](2026-10-01-2-mission-status-read-api-and-dashboard-extraction.md)); Core pins
  it for CI conformance only and the CLI does not launch it, so it is not a runnable
  alternative yet.
- **The ready set `list-ready` returned is in `agent tasks status --json`.** Its
  `dependency_readiness` map gives each work package's `dependencies`,
  `dependencies_satisfied` and `blocked_by`, under the dependency gate's own rule (FR-009:
  `approved`, `done` and an operator-canceled dependency satisfy it); a planned work package
  whose `dependencies_satisfied` holds is ready. This field was added with the withdrawal, by
  Operator ruling at review, so the capability survives the interface.
- **Scripts that drove `orchestrator-api` move to the ordinary commands**: `agent action
  implement`, `agent action review`, `agent tasks move-task`, `agent status emit`, `accept`,
  `consolidate`, `agent decision` and `next`.
- **Missions authored through the API lose their receipt provenance check.** This is accepted
  under D3. Leftover receipts under `<git-common-dir>/spec-kitty-design/` and lock files
  `spec-kitty-locks/design-*.lock` are harmless: nothing reads them, and no migration removes
  them.
- **Installed copies of the two skills are retired by the skill sync.** `spec-kitty upgrade`
  removes the project copies; global (home directory) copies are removed on the first ordinary
  command after the upgrade. A copy whose content was edited is kept, with a warning.
- **The records follow.** ADRs [`2026-10-01-2`](2026-10-01-2-mission-status-read-api-and-dashboard-extraction.md),
  [`2026-10-04-5`](2026-10-04-5-approval-stamp-bounds-the-approved-claim.md),
  [`2026-10-06-3`](2026-10-06-3-evidence-gates-check-origin-freshness.md) and 3.x
  [`2026-09-19-1`](../3.x/2026-09-19-1-terminus-safety-invariant.md) carry an amendment dated
  2026-12-25: their `orchestrator-api` parts are withdrawn and their other decisions stand.
- **Out of the map: the coverage-honesty guard is retired.** While this Mission ran, the
  shrink-only coverage-honesty guard went red on surfaces the deleted tests had imported. The
  operator retired the guard, because Sonar covers it. The authoritative record is the
  amendment of 3.x
  [`2026-09-26-1`](../3.x/2026-09-26-1-ci-coverage-honesty.md#amendment-2026-12-25--the-shrink-only-coverage-honesty-guard-is-retired).

## What is kept

- **The seams the API forced out of the CLI.** They are correct on their own and stay:
  `next_invocation_lifecycle`, `_read_path_resolver`, `entry_preflight` and `origin_gate` as
  reusable gates, `done_bookkeeping`, `lane_cleanup`, and `cross_mission_scope.landing_refusal`.
- **The behaviour only API tests covered** is re-tested through the CLI or its owning module:
  strict acceptance readiness of API-shaped claim rows and pre-claim cancellations (#5781,
  #5818), the approved-bound refusal through the claim path, and the decisions model's optional
  `event_lamport`.
- **The guarantees Operation Crossroads kept whichever option was chosen** still stand: legality
  including review independence at landing, the in-lock dependency guard (#8382), claim
  exclusivity, and recording the performer's identity apart from the coordinator's. One item on
  that list is dropped: "a programmatic surface for external drivers that versions honestly".

## Not decided here

The shape of any future programmatic write surface. If a consumer asks for one, it is a new
design, not a restoration of this interface.

## References

- #8569 (tracking issue); Mission `kitty-specs/orchestrator-api-retirement-01MAP9KQ/`.
- open-kitty/wayfinder#150 (proposed Wayfinder record; not approved).
- Supersedes [`2026-10-07-2`](2026-10-07-2-governed-planning-application-seam.md).
