---
schema_version: 1
artifact_type: spec-kitty.analysis-report
command: /spec-kitty.analyze
mission_slug: core-consumes-only-01MA3P9W
mission_id: 01MA3P9WBX76V126GXP3PZ0XTM
generated_at: '2026-12-20T13:21:58.838901+00:00'
analyzer_agent: claude
input_artifacts:
  spec.md:
    path: .worktrees/core-consumes-only-01MA3P9W-coord/kitty-specs/core-consumes-only-01MA3P9W/spec.md
    sha256: bf049d1435b72a60d895ba4587db31c742dcf3be72542d1de1bcb656b875f15a
  plan.md:
    path: .worktrees/core-consumes-only-01MA3P9W-coord/kitty-specs/core-consumes-only-01MA3P9W/plan.md
    sha256: 468d5be0735d51cc18e46a16a768f8040e900599ec68f366ddf2b9c1a6cd91e7
  tasks.md:
    path: .worktrees/core-consumes-only-01MA3P9W-coord/kitty-specs/core-consumes-only-01MA3P9W/tasks.md
    sha256: bab64c679960ce7b4a3ef36f7611a86f182ae602544045ea6a84173c9bfb2ef4
  charter:
    path: .kittify/charter/charter.yaml
    sha256: d58f748015232674f41d64801e4e0f05f4b91771ac76b50a608eab48d6a42996
verdict: unknown
issue_counts:
  critical:
  low:
  high:
  info:
  medium:
findings: []
---

## Specification Analysis Report (v18, incremental over v17)

**Verdict: ready for WP05 review.** 0 critical, 0 high, 1 medium, 2 low, 1 info.

**Scope.** Planning commits since v17's record (`f54399e1d5`): `7270a0cdbe` (20 Dec RC9 integrity inputs and Forward Bearings §4 routed into WP06, WP10, WP11 Planning refresh sections), `fce2d8fe61` (Operator answer on WP10 orphaned generated copies: "Remove proven, keep rest"), and the WP05 evidence and tracer notes. Status and history commits are bookkeeping. Operator and Architect dispositions are not findings.

**What checks out.** The WP06 (archive member types, atomic extract), WP10 (FR-008 caveat, `.kittify/doctrine` fixture, ownership per surface with the Operator's deletion rule, #4893 window) and WP11 (recovery guidance, interview/synthesis stated loss) additions stay inside FR/NFR scope and the G constraint (no functionality beyond the release commitments); none adds a WP. The #811 drop and the #7121 principle (20 Dec dispositions) need no planning change; the closing report confirms #811's files are gone.

| ID | Severity | Finding | Resolution |
|---|---|---|---|
| X1 | medium | Override residue outside WP07's written scope: `config --show-origin` names `.kittify/overrides/templates`; the workflow registry searches `.kittify/overrides/workflows` | Routed to WP07 Planning refresh under ruling (b), with a stop-and-list rule |
| X2 | low | Other charter scenario features (governance-in-force, refuses-unsound-governance, share-governance-safely, charter-activation/*) may still drive removed commands; they run outside the per-PR matrix | WP05 review checks them; any still driving removed commands are retired like `charter.feature` |
| X3 | low | Two WP09-owned startup tests stay red (`test_startup_no_silent_agent_install.py`), as WP09's task file states | No action in WP05; WP09 DoD |
| X4 | info | Per-PR diff-cover is not a hard requirement (Operator, 20 Dec); measured at CI breadth 94% | Recorded in WP05 evidence; PR states it under Tests run |

## Next Actions

WP05 may move to for_review. WP07 carries X1.
