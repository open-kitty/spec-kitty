---
schema_version: 1
artifact_type: spec-kitty.analysis-report
command: /spec-kitty.analyze
mission_slug: lifecycle-consumption-and-legality-01MAMSVZ
mission_id: 01MAMSVZ4XP1GTZAADT9H3AHYD
generated_at: '2026-12-24T20:18:38.185296+00:00'
analyzer_agent: claude
input_artifacts:
  spec.md:
    path: .worktrees/lifecycle-consumption-and-legality-01MAMSVZ-coord/kitty-specs/lifecycle-consumption-and-legality-01MAMSVZ/spec.md
    sha256: c0d74235272a632f25bc5e48965bad5d96a944a1bc5fbc2c59c66a3db793e054
  plan.md:
    path: .worktrees/lifecycle-consumption-and-legality-01MAMSVZ-coord/kitty-specs/lifecycle-consumption-and-legality-01MAMSVZ/plan.md
    sha256: 991871f2ff2b9b63e6827f309b82d8d37383ef506e212d7dba34f75522006c24
  tasks.md:
    path: .worktrees/lifecycle-consumption-and-legality-01MAMSVZ-coord/kitty-specs/lifecycle-consumption-and-legality-01MAMSVZ/tasks.md
    sha256: e98c97dd8752e8430031eb67794853c913f778ac8615a01a83741a3727a7b4a7
  charter:
    path: .kittify/charter/charter.yaml
    sha256: d58f748015232674f41d64801e4e0f05f4b91771ac76b50a608eab48d6a42996
verdict: ready
issue_counts:
  high: 0
  medium: 4
  critical: 0
  low: 2
  info: 0
findings:
- id: I1
  severity: medium
  category: inconsistency
  summary: FR-002 names the refusal code LIFECYCLE_STATES_NOT_RECORDABLE; C-005, plan D8 and WP01/WP02 use LIFECYCLE_NOT_RECORDABLE.
- id: I2
  severity: medium
  category: inconsistency
  summary: FR-005 says no source file selects behaviour by a step id; plan D5 keeps analyze/tasks/accept step-id keying as a named residual (#8447).
- id: I3
  severity: medium
  category: inconsistency
  summary: "US3 and FR-002 still speak of asset guards 'from an untrusted pack'; C-006 refuses every asset: guard in S1."
- id: D1
  severity: medium
  category: charter
  summary: Plan D2 keeps two integrity checks keyed on incumbent state names (REVIEW_REF_REQUIRED_EDGES, review_result on exits from in_review) for lifecycle Missions.
- id: U1
  severity: low
  category: underspecification
  summary: WP05 says builtins other than transition-context-complete and review-ref are refused on step transitions, but names no refusal code; WP01 owns the loader that refuses.
- id: U2
  severity: low
  category: underspecification
  summary: legacy_interpretation() is used by WP01 (code_producing) and owned by WP04; the seam is described in both prompts but its signature is not fixed in either.
---

## Specification Analysis Report

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| I1 | Inconsistency | MEDIUM | spec.md FR-002; spec.md C-005; plan.md D8; tasks/WP01, WP02 | Two names for one refusal code. | Use `LIFECYCLE_NOT_RECORDABLE` everywhere; the implementer follows C-005 and the plan, which are later and more specific. |
| I2 | Inconsistency | MEDIUM | spec.md FR-005; plan.md D5; tasks/WP06 | FR-005 is stated more broadly than the plan delivers. | Read FR-005 as covering WP iteration and step completion. The analyze/tasks/accept keying is the named residual #8447, with a code comment (WP06). |
| I3 | Inconsistency | MEDIUM | spec.md US3, FR-002; spec.md C-006 | The trust wording predates C-006. | C-006 governs: every `asset:` guard is refused in S1 with `GUARD_ASSET_UNSUPPORTED`. |
| D1 | Charter alignment | MEDIUM | plan.md D2; tasks/WP04 | Integrity checks keyed on state names survive for lifecycle Missions. | Acceptable in S1: C-005 restricts recordable states to the nine, so the names always exist. Tracked for S4/S5, where they move to facts. Keep the checks in one place, and have WP04 name them in a comment. |
| U1 | Underspecification | LOW | tasks/WP05; tasks/WP01 | The refusal code for an unsuitable step guard is not named. | WP01 adds `GUARD_NOT_APPLICABLE_TO_STEP`; WP05 relies on it. |
| U2 | Underspecification | LOW | tasks/WP01; tasks/WP04 | The cross-WP signature is not fixed. | WP01 lands `legacy_interpretation(definition: MissionDefinition) -> RecordedLifecycle | None` in `lifecycle_definition.py`; WP04 evolves its body. |

**Coverage Summary Table:**

| Requirement Key | Has Task? | Task IDs | Notes |
|-----------------|-----------|----------|-------|
| FR-001 | Yes | WP01, WP02 | Loader and record; Charter route |
| FR-002 | Yes | WP01, WP02 | Refusals by name; see I1 and I3 |
| FR-003 | Yes | WP04, WP06 | Legality; activity |
| FR-004 | Yes | WP03 | Builtins; C-007 |
| FR-005 | Yes | WP05, WP06 | See I2 |
| FR-006 | Yes | WP05 | Transition only (Operator, 24 Dec 2026) |
| FR-007 | Yes | WP01 | Upgrade guide and changelog |
| NFR-001 | Yes | WP01 | Refusal fixtures |
| NFR-002 | Yes | WP04, WP06 | Legacy ratchets |
| SC-001..003 | Yes | WP06 (with WP04's control) | Journeys and positive control |

**Charter Alignment Issues:** D1 (medium; accepted with tracking).

**Unmapped tasks:** none.

**Metrics:** 7 functional and 2 non-functional requirements; 6 work packages; requirement coverage 100%; 0 critical, 0 high, 4 medium, 2 low.

## Next Actions

No critical or high finding blocks implementation. The medium findings are resolved by the recommendations above, which the work package prompts follow through C-005, C-006 and plan D5. The orchestrator gives these recommendations to the implementers; the spec is not edited, since analyze is non-remediating.
