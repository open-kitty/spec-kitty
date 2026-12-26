---
schema_version: 1
artifact_type: spec-kitty.analysis-report
command: /spec-kitty.analyze
mission_slug: authored-states-and-asset-guards-01MAPJKZ
mission_id: 01MAPJKZB214Z9QNQND5MAZMGB
generated_at: '2026-12-26T08:04:08.954754+00:00'
analyzer_agent: unknown
input_artifacts:
  spec.md:
    path: .worktrees/authored-states-and-asset-guards-01MAPJKZ-coord/kitty-specs/authored-states-and-asset-guards-01MAPJKZ/spec.md
    sha256: 8ace08fb7d9fb3a1a556cb938e73ad0db6359d79e239cd61d881fe741823617b
  plan.md:
    path: .worktrees/authored-states-and-asset-guards-01MAPJKZ-coord/kitty-specs/authored-states-and-asset-guards-01MAPJKZ/plan.md
    sha256: 214a105d2b7014eedde3bfae6cfe711cc11d05da2f765b562e77d77105b635a6
  tasks.md:
    path: .worktrees/authored-states-and-asset-guards-01MAPJKZ-coord/kitty-specs/authored-states-and-asset-guards-01MAPJKZ/tasks.md
    sha256: 05e87e705cdabc855cbb035196432e075c16faeb52b17e09eb867232344db89b
  charter:
    path: .kittify/charter/charter.yaml
    sha256: d58f748015232674f41d64801e4e0f05f4b91771ac76b50a608eab48d6a42996
verdict: ready
issue_counts:
  low: 4
  medium: 0
  critical: 0
  high: 0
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
  category: ambiguity
  summary: "WP17: a governed project whose Charter provider is unavailable keeps the seam's existing on_unavailable handling for authority-requiring moves; under 'report' that may let such a move proceed as asserted with the gap stated. WP17 tells the implementer to stop and ask if this disagrees with Keystone D7."
- id: O2
  severity: low
  category: ownership
  summary: WP16 and WP17 make out-of-map edits to files owned by approved WPs (WP02, WP03, WP04, WP11) and by WP09 and WP05; dependencies serialise them (WP11 -> WP16 -> WP17 -> WP05; WP09 follows WP01 -> WP16).
---

## Specification Analysis Report (re-run after remediation; re-recorded after the 26 Dec amendment: WP16, WP17, FR-016 to FR-019, the authority record folded into WP05)

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| C1 | Charter | LOW | charter.md:427-430; WP14 | The charter conflict is resolved by plan: WP14 applies the Operator-approved amendment (25 Dec 2026), and WP05 depends on WP14. | Land WP14 before WP05. |
| S1 | Style | LOW | tasks/WP*.md | Prompts are below the size target. | None. |
| A1 | Ambiguity | LOW | spec FR-017; WP17 T081 | Provider-unavailable versus a named source that is unavailable, under `on_unavailable: report`. | Implementer stops and asks if the seam's handling disagrees with D7. |
| O2 | Ownership | LOW | WP16, WP17 out-of-map lists | Edits to files of approved and planned WPs. | Kept serial by dependencies; each edit is recorded in the WP history. |

Resolved since the first run:
- **C1 and C2:** WP14 amends the charter, the ADR and AGENTS.md. The Operator approved the wording, and the Events WPs depend on WP14.
- **I1:** `contracts/status-row.md` now describes reads and writes through the service clients.
- **I2:** plan IC-02 now states C-008.
- **I3:** research R-3 now says the anomalies are served by the read service.
- **G1:** every WP runs the specimen matrix before `for_review` and records the result.
- **O1:** WP05 depends on WP04.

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
