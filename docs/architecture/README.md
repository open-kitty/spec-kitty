---
title: Architecture
description: 'Landing page and page index for docs/architecture/: what Core keeps here, where ecosystem architecture lives, the decay rule, and ADR locations.'
doc_status: active
kind: Hub
updated: '2026-12-25T00:00:00Z'
audience:
- profile: internal/system-architect
  guidance_text: Written for the System Architect reader.
related:
- architecture/diagrams/03_components
- architecture/00_landscape
---
# Architecture

This directory holds Core's own architecture: how the Spec Kitty CLI is built, the models
it enforces and the decisions recorded for it. Ecosystem architecture (vision, the
responsibilities of Core, Charter, Events and Open Packs, and the boundaries between them)
is held in Wayfinder ([`open-kitty/wayfinder`](https://github.com/open-kitty/wayfinder)),
not here. Retired pages are kept in Git history; retired ADRs are listed in
[`docs/adr/RETIRED.md`](../adr/RETIRED.md).

## Boundary rule (single source of truth)

| Surface | Holds | Authority |
|---|---|---|
| `docs/architecture/` + `docs/adr/` | **Core's decisions and models**: ADRs, the component view, the package and layer map, assessments | Changes are deliberate and reviewed |
| The rest of `docs/` | **Consumption**: tutorials, how-tos, reference, context | Reader-facing; narrates and links *up* to architecture |

- **Reader-facing docs link up; they never duplicate architecture narrative.** When the
  two overlap, architecture wins.
- **Direction is Wayfinder's.** Intended architecture and forward intent for the ecosystem
  live in Wayfinder; this directory does not keep a vision of its own.
- **Terminology lives in the glossary context pages** under [`docs/context/`](../context/README.md).
  Architecture docs *reference* glossary terms; they do not host a second glossary.
- **Module boundaries are owned by code, not prose.** The enforced pair (the
  `pyproject.toml` wheel package list plus `tests/architectural/test_layer_rules.py`)
  is the modularity source of truth; every module map in this directory is a derived view.

## Living pages and frozen history

- **Living** (describes Core now; not era-stamped): the package and layer map
  (`00_landscape/`), the component view (`diagrams/03_components/`), the implementation
  mapping (`04_implementation_mapping/`) and the topical explanation pages at the top of
  `docs/architecture/`.
- **Frozen history**: `docs/adr/<era>/`, dated, immutable decision records per era.
  Pages retired from this directory are preserved in Git history, not kept here.

### Decay rule (so the layout can't re-drift)

When a page stops being current, it is either rewritten to describe Core as it is, or
retired with `git rm` and its last revision cited where it is still needed. Git history is
the archive.

## Structure

| Path | Purpose |
|---|---|
| `docs/architecture/00_landscape/` | Core package and layer map (derived view of the enforced pair) |
| `docs/architecture/diagrams/03_components/` | Component view of Core (C4 level 3) |
| `docs/architecture/04_implementation_mapping/` | Where each architecture concept lives in the source tree |
| `docs/architecture/assessments/` | Code-as-a-crime-scene and similar assessments |
| `docs/adr/<era>/` | ADRs by era: `1.x/` to `4.x/` (see below) |
| `docs/context/audience/` | Persona catalog for architecture audiences |
| `docs/architecture/adr-template.md` | Shared ADR template used by all eras |

## ADR locations

ADRs are grouped into era folders under `docs/adr/<era>/`. The [ADR index](../adr/README.md)
lists them all.

- `docs/adr/1.x/`: 1.x-era decisions.
- `docs/adr/2.x/`: 2.x-era decisions (frozen).
- `docs/adr/3.x/`: 3.x-era decisions, through the start of the 4.0.0 cycle.
- ADRs for the 4.x line land in `docs/adr/4.x/`.

Older era folders remain authoritative for the decisions made in those eras; a later
ADR supersedes an earlier one explicitly, never by silence.

## C4 model

Core keeps the component level of the C4 model,
[`diagrams/03_components/README.md`](diagrams/03_components/README.md), hand-authored in
Markdown + Mermaid. The system context and container levels described the ecosystem around
Core; that view belongs to Wayfinder and was retired here.

## Creating a new ADR

Copy the shared template into the era folder for the current line:

```bash
cp docs/architecture/adr-template.md docs/adr/<era>/YYYY-MM-DD-N-your-decision.md
```

## Find ADRs

```bash
ls -1 docs/adr/*/ | sort
rg -n "Status:|Decision Outcome|Technical Story" docs/adr/
```

## Page index

Every page in `docs/architecture/`. These pages capture design rationale and models; they are working engineering material rather than end-user documentation.

### Structure of Core

- [Core package and layer map](00_landscape/README.md) — Core's packages and their import direction, derived from the enforced pair.
- [Architecture Diagrams](diagrams/README.md) — the diagrams kept for Core.
- [Diagrams: Components](diagrams/03_components/README.md) — C4 level 3.
- [Implementation Mapping](04_implementation_mapping/README.md) — where each architecture concept lives in the source tree.
- [Core Code Patterns Applied in the Codebase](04_implementation_mapping/code-patterns.md) — recurring implementation idioms mapped to components.

### Explanations

- [Explanation](explanation-index.md) — the Divio "understanding-oriented" hub for this section.
- [Spec-driven development](spec-driven-development.md) — the core methodology.
- [Mission system](mission-system.md) — how missions and work packages relate.
- [Execution lanes](execution-lanes.md) — the lane-based parallel execution model.
- [Git worktrees](git-worktrees.md) — what worktrees share and keep separate.
- [Git workflow: who does what](git-workflow.md) — infrastructure git vs content git.
- [Multi-agent orchestration](multi-agent-orchestration.md) — coordinating work across agents.
- [Kanban workflow](kanban-workflow.md) — the nine lanes and their transitions.
- [Mission transition gates](mission-gates.md) — the declarative, asset-backed, trust-gated model for the checks that guard lane transitions.
- [The acceptance scenario contract](acceptance-scenario-contract.md) — how scenarios link to product promises by identifier only, the per-PR scenario check, and the nightly evidence bundle.
- [The runtime loop](runtime-loop.md) — how `spec-kitty next` inverts control.
- [AI agent architecture](ai-agent-architecture.md) — how Spec Kitty stays agent-agnostic across the 18 supported agents.
- [Why the Divio documentation system?](divio-documentation.md) — tutorials/how-to/reference/explanation mapping.
- [Documentation Mission Guide](documentation-mission.md) — the Documentation Kitty mission.
- [The Artifact Placement Seam](artifact-placement-seam.md) — the layer model deciding which physical tree a mission artifact resolves to, and where callers bypass it.
- [Post-merge partition authority](post-merge-partition-authority.md) — one model for the write half (which bytes win per artifact on squash) and the read half (which surface a post-merge reader trusts).
- [Branch-target routing](branch-target-routing.md) — which git branch receives each type of change.
- [WP runtime-state eviction](wp-runtime-state-eviction.md) — evicting runtime-mutable state into the event log.

### Status, trail & workflow models

- [Status model (operator reference)](status-model.md) — the append-only event-log lane state machine, the `--mission` selector, and `mission_id` ULID identity.
- [Event ledger writers and readers](event-ledger-writers-and-readers.md) — every event log core writes and reads today, the target the event ADRs set, and the cited gap table.
- [Trail model](trail-model.md) — how every standalone dispatch writes an auditable JSONL trail for accountability and provenance.
- [Host-surface parity matrix](host-surface-parity.md) — how each supported host surface teaches the governance-injection contract, with per-surface parity status.
- [Spec Kitty mission workflow (canonical authority)](spec-kitty-mission-workflow.md) — the nine-phase end-to-end mission workflow and the focused-PR path.

### Assessments

- [Code as a Crime Scene — High-Level Overview](assessments/code-as-a-crime-scene-overview.md) — pedagogical overview of the CaaCS auditing technique.

### Templates & reference

- [ADR template](https://github.com/open-kitty/spec-kitty/blob/main/docs/architecture/adr-template.md) — the shared ADR authoring template used by all eras (kept in the repository, not published on the site).
- [Pip vs pipx vs uv](pip-vs-pipx-vs-uv.md) — which installer to use for the Spec Kitty CLI.

### Kept so old links resolve

- [Launch-readiness behavior (archived)](launch-readiness-future.md) — stub; the repository README still links it.

## See also

- [Documentation home](../README.md)
- [Architecture Decision Records](../adr/README.md)
- [Retired ADRs](../adr/RETIRED.md)
