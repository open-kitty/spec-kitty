---
schema_version: 1
artifact_type: spec-kitty.analysis-report
command: /spec-kitty.analyze
mission_slug: authored-states-and-asset-guards-01MAPJKZ
mission_id: 01MAPJKZB214Z9QNQND5MAZMGB
generated_at: '2026-12-26T16:04:20.747555+00:00'
analyzer_agent: unknown
input_artifacts:
  spec.md:
    path: .worktrees/authored-states-and-asset-guards-01MAPJKZ-coord/kitty-specs/authored-states-and-asset-guards-01MAPJKZ/spec.md
    sha256: 1abeca47acc4977397adcc2b09bce6f59e1de76e15fb9e531cd7b71763741c3c
  plan.md:
    path: .worktrees/authored-states-and-asset-guards-01MAPJKZ-coord/kitty-specs/authored-states-and-asset-guards-01MAPJKZ/plan.md
    sha256: b0dbef95f762c39f23db2557cc51dd9c863f94a9f52ad05e9a12985ceb9de2a9
  tasks.md:
    path: .worktrees/authored-states-and-asset-guards-01MAPJKZ-coord/kitty-specs/authored-states-and-asset-guards-01MAPJKZ/tasks.md
    sha256: 843bd23fa702429028efca36be73805034cc4edc0e372bf9c1d7e2d326969ee2
  charter:
    path: .kittify/charter/charter.yaml
    sha256: d58f748015232674f41d64801e4e0f05f4b91771ac76b50a608eab48d6a42996
verdict: ready
issue_counts:
  critical: 0
  low: 7
  high: 0
  medium: 0
  info: 0
findings:
- id: C1
  severity: low
  category: charter
  summary: The charter still says the CLI never launches the read service, until WP14 amends it with the Operator-approved wording. WP05 onward depend on WP14, so no code runs ahead of the amendment.
- id: S1
  severity: low
  category: style
  summary: WP prompts are below the 200-line target; they are dense rather than thin.
- id: A1
  severity: low
  category: governance-departure
  summary: 'WP17: authority never blocks for now (Operator ruling 26 Dec 2026, DM 01MARP9T6N420K2ANDKEMJ41ED): an unqueryable named source or a down provider is reported and the move goes through as asserted. A recorded transitional departure from ADR-0097 d5 / Keystone D7, retired with the first real resolver; AUTHORITY_NOT_HELD is exercised only through a test resolver until then. Force does not bypass authority (DM 01MARP9XKE14B02Z3YSTZFY29G).'
- id: O2
  severity: low
  category: ownership
  summary: WP16 and WP17 make out-of-map edits to files owned by approved WPs (WP02, WP03, WP04, WP11) and by WP09 and WP05; dependencies serialise them (WP11 -> WP16 -> WP17 -> WP05; WP09 follows WP01 -> WP16).
- id: R1
  severity: low
  category: sequencing
  summary: 'Events 13 readiness amendment (Operator rulings 26 Dec 2026, DMs 01MASGBG66, 01MASGBMSB, 01MASGBS5M, 01MASGBXV8, 01MASGC2E0, 01MASGC7MC): WP18 (T038, T041, T086) lands on Events 12 ahead of WP05; WP05 takes T039, T040, the 13 payload builders (T087), the meta.json status_ledger marker (T088) and the kitty-events/ guards (T089); WP15 retires MissionNextInvoked and ProjectInitialized (T090) and depends on WP07; WP10 depends on WP15. Events items still open: #428, #429, #431, #432, #434, no 13.0.0 or service release, SNAPSHOT contracts.'
- id: A2
  severity: low
  category: ambiguity
  summary: 'FR-020: the served actor is {tool, role, profile}. Whether a role difference alone separates two actors is not ruled; implementer and reviewer roles differ by construction. Until ruled, role does not separate on its own (WP06 T032 asks before deciding).'
- id: A3
  severity: low
  category: ambiguity
  summary: FR-004 keys a closed Mission on the meta.json marker; the manual carry-forward route (WP12 T058b, DM 01MAQSHQMJ) does not yet say how a carried Mission gets the marker. WP12 must state it once WP05/WP07 fix the CLI route.
---

