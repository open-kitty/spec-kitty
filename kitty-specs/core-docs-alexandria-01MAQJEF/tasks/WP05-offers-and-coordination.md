---
work_package_id: WP05
title: Offers to owners and coordination record
dependencies:
- WP02
- WP03
- WP04
requirement_refs:
- FR-014
- FR-015
- C-006
- SC-005
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
subtasks:
- T021
- T022
phase: Phase 3 - Capital to owners
history:
- at: '2026-12-25T22:20:00Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: curator-carla
authoritative_surface: kitty-specs/core-docs-alexandria-01MAQJEF/
create_intent:
- kitty-specs/core-docs-alexandria-01MAQJEF/offers.md
execution_mode: planning_artifact
owned_files:
- kitty-specs/core-docs-alexandria-01MAQJEF/offers.md
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP05 – Offers to owners and coordination record

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `curator-carla`
- **Role**: `implementer`
- **Agent/tool**: `claude`

---

## Objectives & Success Criteria

Capital reaches its owners (FR-014), and the Wayfinder deliverable (FR-015) and coordination outcomes are on record.

- `offers.md` holds one offer each for open-kitty/spec-kitty-charter, open-kitty/open-packs and open-kitty/spec-kitty-events. Each offer lists the retired paths relevant to that owner, cited at the Mission base `open-kitty/spec-kitty@e1ff192f:<path>`, with one line on why each may be useful. Each is phrased as an offer, not a transplant (D3, C-002).
  - **Charter**: the F2 charter, DRG and activation ADRs; the retired-banner architecture pages.
  - **Open Packs**: the doctrine-kind and pack ADRs; the methodology content of the old `spec-driven.md`.
  - **Events**: ADRs `10-22-1` and `10-27-1`; `plans/events-domain-move/`.
- Posting each offer as an issue in its repository is an outward action. Ask the Operator through AskUserQuestion; record the issue links after posting.
- `offers.md` also records:
  - the Wayfinder reconciliation PR link (FR-015);
  - the S1b-α outcome for the AGENTS.md and charter lines;
  - the Ghost Protocol boundary.

## Subtasks

### T021 — Offers

Draft the three offers from the RETIRED.md rows and the WP03/WP04 retirement lists.

### T022 — Coordination record

Record the Wayfinder PR link, the S1b-α answer and the lines they own, and the Ghost Protocol boundary.

## Branch Strategy

One Mission branch, landed as one PR. Planning base `main`; merge target `main`.

## Definition of Done

`offers.md` is complete, with links for whatever was posted and the Operator's decision on anything not posted.
