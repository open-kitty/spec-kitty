---
title: Run Spec Kitty's own release gates in a mission review
description: The contract, architectural and cross-repository end-to-end gates a mission review of this repository runs, the Gate 3 exception path, and how to record the results.
doc_status: active
kind: How-To
updated: '2026-12-23T00:00:00Z'
audience:
- profile: internal/maintainer
  guidance_text: Written for the Maintainer reader.
---
# Run Spec Kitty's own release gates in a mission review

The `spec-kitty-mission-review` skill ships to every project, so it carries only the checks any
project can run (its issue-matrix check is one). The gates below are this repository's own: they
run this repository's test suites and the cross-repository end-to-end scenarios. Run them, in
order, when you review a merged Mission of Spec Kitty itself, and record each in the review report
next to the skill's own sections. (Operation Afterimage R4 moved them out of the shipped skill.)

## The gates

As of 2026-04-26 (mission `stability-and-hygiene-hardening-2026-04-01KQ4ARB`,
ADR `docs/adr/3.x/2026-04-26-3-e2e-hard-gate.md`), mission review
runs these three hard gates in order (the fourth, the issue matrix, is the skill's own
check and stays in it). A FAIL on any gate produces a FAIL verdict
in the mission review report unless the operator-exception path documented below is used.

The CLI-to-SaaS sync transport these gates once exercised (the old daemon,
offline queue, and `SPEC_KITTY_ENABLE_SAAS_SYNC` floor scenario) was retired
in The Convergence — see
`docs/adr/3.x/2026-09-06-1-convergence-retirement-and-client-repo-inversion.md`
and [`docs/context/team-kitty.md`](../../context/team-kitty.md).
Do not pin `SPEC_KITTY_ENABLE_SAAS_SYNC` on the gate commands below: Gate 1's
`tests/contract/` suite does not read this flag at all, and none of Gate 3's
surviving E2E scenarios read the outer shell's value for it either.

### Gate 1: Contract tests (FR-023)

```bash
cd <spec-kitty-repo>
<test-runner> tests/contract/ -v
```

Non-zero exit ⇒ **HARD FAIL**. There is no exception path for contract
tests; a contract drift is a code defect by construction.

Record the exit code and any failing test names in your review report
under `## Gate Results` (see the report template below).

### Gate 2: Architectural tests

```bash
cd <spec-kitty-repo>
<test-runner> tests/architectural/ -v
```

Non-zero exit ⇒ **HARD FAIL**. Layer-rule, public-import, and
package-boundary violations are code defects by construction.

Record the result under `## Gate Results — Architectural`.

### Gate 3: Cross-repo E2E (FR-038, FR-039, FR-041, C-010)

```bash
cd <spec-kitty-end-to-end-testing-repo>
<test-runner> scenarios/ -v
```

Non-zero exit ⇒ **HARD FAIL** unless an operator-exception artifact
exists at `kitty-specs/<slug>/mission-exception.md` and matches the
required schema (see below).

The three floor scenarios are the current supported cross-repo floor
(`EXPERIMENTAL-spec-kitty-end-to-end-testing`, `scenarios/`). The retired
fourth scenario, `saas_sync_enabled.py` (FR-040), was deleted with the sync
transport (commit `e59564b`, e2e issue #4) and is not part of the floor —
see spec-kitty#4949:

- `dependent_wp_planning_lane.py` — FR-001, FR-005, FR-038
- `uninitialized_repo_fail_loud.py` — FR-032, FR-039
- `contract_drift_caught.py` — FR-041

Future missions touching cross-repo behavior MUST add scenarios that
prove their behavior; verify any new mission-claimed cross-repo
behavior has an e2e scenario, and FAIL the review if it does not.

Record the result under `## Gate Results — Cross-Repo E2E`.

### Operator exception path (Gate 3 only)

The cross-repo e2e gate has one allowed exception path: the dev SaaS
endpoint or some other environmental dependency is genuinely unreachable
on the reviewer's machine, and the failing scenario is not actually
about a code defect. In that case the operator authors a
`mission-exception.md` artifact under `kitty-specs/<slug>/`. The reviewer
accepts the exception only if all of the following are present:

| Field | Required content |
|-------|------------------|
| `**Operator**:` | Human name and contact |
| `**Date**:` | ISO date the exception was granted |
| `**Failing scenario**:` | Single scenario file::test, NOT a wildcard |
| `**Failing assertion**:` | The exact assertion line that failed |
| Narrative section | Why the failure is environmental, not a code defect |
| `## Reproduction command` | The exact command the operator ran |
| `## Follow-up` | Either a follow-up issue link or a written retry commitment in a documented window |

Reject the exception artifact (and FAIL the review) if any of these are
missing. Reject the exception if the `Failing scenario:` field names
more than one scenario — a blanket waiver across the whole e2e suite is
not allowed by C-010.

Reject the exception if `mission-exception.md` covers a scenario that
the reviewer can verify is actually a code defect (e.g., a test-runner
traceback that is not network-related). Operator exceptions are for
environmental blockers, not for deferred bugs.

Full operator runbook for the exception path:
[`docs/migrations/cross-repo-e2e-gate.md`](../../migrations/cross-repo-e2e-gate.md).

### Recording the gate results

The mission review report MUST include a top-level section
`## Gate Results` containing one subsection per gate. Each subsection
records the command run, the exit code, and a one-paragraph rationale.
For Gate 3, if an exception was granted, link to the exception artifact
and quote the operator's narrative.

A mission whose Gate Results show any HARD FAIL with no documented
exception receives the FAIL verdict in the mission review report, regardless of how
clean the FR coverage table looks.

## Report template for these gates

Add this to the mission review report, next to the skill's `## Issue Matrix` section:

```markdown
## Gate Results

### Gate 1 — Contract tests
- Command: `<test-runner> tests/contract/ -v`
- Exit code: <0 | non-zero>
- Result: PASS | FAIL
- Notes: <failing test names if any>

### Gate 2 — Architectural tests
- Command: `<test-runner> tests/architectural/ -v`
- Exit code: <0 | non-zero>
- Result: PASS | FAIL
- Notes: ...

### Gate 3 — Cross-repo E2E
- Command: `<test-runner> spec-kitty-end-to-end-testing/scenarios/ -v`
- Exit code: <0 | non-zero>
- Result: PASS | FAIL | EXCEPTION (with link to `kitty-specs/<slug>/mission-exception.md`)
- Notes: <failing scenarios; if EXCEPTION, quote the operator narrative>
```