## Specification Analysis Report (re-run after remediation; re-recorded after the 26 Dec amendments: WP16, WP17, FR-016 to FR-019, the authority record folded into WP05; then the rulings "Never block for now" and "Force doesn't bypass"; then the Events 13 readiness amendment: WP18, FR-020, the meta.json marker, #434)

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| C1 | Charter | LOW | charter.md:427-430; WP14 | The charter conflict is resolved by plan: WP14 applies the Operator-approved amendment (25 Dec 2026), and WP05 depends on WP14. | Land WP14 before WP05. |
| S1 | Style | LOW | tasks/WP*.md | Prompts are below the size target. | None. |
| A1 | Governance departure | LOW | spec FR-017, FR-018; WP17 T081, T082 | Authority never blocks for now: an unqueryable named source (notice `AUTHORITY_SOURCE_UNAVAILABLE`) or a down provider (`on_unavailable` handling) lets the move go through as asserted, departing transitionally from ADR-0097 d5 / Keystone D7 (DM 01MARP9T6N420K2ANDKEMJ41ED). Force does not bypass authority (DM 01MARP9XKE14B02Z3YSTZFY29G). | None now; retire the departure with the first real resolver, when `AUTHORITY_NOT_HELD` becomes live. |
| O2 | Ownership | LOW | WP16, WP17 out-of-map lists | Edits to files of approved and planned WPs. | Kept serial by dependencies; each edit is recorded in the WP history. |
| R1 | Sequencing | LOW | tasks.md; WP05, WP08, WP10, WP15, WP18 | The readiness audit found WP05's pin bump would break Core at import (B1). Operator ruling "Prep WP now + fold into WP05" (DM 01MASGBG66E2PQ8TDJQJJKMH5D): WP18 (T038, T041, T086) lands on Events 12; WP05 takes T039, T040 and the payload builders (T087), plus the status_ledger marker (T088, DM 01MASGBXV8RNGBYRT2MYCZR486) and the kitty-events/ guards (T089). Unowned files assigned (B6). Open Events items recorded in the briefs: #428 unmerged, #429 no PR, #431, #432, #434, no release, SNAPSHOT contracts. | Start WP18 now; WP05 waits for the release, which now also carries #434. |
| A2 | Ambiguity | LOW | spec FR-020; WP06 T032 | The served actor has no model (DM 01MASGBS5MJAZFXC1VDHY892CD). Whether a role difference alone separates two actors is not ruled. | Operator ruling before WP06 implements T032; until then role does not separate on its own. |
| A3 | Ambiguity | LOW | spec FR-004; WP12 T058b | A Mission carried forward by hand (DM 01MAQSHQMJ7TT3W42471YFXB33) needs the meta.json marker to be read; the route does not yet say how it gets one. | Decide with WP05/WP07's CLI route; WP12 documents it. |

Resolved since the first run:
- **C1 and C2:** WP14 amends the charter, the ADR and AGENTS.md. The Operator approved the wording, and the Events WPs depend on WP14.
- **I1:** `contracts/status-row.md` now describes reads and writes through the service clients.
- **I2:** plan IC-02 now states C-008.
- **I3:** research R-3 now says the anomalies are served by the read service.
- **G1:** every WP runs the specimen matrix before `for_review` and records the result.
- **O1:** WP05 depends on WP04.
- **A1 (former ambiguity):** settled by the Operator's "Never block for now" ruling; the implementer no longer has to stop and ask about provider-unavailable versus D7.

**Coverage:** every FR, NFR and SC maps to at least one task (FR-016: WP16; FR-017, FR-018, SC-006: WP17; FR-019: WP05 T085, WP15; FR-020: WP06, WP12; FR-003, FR-009: WP18, WP05, WP08; C-003: WP17). 20 requirements (FR and NFR), 90 tasks, 18 WPs. No unmapped tasks.

**Metrics:**
- Total requirements: 20
- Total tasks: 90
- Coverage: 100%
- Ambiguity count: 2
- Duplication count: 0
- Critical issues: 0

### Next Actions

Proceed to implementation. WP01, WP02, WP03, WP04, WP11, WP14, WP16 and WP17 are approved. WP18 can start now, on Events 12. WP05 onward wait for WP18 and the joint Events 13.0.0 release, which now carries spec-kitty-events #429 and #434. Raise A2 with the Operator before WP06 implements T032.
