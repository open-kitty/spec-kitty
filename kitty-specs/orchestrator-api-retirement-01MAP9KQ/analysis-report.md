---
schema_version: 1
artifact_type: spec-kitty.analysis-report
command: /spec-kitty.analyze
mission_slug: orchestrator-api-retirement-01MAP9KQ
mission_id: 01MAP9KQ6AE1839YSJW0N93R1K
generated_at: '2026-12-25T10:58:34.259583+00:00'
analyzer_agent: unknown
input_artifacts:
  spec.md:
    path: kitty-specs/orchestrator-api-retirement-01MAP9KQ/spec.md
    sha256: ca435382d896b67ccd200ee5bf5037c60ccdbce489bbee7bcdbd17a06ebf8aff
  plan.md:
    path: kitty-specs/orchestrator-api-retirement-01MAP9KQ/plan.md
    sha256: bc5e2f775b6296e4be854ee1b1099867be458dac6ef33596e41d390bb30e0eea
  tasks.md:
    path: kitty-specs/orchestrator-api-retirement-01MAP9KQ/tasks.md
    sha256: 190e05e005a26d0544902b640eeaa82de3fa8300b47ea767a41ed750d5fb5a55
  charter:
    path: .kittify/charter/charter.yaml
    sha256: d58f748015232674f41d64801e4e0f05f4b91771ac76b50a608eab48d6a42996
verdict: ready
issue_counts:
  medium: 4
  low: 3
  critical: 0
  high: 0
  info: 0
findings:
- id: I1
  severity: low
  category: inconsistency
  summary: spec.md FR-001 says 28 command paths are declared removed; 27 are added, because answer-decision is already declared (plan, WP05).
- id: C1
  severity: medium
  category: charter
  summary: "research.md says the PR head is the Mission branch until #8570 is decided; the charter's Collaboration Strategy still requires an issue-<n>-<slug> branch."
- id: O1
  severity: medium
  category: underspecification
  summary: WP03, WP04 and WP06 rely on recorded out-of-map edits to files owned by WP05 (ci-router.yml, gate_selection.py, ci-module-registry.yml, test_evidence_gates_check_origin.py) and by WP03 (removed_tests.json).
- id: G1
  severity: low
  category: coverage
  summary: NFR-003 (lint, format, types) and C-002/C-004/C-006 are not in any WP's requirement_refs; they are enforced by the shared standing rules and the tasks.md preamble.
- id: U1
  severity: medium
  category: underspecification
  summary: FR-010's 'about 35 live pages' is enumerated only in the verification report, not in WP07 itself; WP07 must re-grep.
- id: R1
  severity: medium
  category: risk
  summary: WP05 owns 54 paths across src, gates, CI and baselines; it is green only at its end, which makes it hard to review.
- id: R2
  severity: low
  category: risk
  summary: Every file list was taken at 050d77c8, before S1 (#8565) merged; S1 touches status/__init__.py and create-time refusals.
---

## Specification Analysis Report

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| I1 | Inconsistency | LOW | spec.md FR-001; plan.md decision 2; WP05 T025 | "28 command paths are declared removed" vs 27 added. The 28th, `answer-decision`, is already in `removed_commands_post_t001.json`. | Read FR-001 as "all 28 paths end up declared removed". No change needed in WP05. Reword FR-001 if the spec is touched again. |
| C1 | Charter | MEDIUM | research.md "Resolved by the Operator"; charter Collaboration Strategy | The charter says completed Mission work is opened from an `issue-<n>-<slug>` branch. research.md plans to use the Mission branch as the PR head until #8570 relaxes the rule. | Push the Mission branch's commits as `issue-8569-orchestrator-api-retirement` and open the PR from that branch. This complies today and needs no charter exception. #8570 can relax the rule later. Correct research.md. |
| O1 | Underspecification | MEDIUM | WP03 T013/T014, WP04 T020, WP06 T027 | Out-of-map edits to files another work package owns. They are allowed with a one-line rationale (ownership-map leeway). In `single_branch` the work packages run in sequence, so no parallel collision is possible. | Keep. Each prompt already says "out-of-map, recorded". The reviewer checks the rationale. |
| G1 | Coverage | LOW | spec.md NFR-003, C-002, C-004, C-006 | Not referenced by any work package. Enforced by the standing rules in every prompt (lint and format; S1 before code), by the PR step (C-004) and by Wayfinder #150 (C-006). | No change. |
| U1 | Underspecification | MEDIUM | WP07 T034 | The live-page list lives in the verification report. | WP07 re-greps `docs/` (excluding history) and records the list it edited. |
| R1 | Risk | MEDIUM | WP05 | It is the largest work package, but cannot be split without leaving an intermediate red state (adversarial review finding 5). | Commit in reviewable steps inside the work package, as its prompt says. The reviewer reviews it commit by commit. |
| R2 | Risk | LOW | all work packages | Drift after S1 merges. | Every prompt requires a re-grep, with drift recorded in `add-history`. |

**Coverage Summary Table:**

| Requirement Key | Has Task? | Task IDs | Notes |
|-----------------|-----------|----------|-------|
| FR-001 interface removed | yes | T022, T025 | WP05 |
| FR-002 contract machinery removed | yes | T022 | WP05 |
| FR-003 upgrade stands | yes | T021 | WP05 |
| FR-004 consolidation entry points | yes | T027, T028 | WP06 |
| FR-005 design authoring retired | yes | T012, T022, T023 | WP03, WP05 |
| FR-006 create checks Charter definition | yes | T005 | WP01 |
| FR-007 retained behaviour keeps tests | yes | T001-T004, T006 | WP01 |
| FR-008 skills retired | yes | T007-T010 | WP02 |
| FR-009 CI, baselines, packaging | yes | T013, T014, T026 | WP03, WP05 |
| FR-010 records | yes | T031, T033, T034, T036-T038 | WP07, WP08 |
| FR-011 charter rule | yes | T032 | WP07 |
| FR-012 backstop error removed | yes | T030 | WP06 |
| FR-013 changelog | yes | T035 | WP07 |
| NFR-001 no regression | yes | all; T016-T019 | standing rules |
| NFR-002 removed tests recorded | yes | T015, T020 | WP03, WP04 |
| NFR-003 lint and types | standing rule | all | G1 |

**Charter Alignment Issues:** C1 (medium). It is resolved by choosing the PR branch name, and no artifact rule changes.

**Unmapped Tasks:** none.

**Metrics:**
- Total Requirements: 22 (13 FR, 3 NFR, 6 C); 4 success criteria
- Total Tasks: 38 subtasks in 8 work packages
- Coverage: 100% of FRs have at least one task
- Ambiguity Count: 0
- Duplication Count: 0
- Critical Issues Count: 0

**Issue-matrix heads-up:** the artifacts cite #8569, #8565, #8570, #5781, #5818, #7874 and #8382, and Wayfinder #150. Before approval, each bare reference needs an issue-matrix row or a context-only marker. #8569 gets an `addressed` row; the others get `not-applicable` or context markers.
