---
title: Context
description: "Context section landing page: the unified home for Spec Kitty's canonical glossary contexts, the stakeholder/audience persona catalog, and the Charter governance model."
doc_status: active
kind: Hub
updated: '2026-11-13T00:00:00Z'
audience:
- profile: internal/system-architect
  guidance_text: Start here to find the glossary context, persona or Charter page that owns a term or rule.
---
# Context

This is where Spec Kitty's shared vocabulary and governance model live: the
canonical glossary contexts, the audience/persona catalog used across the
docs, and the Charter governance model that shapes what your agent is told
to do and why.

- **Glossary contexts** (`*.md`) — canonical terminology per bounded context,
  relocated from `glossary/contexts/`. These remain the doctrine-extraction
  source consumed by `scripts/generate_contextive_glossaries.py`; the
  glossary seed files under `.kittify/glossaries/` are unchanged.
- **`audience/`** — architecture audience personas (internal/external)
  that every page names as its readers in `audience:` frontmatter.
- **Charter-era overview** — the Charter governance
  model, distilled here for quick reference. See
  [How Charter Works](charter-overview.md) and the
  [Governance Files Reference](governance-files.md).

### Glossary reference notes

Companion notes to the glossary contexts, folded in here from the legacy
root-level `glossary/` stub and the previously homeless context docs:

- [Glossary Conventions](glossary-conventions.md) — source-of-truth precedence,
  the policy/runtime layering, term status lifecycle, and the per-term entry
  schema every context page follows (folded from the root `glossary/` stub).
- [Contextive Glossary Integration](contextive-glossaries.md) — how the context
  pages generate Contextive-compatible IDE hover glossaries.
- [Spec Kitty Inc. Product Lines](product-lines.md) — Build Kitty and Brain Kitty (the
  open-core producer lines) and Team Kitty (the consumer line, "Multiplayer Mode"),
  distinct from the Spec Kitty toolkit and the SkyKitty fleet.
- [Team Kitty and Zeitgeist](team-kitty.md) — the hosted surfaces that were
  removed from open-core in #6164, what open-core keeps (the Mission Status Read
  API and the status-event produce seam), the vocabulary of the removed model, and
  why "sync" is a dead word.
- [Specification-Driven Development (SDD)](spec-driven.md) — the methodology
  behind Spec Kitty, rehomed from the repository root.
- [Naming Decision: Tool vs Agent](naming-decision-tool-vs-agent.md) — the
  canonical split between *tool* (concrete execution product) and *agent*
  (logical collaborator identity/role).
- [The SkyKitty Agent Fleet](../development/agent-fleet.md) — **SkyKitty**, the
  company agent fleet that runs missions on this repo (distinct from **Spec Kitty**,
  the toolkit, and **Team Kitty**, the hosted product), its roles, and the
  `ready-for-squad` handshake.
- [Historical Terms and Mappings](historical-terms.md) — legacy wording mapped
  to its current canonical term, with version scope and migration notes.

---

## Charter-era overview

You are looking at the current Spec Kitty documentation surface for new
projects and upgrades.

### Answer summary

- Current version line: Spec Kitty 4.0 (release candidates; `pyproject.toml` reads `4.0.0rc9` at the time of writing).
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
ungoverned and Missions still run. The charter interview, `charter generate` and
`charter synthesize` were removed in 4.0.0. `spec-kitty dispatch "<request>"` records an Op
trail and loads no governance.

To connect a project, see [How to connect a project to a Charter service](../guides/how-to/governance/connect-to-a-charter-service.md).

### Documentation by type

#### Tutorials — learning-oriented

- [Governed Charter Workflow End-to-End](../guides/tutorials/charter-governed-workflow.md) — Start from a fresh repo, set up governance, synthesize doctrine, and run a governed mission action
- [Getting Started with Spec Kitty](../guides/tutorials/getting-started.md) — First project from scratch
- [Multi-Agent Workflow](../guides/tutorials/multi-agent-workflow.md) — Run a mission across multiple harnesses

#### How-to guides — task-oriented

- [How to Set Up Project Governance](../guides/how-to/governance/setup-governance.md) — Charter interview and generate (`charter sync` was removed, #5828)
- [How to Synthesize and Maintain Doctrine](../guides/how-to/governance/synthesize-doctrine.md) — `charter synthesize`, `charter resynthesize`, bundle validation
- [How to Run a Governed Mission](../guides/how-to/governance/run-governed-mission.md) — `spec-kitty next --agent` with Charter context injection
- [How to Manage the Glossary](../guides/how-to/governance/manage-glossary.md) — Living glossary, Charter integration, retrospective proposals
- [How to Use the Retrospective Learning Loop](../guides/how-to/governance/use-retrospective-learning.md) — `retrospect summary`, `agent retrospect synthesize`
- [Troubleshooting Charter Failures](../guides/how-to/governance/troubleshoot-charter.md) — Stale bundle, missing doctrine, compact-context, retro gate failures

#### Reference — authoritative specifications

- [Charter CLI Reference](../api/charter-commands.md) — All `charter` subcommands with flags
- [CLI Commands](../api/cli-commands.md) — Full spec-kitty CLI reference including Charter-era additions
- [Profile Invocation Reference](../api/profile-invocation.md) — standalone dispatch and invocation trail
- [Retrospective Schema Reference](../api/retrospective-schema.md) — `retrospective.yaml` schema, proposal kinds, exit codes
- [Governance Files Reference](governance-files.md) — Every file in `.kittify/charter/`

#### Explanation — conceptual background

- [Ops vs. Missions](ops-vs-missions.md) — When to use a lightweight `dispatch` Op versus a full governed Mission
- [Mission Types](mission-types.md) — Comparing software-dev, research, documentation, and plan missions
- [How Charter Works](charter-overview.md) — Mental model: doctrine → DRG → governed context
- [Understanding Charter: Synthesis, DRG, and Governed Context](../architecture/charter-synthesis-drg.md) — Deep dive into synthesis and the DRG
- [Understanding Governed Profile Invocation](../architecture/governed-profile-invocation.md) — The `(profile, action, governance-context)` triple
- [Understanding the Retrospective Learning Loop](../architecture/retrospective-learning-loop.md) — Why retrospectives exist and how the gate model works

### Migration

Upgrading from an earlier version? See
[Migrating from 2.x / Early 3.x](../migrations/from-charter-2x.md) — what changed,
migration steps, and known failure modes.

### What is archived

Documentation for Spec Kitty 1.x and 2.x is preserved through the
[migration hub](../migrations/README.md) for historical context. The 2.x
governance model did not include the DRG-backed synthesis pipeline or the
retrospective learning loop. If you are running a current project, use the
documentation above.
