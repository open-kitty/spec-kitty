---
title: 'Context: "Sync" is residue vocabulary'
description: "Glossary guard: 'sync', Team Kitty and Zeitgeist name a retired transport and retired hosted surfaces; read them as leftover naming, never as something to design against."
doc_status: active
kind: Explanation
updated: '2026-12-25T00:00:00Z'
audience:
- profile: internal/ai-collaboration-agent
  guidance_text: Read this before any work that mentions sync, Team Kitty or Zeitgeist, so you translate the old vocabulary instead of building on it.
related:
- context/system-events
- context/historical-terms
---
# Context: "Sync" is residue vocabulary

The transport called "sync" (a local daemon, an offline queue, a per-project consent
store, the `sync` command group, `api/v1/sync/*`) was deleted in August 2026, and its
Python package with it. The hosted surfaces it fed, Team Kitty and its per-team relay
Zeitgeist, were removed from Core in #6164.

These words survive only as residue in identifiers, comments and history: leftover
naming. Never design against them, configure them, point users at them or
"re-enable" them.

When you meet one of them in code:

- read it as the name of something that no longer exists, and do not infer a missing
  feature from it;
- do not add a new dependency on it; when you touch the code, prefer renaming it to
  what the code does today.
