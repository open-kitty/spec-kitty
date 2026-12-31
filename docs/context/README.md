---
title: Context
description: "Context section landing page: Spec Kitty's glossary contexts, the audience persona catalog, and how Core consumes governance from Charter."
doc_status: active
kind: Hub
updated: '2026-12-25T00:00:00Z'
audience:
- profile: internal/system-architect
  guidance_text: Start here to find the glossary context or persona page that owns a term.
---
# Context

This is where Spec Kitty's shared vocabulary lives: the glossary contexts, the
audience/persona catalog used across the docs, and the terms for how Core consumes
governance from Charter.

- **Glossary contexts** (`*.md`) — canonical terminology per bounded context. They are
  the source `scripts/generate_contextive_glossaries.py` reads to generate the
  Contextive IDE glossaries under `src/specify_cli/.contextive/`.
- **`audience/`** — architecture audience personas (internal/external)
  that every page names as its readers in `audience:` frontmatter.

### Glossary reference notes

- ["Sync" is residue vocabulary](team-kitty.md) — `sync`, Team Kitty and Zeitgeist name
  a retired transport and retired hosted surfaces; read them as leftover naming.
- [Specification-Driven Development (SDD) in Spec Kitty](spec-driven.md) — how Core
  executes an authored specification-driven undertaking, and the requirement ID grammar.
- [Naming Decision: Tool vs Agent](naming-decision-tool-vs-agent.md) — the
  canonical split between *tool* (concrete execution product) and *agent*
  (logical collaborator identity/role).
- [Historical Terms and Mappings](historical-terms.md) — legacy wording mapped
  to its current canonical term, with version scope and migration notes.

---

## Governance in Spec Kitty 4.0

### Answer summary

- Current version line: Spec Kitty 4.0 (release candidates; `pyproject.toml` reads `4.0.0rc10` at the time of writing).
- Current runtime model: a Mission runs from the Mission Type definition recorded in it;
  governance comes from an established Charter provider.
- Current governance source: the Charter service activation named in
  `.kittify/charter/charter-service.json`; without it a project is ungoverned. Since 4.0.0
  Spec Kitty reads no local governance file (`charter.md`, `charter.yaml`, `activation.yaml`).
- Current mission loop: `spec-kitty next --agent <name> --mission <slug>`.
- Upgrade path: [the migration hub](../migrations/README.md).

### What is Charter?

Charter is the governance service (`spec-kitty-charter`). It registers packs and establishes a
project's governance in an activation. Spec Kitty 4.0.0 consumes it: a project names the
activation in `.kittify/charter/charter-service.json`, and `spec-kitty next`,
`agent action implement` and `agent action review` ask Charter once per operation for the step's
governance and put the answer in the prompt file they return. Without that file the project is
ungoverned and Missions still run. `spec-kitty dispatch "<request>"` records an Op trail and
loads no governance.

- [How to connect a project to a Charter service](../guides/how-to/governance/connect-to-a-charter-service.md) — the how-to.
- [Context: Charter](charter.md) — the provider terms: the pointer, the three situations, the `CHARTER_*` codes.
- [Context: Governance](governance.md) — governed and ungoverned projects.

### Related pages

- [Ops vs. Missions](ops-vs-missions.md) — when to use a lightweight `dispatch` Op versus a full Mission.
- [Mission Types](mission-types.md) — the Mission Types a project can supply.
- [Profile Invocation Reference](../api/profile-invocation.md) — standalone dispatch and the invocation trail.
- [Retrospective Schema Reference](../api/retrospective-schema.md) — the `retrospective.yaml` schema.
- [CLI Commands](../api/cli-commands.md) — the full `spec-kitty` CLI reference.
- [Migrating from 2.x / Early 3.x](../migrations/from-charter-2x.md) — what changed for older projects.
