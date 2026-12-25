---
schema_version: 1
artifact_type: spec-kitty.analysis-report
command: /spec-kitty.analyze
mission_slug: authored-states-and-asset-guards-01MAPJKZ
mission_id: 01MAPJKZB214Z9QNQND5MAZMGB
generated_at: '2026-12-25T20:34:32.659206+00:00'
analyzer_agent: unknown
input_artifacts:
  spec.md:
    path: .worktrees/authored-states-and-asset-guards-01MAPJKZ-coord/kitty-specs/authored-states-and-asset-guards-01MAPJKZ/spec.md
    sha256: ebe2b3726d0458e8aa357ae020c5b0e31a188e218bcc90a69effa398e6b63dfd
  plan.md:
    path: .worktrees/authored-states-and-asset-guards-01MAPJKZ-coord/kitty-specs/authored-states-and-asset-guards-01MAPJKZ/plan.md
    sha256: fdc5e725b575d5554866d4b8ef99acf2f417b14f59c7fcec695c17a6f023fb2d
  tasks.md:
    path: .worktrees/authored-states-and-asset-guards-01MAPJKZ-coord/kitty-specs/authored-states-and-asset-guards-01MAPJKZ/tasks.md
    sha256: 972ef06df570973ca016c7af56719e490b506387b5399866db6ef37ec010991a
  charter:
    path: .kittify/charter/charter.yaml
    sha256: d58f748015232674f41d64801e4e0f05f4b91771ac76b50a608eab48d6a42996
verdict: blocked
issue_counts:
  high: 1
  medium: 4
  low: 1
  critical: 2
  info: 0
findings:
- id: C1
  severity: critical
  category: charter
  summary: Charter (External Contract Packages) says the CLI never launches the read service; FR-001 and IC-08 route every read through it.
- id: C2
  severity: critical
  category: charter
  summary: Charter keeps write_service_protocol and kernel.locks on Core's client side; WP05 replaces the protocol with the generated client, and the ledger lock moves to Events (C-008).
- id: I1
  severity: high
  category: inconsistency
  summary: contracts/status-row.md says Core reads through diary.parse_diary/reduce_parsed in-process; FR-001 and DM 01MAQ93ANZXV38N132XNQ5M67K require the read service.
- id: I2
  severity: medium
  category: inconsistency
  summary: plan.md IC-02 still lists commit and placement on the coordination branch as Core's (R-4), superseded by C-008.
- id: I3
  severity: medium
  category: inconsistency
  summary: research.md R-3 says Core reads the anomalies the fold reports, in-process wording that predates the read-service ruling.
- id: G1
  severity: medium
  category: coverage
  summary: FR-011 asks for the specimen matrix to be re-run at each WP; tasks assign only the harness (WP01) and a final run (WP13).
- id: O1
  severity: medium
  category: sequencing
  summary: WP04 (T020) edits WP05-owned transition files without a dependency between them; parallel lanes can conflict.
- id: S1
  severity: low
  category: style
  summary: WP prompts average about 170 lines, below the 200-line target; they are dense rather than thin.
---

## Specification Analysis Report

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| C1 | Charter | CRITICAL | charter.md:427; spec FR-001; plan IC-08; WP05 T024, WP06 | The charter says the read service is pinned for CI conformance only and the CLI never launches it. S1b-α launches it and reads through it (Operator rulings, 25 Dec). | Amend the charter (Operator-confirmed) **before** WP05/WP06 land. Move T066's charter part to an early planning WP that WP05 depends on. |
| C2 | Charter | CRITICAL | charter.md:428-430; WP05 T026; spec C-008 | The charter lists `write_service_protocol` and `kernel.locks` as what stays in Core on the client side. WP05 replaces the protocol shapes with the generated client, and the ledger lock becomes the service's. | Same charter amendment as C1. Reword the client-side list to the generated clients and the launcher. |
| I1 | Inconsistency | HIGH | contracts/status-row.md:6 | Says reads go in-process through `diary.parse_diary`. This contradicts FR-001's read half and IC-08. | Rewrite to the read-service routes and error mapping (data-model, IC-08). |
| I2 | Inconsistency | MEDIUM | plan.md:159 | The IC-02 risk about coordination-branch placement is stale after C-008. | Replace it with "Core does no git work for status (C-008)". |
| I3 | Inconsistency | MEDIUM | research.md R-3 | The anomalies wording assumes an in-process fold. | Say the anomalies are served by the read service's WP history. |
| G1 | Coverage | MEDIUM | spec FR-011; tasks WP01, WP13 | The per-WP matrix rerun is not assigned. | Add a matrix-rerun step to every WP's Definition of Done (history note). |
| O1 | Sequencing | MEDIUM | WP04 T020; WP05 owned files | Overlapping edits without ordering. | Make WP05 depend on WP04, so WP05 rebases over WP04's ordering change. |
| S1 | Style | LOW | tasks/WP*.md | Prompts are below the size target. | No change needed. |

**Coverage Summary Table:**

| Requirement Key | Has Task? | Task IDs | Notes |
|-----------------|-----------|----------|-------|
| FR-001 rows-with-definition-via-services | yes | T023–T028, T029–T033 | |
| FR-002 lift-events-12-limits | yes | T039, T025 | |
| FR-003 no-events-vocabulary | yes | T038–T043 | |
| FR-004 refuse-closed-missions | yes | T029, T035, T037 | |
| FR-005 absence-means-none | yes | T044–T048 | |
| FR-006 asset-guards-guard1 | yes | T006–T010, T017–T022 | |
| FR-007 execution-grant | yes | T011–T016 | |
| FR-008 notices | yes | T054–T057 | |
| FR-009 core-owned-rules | yes | T041 | |
| FR-010 pins-and-release-notes | yes | T023, T058–T061 | |
| FR-011 specimen-fixture-and-matrix | partial | T001–T005, T065 | G1 |
| FR-015 wp-creation-any-step | yes | T049–T053 | |
| NFR-001/002/003 | yes | T022, T037, T063; T010; T064 | |

**Charter Alignment Issues:** C1, C2. They need a charter amendment, which the Operator confirms, sequenced before the Events work packages.

**Unmapped Tasks:** none.

**Metrics:**
- Total requirements: 15 (12 FR, 3 NFR)
- Total tasks: 66
- Coverage: 100% with at least one task (FR-011 partial)
- Ambiguity count: 0
- Duplication count: 0
- Critical issues: 2

### Next Actions

- Resolve C1 and C2 before implementation: put the charter amendment in an early planning work package, and confirm its wording with the Operator.
- Fix I1, I2 and I3 in the planning artifacts.
- Add the per-WP matrix rerun (G1) and the WP05→WP04 dependency (O1).
- Re-run `/spec-kitty.analyze` after the edits.
