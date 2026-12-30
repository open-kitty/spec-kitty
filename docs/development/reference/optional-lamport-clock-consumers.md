---
title: Consumers of the optional Lamport clock
description: Every core site that reads or writes Event.lamport_clock or the spec-kitty-events ordering keys, with a verdict and the test that pins it, following spec-kitty-events 11.0.
doc_status: active
kind: Reference
audience:
- profile: internal/maintainer
  guidance_text: Written for the Maintainer reader.
updated: '2026-12-30T00:00:00Z'
related:
- development/reference/events-in-core
---

# Consumers of the optional Lamport clock

The Events package made `Event.lamport_clock` optional in 11.0.0 and changed the status
ordering key. Core no longer installs that package: it reads status from the Events services.
This page records what core does with both, so the next contract move does
not have to re-run the audit from scratch. Tracking issue: #6414 (parent epic #6411).

## What core does not do

- **No caller of the ordering surface.** `status_event_sort_key`, `canonical_order_key`,
  `node_order_key` and `total_order_key` have no call site in `src/`; the only mention of
  `canonical_order_key` in core is the migration docstring that explains *why* the
  migration emits an unclocked row (below). The Java read API names
  `status_event_sort_key` in a comment recording that it is not ported.
- **The CLI's lane readers read no clock.** They ask the Events read service, which folds a
  Mission's ledger in the order the write service received it.

## Consumers, and why each one is safe

Proofs live in `tests/status/test_optional_lamport_clock_consumers.py` unless a path is
named.

| Site | Kind | Verdict | Proof |
| --- | --- | --- | --- |
| `src/specify_cli/status/lifecycle_events.py` | Producer (`_build_envelope`) | Already unclocked. The live lifecycle appender writes no `lamport_clock` key at all, which under 11.x reads as unclocked — the contract's "no causal order recorded". | `test_live_lifecycle_envelope_carries_no_clock` |
| The former lifecycle-envelope migration module (removed) | Producer (upgrade migration) | **Removed** with the `migrate_lifecycle_envelope` upgrade migration (#8095). It had stamped `lamport_clock: 0` and was fixed to write `None` before it was removed. No project at 3.2.7 or later ran it: the migration ledger settled it without running it, and the live appender never produced the strict-envelope shape it wrote. A project that a 4.0.0 pre-release upgraded from below 3.2.6rc2 may hold rows it rewrote, some with `lamport_clock: 0`; the current release reads them as they are. | — |
| `src/specify_cli/status/reducer.py` | Reader (`materialize_snapshot`) | **Removed.** Core has no reducer: `materialize_snapshot` returns the status the read service serves. | None: nothing reads a clock |
| The former status-log merge module (removed) | Reader/rewriter (`merge_event_payloads`) | **Removed** with the status-log merge driver. A stored log of an earlier release is an archive and merges as text. | None: nothing reads a clock |
| `src/specify_cli/status/store.py` | Reader (`read_events`) | **Removed.** `read_events` returns the served history; the text parser is gone. | None: nothing reads a clock |
| `src/specify_cli/retrospective/lifecycle_events.py`, `retrospective/summary.py` | Producer and reader (separate local clock) | **Removed** (authored-states-and-asset-guards WP15). The retrospective rows are Mission-level rows of the Events ledger and carry no `lamport`; the service mints their ids and serves them in receipt order, and `summary.py` reads the newest one from the Mission's history. Old rows left in a local `status.events.jsonl` are skipped by the status store and read by nothing. | — |
| `tests/_factories/coord_mission.py` | Test probe (`_row_lamport`) | Already tolerant. Returns `None` for an absent or non-integer clock. | None: a test helper, not core behaviour |

## Residual

- A project that ran an older release of the migration already carries
  `lamport_clock: 0` rows. The migration deliberately does **not** rewrite them: re-running
  it must stay a byte-identical no-op on an already-migrated file, and no core reader uses
  the key for ordering. A future Lamport-primary reader (#6609) has to decide what an
  already-stamped `0` means; #6414 does not.

## Keeping this page honest

`tests/status/test_optional_lamport_clock_consumers.py` scans `src/` for
`lamport_clock`, `status_event_sort_key`, `canonical_order_key`, `node_order_key`,
`total_order_key` and `work_replay`. Every file it finds must appear in the table above; a
new consumer therefore fails the suite until it is audited and added here. A moved line
does not fail it.
