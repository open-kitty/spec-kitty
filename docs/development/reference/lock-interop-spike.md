---
title: Lock-interop spike (#6193)
description: 'Pointer: the #6193 lock-interop spike report moved to spec-kitty-events with the services it verifies.'
doc_status: active
kind: Reference
updated: '2026-12-30T00:00:00Z'
audience:
- profile: internal/maintainer
  guidance_text: Written for the Maintainer reader.
related:
- development/reference/events-in-core
---

# Lock-interop spike (#6193)

This report moved to `spec-kitty-events`, which owns the events-domain services: [Lock-interop spike](https://github.com/open-kitty/spec-kitty-events/blob/main/docs/architecture/services/lock-interop-spike.md).

Its last version in core is in this page's git history. The `lock-interop` CI job is retired there,
and Core's Python peer for it, `scripts/ci/lock_interop_peer.py`, is retired here: since the Events 13
cut Core writes no status log, so no file is left that a Core writer and a Java writer share.
