---
schema_version: 1
artifact_type: spec-kitty.analysis-report
command: /spec-kitty.analyze
mission_slug: authored-states-and-asset-guards-01MAPJKZ
mission_id: 01MAPJKZB214Z9QNQND5MAZMGB
generated_at: '2026-12-26T10:00:41.522513+00:00'
analyzer_agent: unknown
input_artifacts:
  spec.md:
    path: .worktrees/authored-states-and-asset-guards-01MAPJKZ-coord/kitty-specs/authored-states-and-asset-guards-01MAPJKZ/spec.md
    sha256: 7b286c7cc7c5c328c307dc8714be572902d9f56909bdaee2108c579c86da95f0
  plan.md:
    path: .worktrees/authored-states-and-asset-guards-01MAPJKZ-coord/kitty-specs/authored-states-and-asset-guards-01MAPJKZ/plan.md
    sha256: 8fb61df0141749ff53f763637255a3a23701aaf4edeff1cbc4cb6359ded3ba5c
  tasks.md:
    path: .worktrees/authored-states-and-asset-guards-01MAPJKZ-coord/kitty-specs/authored-states-and-asset-guards-01MAPJKZ/tasks.md
    sha256: 0efcc0ff369ee975892ad59137d12b1e0861762873a69d7959bb80a3d5171e39
  charter:
    path: .kittify/charter/charter.yaml
    sha256: d58f748015232674f41d64801e4e0f05f4b91771ac76b50a608eab48d6a42996
verdict: ready
issue_counts:
  low: 4
  high: 0
  medium: 0
  critical: 0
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
---

## Specification Analysis Report (re-run after remediation; re-recorded after the 26 Dec amendments: WP16, WP17, FR-016 to FR-019, the authority record folded into WP05; then the rulings "Never block for now" and "Force doesn't bypass")

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| C1 | Charter | LOW | charter.md:427-430; WP14 | The charter conflict is resolved by plan: WP14 applies the Operator-approved amendment (25 Dec 2026), and WP05 depends on WP14. | Land WP14 before WP05. |
| S1 | Style | LOW | tasks/WP*.md | Prompts are below the size target. | None. |
| A1 | Governance departure | LOW | spec FR-017, FR-018; WP17 T081, T082 | Authority never blocks for now: an unqueryable named source (notice `AUTHORITY_SOURCE_UNAVAILABLE`) or a down provider (`on_unavailable` handling) lets the move go through as asserted, departing transitionally from ADR-0097 d5 / Keystone D7 (DM 01MARP9T6N420K2ANDKEMJ41ED). Force does not bypass authority (DM 01MARP9XKE14B02Z3YSTZFY29G). | None now; retire the departure with the first real resolver, when `AUTHORITY_NOT_HELD` becomes live. |
| O2 | Ownership | LOW | WP16, WP17 out-of-map lists | Edits to files of approved and planned WPs. | Kept serial by dependencies; each edit is recorded in the WP history. |

Resolved since the first run:
- **C1 and C2:** WP14 amends the charter, the ADR and AGENTS.md. The Operator approved the wording, and the Events WPs depend on WP14.
- **I1:** `contracts/status-row.md` now describes reads and writes through the service clients.
- **I2:** plan IC-02 now states C-008.
- **I3:** research R-3 now says the anomalies are served by the read service.
- **G1:** every WP runs the specimen matrix before `for_review` and records the result.
- **O1:** WP05 depends on WP04.
- **A1 (former ambiguity):** settled by the Operator's "Never block for now" ruling; the implementer no longer has to stop and ask about provider-unavailable versus D7.

**Coverage:** every FR, NFR and SC maps to at least one task (FR-016: WP16; FR-017, FR-018, SC-006: WP17; FR-019: WP05 T085, WP15; C-003: WP17). 19 requirements (FR and NFR), 85 tasks, 17 WPs. No unmapped tasks.

**Metrics:**
- Total requirements: 19
- Total tasks: 85
- Coverage: 100%
- Ambiguity count: 0
- Duplication count: 0
- Critical issues: 0

### Next Actions

Proceed to implementation. WP02, WP03, WP04, WP11 and WP14 are approved. WP16 can start now, then WP17 (Charter rc.12 is released) and WP01 (Open Packs v0.5.0 is released; it waits for WP16). WP05 onward wait for the joint Events 13.0.0 release, which now carries spec-kitty-events #429.
