---
title: 'Context: Governance'
description: 'Glossary context for governance as Core consumes it: who establishes the rules a project runs on, when a project is governed, and where decisions are recorded.'
doc_status: active
kind: Explanation
updated: '2026-12-25T00:00:00Z'
audience:
- profile: internal/maintainer
  guidance_text: Use these terms to say whether a project is governed and where its rules come from.
- profile: internal/lead-developer
  guidance_text: Use this when code or docs reason about governed and ungoverned projects.
related:
- context/charter
- context/configuration-project-structure
- context/identity
---
## Context: Governance

Terms describing where the rules a project runs on come from. Core 4.0.0 consumes governance; it does not carry it. Charter establishes governance, Open Packs and other authors write the doctrine Charter offers, and Core delivers what an established provider answers. The provider terms (the pointer, the three situations, the `CHARTER_*` codes) are
in [Context: Charter](./charter.md).

### Charter

| | |
|---|---|
| **Definition** | Project-level governance: the operating constraints, quality rules and practices in force for a repository. It is established by the Charter service in an activation the project names (`.kittify/charter/charter-service.json`). Core does not compile, store or resolve it. |
| **Context** | Governance |
| **Status** | canonical |
| **Applicable to** | `4.x` |
| **Related terms** | [charter (provider terms)](./charter.md#charter), [Governed project](#governed-project), [Human-in-Charge (HiC)](./identity.md#human-in-charge-hic) |

---

### Governed project

| | |
|---|---|
| **Definition** | A project that carries the [Charter service pointer](./charter.md#charter-service-pointer). Core asks the activation it names for the Mission Type definitions and the step governance it needs, once per operation, and never substitutes anything local for the answer. |
| **Context** | Governance |
| **Status** | canonical |
| **Applicable to** | `4.x` |
| **Related terms** | [Ungoverned project](#ungoverned-project), [Provider situation](./charter.md#provider-situation) |

---

### Ungoverned project

| | |
|---|---|
| **Definition** | A project with no Charter service pointer. It is an ordinary arrangement, not a fault: Missions run from the Mission Type definition the project supplies (`spec-kitty init --mission-type <path>`, `spec-kitty mission-type add <path>`), and the commands that only read governance report `CHARTER_PROVIDER_NOT_ESTABLISHED`. |
| **Context** | Governance |
| **Status** | canonical |
| **Applicable to** | `4.x` |
| **Related terms** | [Governed project](#governed-project), [Provider situation](./charter.md#provider-situation) |

---

### ADR (Architectural Decision Record)

| | |
|---|---|
| **Definition** | Immutable record of a significant technical/domain decision, with context and consequences. |
| **Context** | Governance |
| **Status** | canonical |
| **Applicable to** | `1.x`, `2.x` |
| **Location** | `docs/adr/<era>/`, filed by the era of the decision (`1.x` to `4.x`); new ADRs land in `docs/adr/4.x/`. ADRs retired from the tree are listed in `docs/adr/RETIRED.md`. |

---
