---
title: How to sync and bump the built-in pack (retired)
description: 'Retired: Spec Kitty Core 4.0.0 no longer pins, fetches or ships the built-in pack, so there is nothing to sync or bump; this page remains so that old links resolve.'
doc_status: deprecated
kind: How-To
updated: '2026-12-21T00:00:00Z'
audience:
- profile: internal/maintainer
  guidance_text: Written for the Maintainer reader.
related:
- adr/3.x/2026-08-16-2-open-packs-is-source-of-truth-for-built-in-doctrine
- guides/how-to/installation/upgrade-to-4-0
---
# How to sync and bump the built-in pack (retired)

Spec Kitty Core 4.0.0 no longer pins, fetches or ships the built-in pack (Mission
`core-consumes-only-01MA3P9W`). `packs/built-in.source.yaml`, `scripts/sync_packs.py`,
`make sync-packs` and `spec-kitty charter pack vendor` are gone, so the steps this page
described no longer apply. A `packs/built-in/` tree left in an older checkout is not read and
can be deleted.

What replaced it:

- **Mission Type definitions** come from Open Packs (`open-kitty/open-packs`) or a project's
  Charter provider. A project supplies them explicitly with `spec-kitty init --mission-type <path>`
  or `spec-kitty mission-type add <path>`; see
  [Upgrade a project to Spec Kitty 4.0](../../guides/how-to/installation/upgrade-to-4-0.md).
- **Core's own command shells, skills and scaffold templates** live in
  `src/specify_cli/assets/` and are edited there.
- **Tests** use a pinned copy of the Open Packs definitions committed under
  `tests/_support/fixtures/open_packs/` (`tests/_support/mission_definition.py`).

Pack content itself is authored in Open Packs, which keeps its own history.
