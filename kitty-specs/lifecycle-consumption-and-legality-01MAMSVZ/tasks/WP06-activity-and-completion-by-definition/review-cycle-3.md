---
affected_files: []
cycle_number: 3
mission_slug: lifecycle-consumption-and-legality-01MAMSVZ
reproduction_command:
reviewed_at: '2026-12-25T08:11:16Z'
reviewer_agent: claude:claude-opus-5-5:reviewer-renata:reviewer
wp_id: WP06
---

# WP06 re-cycle: docs only (Operator ruling, 25 Dec)

The Operator ruled that S1 ships with four authored semantics that Core accepts but does not act on. They must be named plainly in S1's docs and release notes, as "accepted, not acted on". S1b turns each into a refusal or a "recorded, not executed" notice.

Add a section "Accepted but not acted on in this release" to `docs/architecture/definition-driven-execution.md`. Add the same four items, briefly, to `docs/changelog/unreleased/8538.changed.md`, or to the upgrade-notes fragment if that fits better. The four:

1. **Guard `limits`.** They are recorded with the guard definition; no builtin reads them.
2. **Events on work-package edges.** They are recorded and passed to guards (only `transition-context-complete` reads `start`/`reset`). They do not choose the edge, because a move names its target state. Two transitions between the same pair of states are refused at supply (`LIFECYCLE_EDGE_AMBIGUOUS`). Step-transition events are interpreted.
3. **A terminal state's `outcome`.** It is recorded in the Mission's copy; nothing reads it.
4. **Guards on rollbacks that `move-task` forces automatically.** They are not evaluated, as today.

Also, in the same doc's "Still to come", note that `asset:` guards are refused in this release (C-006) and that the Operator has ruled that S1b runs them from trusted packs.

Docs only. No code change. Run `tests/docs` and `tests/architectural/test_no_legacy_terminology.py`.
