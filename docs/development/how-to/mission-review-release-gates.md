---
title: Run Spec Kitty's own release gates in a mission review
description: The contract and architectural gates a mission review of this repository runs, and how to record the results.
doc_status: active
kind: How-To
updated: '2026-12-26T00:00:00Z'
audience:
- profile: internal/maintainer
  guidance_text: Written for the Maintainer reader.
---
# Run Spec Kitty's own release gates in a mission review

The `spec-kitty-mission-review` skill ships to every project, so it carries only the checks any
project can run (its issue-matrix check is one). The gates below are this repository's own: they
run this repository's test suites. Run them, in
order, when you review a merged Mission of Spec Kitty itself, and record each in the review report
next to the skill's own sections. (Operation Afterimage R4 moved them out of the shipped skill.)

## The gates

As of 2026-04-26 (mission `stability-and-hygiene-hardening-2026-04-01KQ4ARB`,
ADR `docs/adr/3.x/2026-04-26-3-e2e-hard-gate.md`), mission review
runs its own hard gates in order (the issue matrix is the skill's own check and stays in
it). A FAIL on any gate produces a FAIL verdict in the mission review report.

The cross-repository end-to-end gate that ADR set up (Gate 3, with its scenario floor and
its operator-exception path) is retired (Operator ruling, 26 December 2026): its scenarios
lived in a repository Open Kitty does not hold. Release gates rely on Core's own suites.

The sync transport these gates once exercised was retired in The Convergence — see
`docs/adr/3.x/2026-09-06-1-convergence-retirement-and-client-repo-inversion.md`.

### Gate 1: Contract tests (FR-023)

```bash
cd <spec-kitty-repo>
<test-runner> tests/contract/ -v
```

Non-zero exit ⇒ **HARD FAIL**. There is no exception path; a contract drift is a code defect by construction.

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

### Recording the gate results

The mission review report MUST include a top-level section
`## Gate Results` containing one subsection per gate. Each subsection
records the command run, the exit code, and a one-paragraph rationale.

A mission whose Gate Results show any HARD FAIL receives the FAIL verdict in the
mission review report, regardless of how clean the FR coverage table looks.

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
```
