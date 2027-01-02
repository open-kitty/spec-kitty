---
title: 'Context: Configuration and Project Structure'
description: Glossary context defining where policy, runtime configuration, and mission artifacts live in a Spec Kitty project (.kittify/, kitty-specs/, and related terms).
doc_status: active
kind: Explanation
updated: '2026-11-13T00:00:00Z'
audience:
- profile: internal/lead-developer
  guidance_text: Read this to know where configuration, charter files and Mission artifacts live in a project.
- profile: internal/ai-collaboration-agent
  guidance_text: Read this before writing a path under .kittify/, kitty-specs/ or .worktrees/, so the path matches the code.
related:
- context/charter
- context/execution
- context/governance
- context/identity
- context/orchestration
- context/system-events
---
## Context: Configuration and Project Structure

Terms describing where policy, runtime configuration, and mission artifacts live in a Spec Kitty project.

### `.kittify/`

| | |
|---|---|
| **Definition** | Project-local configuration and shared memory directory. |
| **Context** | Configuration & Project Structure |
| **Status** | canonical |
| **Applicable to** | `1.x`, `2.x` |
| **Key contents** | `config.yaml` (agents, project identity, charter packs), `charter/` (`charter.md`, `charter.yaml`, `activation.yaml`, `interview/answers.yaml`), `glossaries/` (glossary seed files), `metadata.yaml` (the release and schema the project is at), `events/` and `runtime/` (local event logs and consolidation state) |
| **Related terms** | [Charter](./governance.md#charter), [Mission](./orchestration.md#mission) |

---

### `kitty-specs/`

| | |
|---|---|
| **Definition** | Holds one Mission directory per Mission (`kitty-specs/<mission_slug>/`), with its planning artifacts (`spec.md`, `plan.md`, `tasks.md`, `tasks/`, plus supporting files) and `meta.json`. Status is not kept here: the Events services hold it. A `status.events.jsonl` in an older Mission is an earlier release's archive. |
| **Context** | Configuration & Project Structure |
| **Status** | canonical |
| **Applicable to** | `1.x`, `2.x` |
| **Related terms** | [Mission](./orchestration.md#mission), [work package](./orchestration.md#work-package) |

---

### `.worktrees/`

| | |
|---|---|
| **Definition** | Holds the Git worktrees of Missions. A Mission created without `--topology` has its own worktree, `<Mission directory>-coord`, from create until it lands: its files are there, and it becomes the coordination worktree when the Mission is settled with lanes. An explicit coordination topology has the same worktree. Each code lane adds `.worktrees/<slug>-lane-<id>`. A `single_branch` Mission has no lane worktree: its work packages run in the [write checkout](./topology.md#write-checkout). |
| **Context** | Configuration & Project Structure |
| **Status** | canonical |
| **Applicable to** | `1.x`, `2.x` |
| **Related terms** | [work package](./orchestration.md#work-package), [Lane](./orchestration.md#lane) |

---

### `glossary/`

| | |
|---|---|
| **Definition** | Policy-level language authority for terminology and semantic contracts. A project has no top-level `glossary/` directory: the glossary seed files live in `.kittify/glossaries/<scope>.yaml`, and the glossary code lives in `glossary`. (removed in 4.0.0) |
| **Context** | Configuration & Project Structure |
| **Status** | canonical |
| **Applicable to** | `1.x`, `2.x` |
| **Related terms** | [Glossary Scope](./system-events.md#glossary-scope), [Semantic Check](./execution.md#semantic-check) |

---

### Bootstrap (Candidate)

| | |
|---|---|
| **Definition** | Proposed onboarding flow to collect project intent, constraints, and glossary context early. It is not a CLI command; the `spec-kitty charter interview` that captured charter answers was removed in 4.0.0. |
| **Context** | Configuration & Project Structure |
| **Status** | candidate |
| **Applicable to** | `1.x`, `2.x` |
| **Related terms** | [Charter](./governance.md#charter), [Mission](./orchestration.md#mission) |

---

### Project Charter

| | |
|---|---|
| **Definition** | The compiled, project-specific charter containing the HiC's governance decisions, activation choices, interview answers, and reference manifest. Stored in `.kittify/charter/`: decisions in `charter.md` and `charter.yaml`, activation choices in `activation.yaml`, interview answers in `interview/answers.yaml`, and the reference manifest as the `catalog` section of `charter.yaml` (it replaced the retired `references.yaml`). Use "Project Charter" when distinguishing from the Charter Library. |
| **Context** | Configuration & Project Structure |
| **Status** | canonical |
| **Applicable to** | `1.x`, `2.x` |
| **Related terms** | [Charter](./governance.md#charter), [Charter Library](#charter-library), [Human-in-Charge (HiC)](./identity.md#human-in-charge-hic) |

---

### Charter Library

| | |
|---|---|
| **Definition** | The project-local collection of doctrine source documents that the HiC has selected, stored alongside the Project Charter and indexed by a reference manifest. The compiler writes no separate library directory today: the references are listed in the `catalog` section of `charter.yaml` (`_build_catalog_dict` in `charter.activation.compiler`). (removed in 4.0.0) |
| **Context** | Configuration & Project Structure |
| **Status** | candidate |
| **Applicable to** | `1.x`, `2.x` |
| **Related terms** | [Project Charter](#project-charter) |
