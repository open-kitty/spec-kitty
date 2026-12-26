---
title: Governance
description: "Connect a project to a Charter service, so its Missions run on the governance a Charter activation establishes."
doc_status: active
kind: Hub
updated: '2026-12-25T00:00:00Z'
---

# Governance

Core 4.0.0 consumes governance from a Charter service; it does not author or resolve it.
Running the service, registering packs and establishing an activation are Charter's tasks,
documented in [`spec-kitty-charter`](https://github.com/open-kitty/spec-kitty-charter).

- [How to Connect a Project to a Charter Service](connect-to-a-charter-service.md) — Install the Charter client, point a project at a running Charter service, and know what each command does when Charter answers, refuses or cannot be reached.

The provider terms (the `charter-service.json` pointer, the three situations and the
`CHARTER_*` codes) are defined in [Context: Charter](../../../context/charter.md).
