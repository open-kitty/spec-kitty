---
title: 'Context: Team Kitty and Zeitgeist'
description: "Glossary context for the retired Team Kitty line (hosted product and 'Multiplayer Mode'), what open-core keeps, and why 'sync' is a dead word."
doc_status: active
kind: Explanation
updated: '2026-12-25T00:00:00Z'
audience:
- profile: internal/ai-collaboration-agent
  guidance_text: Read this before any work that mentions Team Kitty, Zeitgeist or sync, so you translate the old vocabulary instead of building on it.
- profile: internal/system-architect
  guidance_text: Use this to see what open-core keeps now that the hosted surfaces are gone.
related:
- context/system-events
- context/orchestration
- adr/4.x/2026-10-01-2-mission-status-read-api-and-dashboard-extraction
---
# Context: Team Kitty and Zeitgeist

The whole **Team Kitty** line is retired:

- the hosted product and **Zeitgeist**, its per-team relay: their clients, the hosted
  auth and the drain opt-in were removed from open-core in #6164 (the code is preserved
  in `spec-kitty/event-router`), and the hosted product is no longer maintained;
- the "Multiplayer Mode" consumer framing (mission-ui, the pack composer) as a product
  line (Operator ruling, 25 December 2026).

Do not build toward, configure or point users at either.

## What stays

- **The Mission Status Read API** (producer): the stable entry point to ledger and
  event data that the free CLI exposes, the stable read entry point for external
  consumers across its public contract boundary. See
  [ADR 2026-10-01-2](../adr/4.x/2026-10-01-2-mission-status-read-api-and-dashboard-extraction.md).
  Its Java service is built and released by `spec-kitty-events`; the CLI does not launch it.
- **The produce seam.** `src/specify_cli/status/adapters.py` is the publish/subscribe
  surface for status events. Open-core ships no default handler, so every `fire_*` call
  is a no-op until a transport owner registers one. `status/emit.py` still writes the
  canonical event log first.

## "Sync" is dead

The transport called "sync" (a local daemon, an offline queue, a per-project consent
store, the `sync` command group, `api/v1/sync/*`) was deleted in August 2026, and its
Python package with it. The word survives only as residue in identifiers and
comments: it is leftover naming, never design against or "re-enable" it.
