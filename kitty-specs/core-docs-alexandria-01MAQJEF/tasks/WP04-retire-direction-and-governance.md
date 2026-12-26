---
work_package_id: WP04
title: Retire superseded direction, product lines and governance pages; SDD as execution guidance
dependencies:
- WP02
- WP03
requirement_refs:
- FR-001
- FR-002
- FR-006
- FR-007
- FR-013
- NFR-001
- C-001
- C-004
- SC-001
- SC-003
planning_base_branch: main
merge_target_branch: main
branch_strategy: Planning artifacts for this mission were generated on main. During /spec-kitty.implement this WP may branch from a dependency-specific base, but completed changes must merge back into main unless the human explicitly redirects the landing branch.
subtasks:
- T015
- T016
- T017
- T018
- T019
- T020
phase: Phase 2 - Retirement
history:
- at: '2026-12-25T22:20:00Z'
  actor: system
  action: Prompt generated via /spec-kitty.tasks
agent_profile: curator-carla
authoritative_surface: docs/context/
create_intent: []
execution_mode: code_change
owned_files:
- docs/architecture/**
- docs/context/**
- docs/guides/**
- docs/development/how-to/**
- docs/api/**
- docs/README.md
- docs/retrospective-learning-loop.md
- .kittify/glossaries/spec_kitty_core.yaml
- site/legacy-redirects.json
- site/link-debt.json
- scripts/docs/retired_surface_landing.yaml
- tests/architectural/test_status_path_ordering_claims.py
- tests/architectural/test_no_dead_doctrine_paths.py
- tests/architectural/test_layer_rules.py
- tests/docs/test_docs_spelling_live.py
- tests/docs/test_dockitty_contract.py
- tests/docs/test_site_link_gates.py
role: implementer
tags: []
task_type: implement
tracker_refs: []
---

# Work Package Prompt: WP04 – Retire superseded direction, product lines and governance pages; SDD as execution guidance

## ⚡ Do This First: Load Agent Profile

Use the `/spk-charter-profile-load` skill to load the agent profile specified in the frontmatter, and behave according to its guidance before parsing the rest of this prompt.

- **Profile**: `curator-carla`
- **Role**: `implementer`
- **Agent/tool**: `claude`

---

## Objectives & Success Criteria

Live docs describe current Core only (FR-001, FR-002, FR-006, FR-007), and every live link and published route still resolves (FR-012, FR-013).

## Subtasks

### T015 — Product lines (D1)

- Retire `docs/context/product-lines.md`.
- Slim `docs/context/team-kitty.md` to its "sync is residue vocabulary" guard, with no product framing.
- Remove Build Kitty, Brain Kitty and Team Kitty as classifications from live docs. "Retired" history mentions may stay where they explain removed code.

### T016 — Superseded direction and ecosystem design

Retire:

- `docs/architecture/vision/`, both the living vision and the era visions;
- the landscape level of `00_landscape/`. Keep a short Core package and layer map as a derived view of the enforced pair (`tests/architectural/test_layer_rules.py` names the path, so keep the path);
- `diagrams/01_context` and `diagrams/02_containers` (keep `03_components`);
- `05_ownership_map.md`;
- the retired-banner architecture pages: `06_unified_charter_bundle`, `activation-ledger-and-charter-contract`, `charter-pack-usage-journey`, `charter-synthesis-drg`, `doctrine-kinds`, `doctrine-relationships`, `org-doctrine-layer`, `mission-type-resolution`, `governed-profile-invocation`, `profile-load-reliability`, `spdd-reasons`, `retrospective-learning-loop`, `charter-backend-service-future`, `host-surface-parity`, `calibration/`;
- the stubs `launch-readiness-future.md` and `docs/retrospective-learning-loop.md`.

Leave alone (C-001): `event-ledger-writers-and-readers.md`.

### T017 — Governance, glossary and guides (D3, Q-A)

- Retire `context/glossary-conventions.md`, `contextive-glossaries.md`, `practices-principles.md`, `charter-overview.md` and `governance-files.md`.
- Retire the retired-banner guides and how-tos:
  - `guides/how-to/governance/*`, except `connect-to-a-charter-service.md`;
  - `guides/tutorials/charter-governed-workflow.md`;
  - `development/how-to/create-a-doctrine-artifact.md`, `create-a-pack-skill.md`, `enable-the-internal-pack.md`, `sync-packs.md`;
  - `api/charter-commands.md`;
  - `guides/how-to/monitoring/use-dashboard.md`.
- Cut `context/charter.md` and `context/governance.md` down to the provider terms Core uses: `charter-service.json`, `CHARTER_*` states, the three situations and the provider seam. Five tests name `charter.md`; keep the path.
- Retire `.kittify/glossaries/spec_kitty_core.yaml` (Q-A). Verify that no reader exists first.

### T018 — SDD as execution guidance (FR-007)

Rewrite `context/spec-driven.md`:

- Core executes an authored undertaking from a supplied Mission Type definition.
- Methodology is authored in Open Packs; link it.
- Narrow "code is the source of truth" to "code describes the current state a change starts from". It is not architectural authority (debrief C.4).

### T019 — Links, hubs, redirects

- Repoint or remove live links to pages retired by WP02, WP03 and this WP. Use `git grep` plus the link gates.
- Update the section hubs and `docs/README.md`.
- Update `scripts/docs/retired_surface_landing.yaml` entries that name retired pages.
- Regenerate `site/legacy-redirects.json` with `python -m scripts.docs.site_redirects`, using WP01's fallback.
- Update `site/link-debt.json` only through its own tool, if one exists.

### T020 — Verify

```bash
uv run --frozen pytest tests/docs -q
uv run --frozen pytest tests/architectural/test_no_dead_src_path_literals.py tests/architectural/test_no_dead_doctrine_paths.py tests/architectural/test_status_path_ordering_claims.py tests/architectural/test_layer_rules.py tests/architectural/test_no_legacy_terminology.py tests/architectural/test_retired_charter_vocabulary.py -q
uv run --frozen python -m scripts.docs.site_redirects --check
(cd site && pnpm install --frozen-lockfile && pnpm build)
```

`tests/docs` is the owning subsystem's directory, so running it whole is allowed. It is not the architectural sweep.

## Branch Strategy

One Mission branch, landed as one PR. Planning base `main`; merge target `main`.

## Definition of Done

- No Retire item from the debrief's A–D remains, except those retained with a recorded reason.
- The redirect check passes, the site builds, and the listed gates pass.

## Risks

- AGENTS.md, CLAUDE.md and the charter name `team-kitty.md`, `00_landscape`, `05_ownership_map.md` and others. Those files are S1b-α's; list each such line for them and do not edit (C-001).
- If a dead-path gate scans AGENTS.md, retiring `05_ownership_map.md` may need S1b-α's line change first. Coordinate before landing.

## Reviewer Guidance

- Read the cut-down `charter.md` and `governance.md` against CLAUDE.md's "Governance is consumed" section.
- Read `spec-driven.md` against FR-007.
