---
title: 'Context: Spec Kitty Inc. Product Lines'
description: 'Glossary context for the Spec Kitty Inc. product lines (Build Kitty, Brain Kitty) and how they differ from the Spec Kitty toolkit and CLI.'
doc_status: active
kind: Reference
updated: '2026-11-13T00:00:00Z'
audience:
- profile: internal/system-architect
  guidance_text: Read this to keep the product-line names apart from the CLI, its packages and its code identifiers.
- profile: external/architect-evaluator
  guidance_text: Read this to see which open-core product line owns which surface.
related:
- adr/4.x/2026-10-01-2-mission-status-read-api-and-dashboard-extraction
- adr/4.x/2026-10-12-2-charter-extraction-to-its-own-repository
---
## Context: Spec Kitty Inc. Product Lines

Terms naming the product lines of Spec Kitty Inc. They are distinct from
**Spec Kitty**, the toolkit and CLI this repository ships. The October
2026 direction frames the open-core line as a **producer** side (Build Kitty and
Brain Kitty). The former consumer line, Team Kitty, is retired; see
[Team Kitty and Zeitgeist](team-kitty.md).

### Build Kitty

| | |
|---|---|
| **Definition** | The open-core producer line for governed mission delivery: the free CLI and its Mission Status Read API, the stable entry point to ledger and event data that consumers read across a public contract boundary. The API's Java service is built and released by `spec-kitty-events` ([ADR 2026-10-29-1](../adr/4.x/2026-10-29-1-the-events-domain-and-its-java-services-live-in-spec-kitty-events.md)); the CLI does not launch it. |
| **Context** | Product lines |
| **Status** | canonical |
| **Applicable to** | `4.x` |
| **Do NOT use when** | Naming the CLI package, an executable or a command (those are `spec-kitty` and its subcommands), or using it as a code identifier; it is a product-line name, not a runtime surface. |
| **Related terms** | [Brain Kitty](#brain-kitty), [ADR 2026-10-01-2](../adr/4.x/2026-10-01-2-mission-status-read-api-and-dashboard-extraction.md) |

---

### Brain Kitty

| | |
|---|---|
| **Definition** | The open-core governance and doctrine line: the charter, a producer-side open-core unit. The Python charter stays in core until it is retired; its offering reads cut over to the `spec-kitty-charter` service through `charter.offering.api` (the repository extraction of ADR 2026-10-12-2 is superseded, 2026-10-19). |
| **Context** | Product lines |
| **Status** | canonical |
| **Applicable to** | `4.x` |
| **Do NOT use when** | Naming the charter files, the `charter` command group or a Python package; use the charter terms in [Governance](./governance.md). Do not use it as a code identifier. |
| **Related terms** | [Build Kitty](#build-kitty), [ADR 2026-10-12-2](../adr/4.x/2026-10-12-2-charter-extraction-to-its-own-repository.md) |

