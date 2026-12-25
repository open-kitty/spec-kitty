---
affected_files: []
cycle_number: 4
mission_slug: lifecycle-consumption-and-legality-01MAMSVZ
reproduction_command:
reviewed_at: '2026-12-25T08:27:27Z'
reviewer_agent: claude:claude-opus-5-5:reviewer-renata:reviewer
wp_id: WP06
---

# WP06 review, cycle 3: reject (a changelog CI gate is red)

Reviewer: claude:claude-opus-5-5:reviewer-renata:reviewer. Review range 5493ee7d..2ee4cc18 (lane-f).

## Blocking: `docs/changelog/unreleased/8538.changed.md` is over the length limit

This cycle's docs change is accurate (see below). The lane still cannot land, because the changelog style gate fails on an entry that earlier WP06 cycles wrote:

```
docs/changelog/unreleased/8538.changed.md:1: [length] [Changed] `next` and the `agent action` verbs choose and leave steps … — Entry is 1723 characters (limit 1,200); split it or move detail to the docs.
```

Reproduced in lane-f's own `.venv` (after `uv sync --frozen --all-extras`):

```
.venv/bin/python -m pytest tests/docs tests/architectural/test_no_legacy_terminology.py -q
FAILED tests/docs/test_changelog_style.py::test_live_changelog_passes
FAILED tests/docs/test_changelog_style.py::test_module_entry_point_defaults_to_the_live_changelog
2 failed, 2247 passed, 2 skipped
```

Both failures come from that one finding. `tests/docs/test_changelog_style.py` runs `scripts/docs/check_changelog_style.py`, which exits 1 on any error finding. Its rules for a fragment, quoted from that script:

- **Length** (`LENGTH_ERROR_LIMIT = 1200`, `LENGTH_WARNING_LIMIT = 900`, measured in Unicode code points over the entry's own lines, each nested item counted separately): over 1200 is an error, `"Entry is {size} characters (limit 1,200); split it or move detail to the docs."`; over 900 is only a warning, `"aim for 900 or fewer"`.
- **Headline** (Breaking, Upgrade Notes, Added, Changed, Fixed): `"Start the entry with a bold headline: `- **What changed** (#1234).`"`, and refs stay out of the bold: `"Move `(#…)` out of the bold headline: `- **Headline** (#…).`"`.
- **Contrast** (Breaking, Changed, Fixed): the entry carries `**Before:**` (or both `**Why:**` and `**After:**`), or else stays short: `"Add a `**Before:**` sentence describing the old behavior (or shorten the body to at most N sentences / N characters)."`
- **Bullets**: `"Use `- ` for changelog entries."`

### Required change

Bring the `8538.changed.md` entry under 1200 characters, keeping every behaviour difference it lists now. It lists these, and each must still be stated after the change, in the changelog or (where you move detail) in `docs/architecture/definition-driven-execution.md` with the entry pointing there:

1. A work package's step is the first whose `work_package_moves` leave its state; a step is left only when every work package stands in its `completes_when`; renamed steps run the same way.
2. With foundation `software-dev`: implement can be left while work packages are `in_review`.
3. Review counts any cancellation, not only an operator's.
4. A board whose only work package is `in_review` names `review` and the resume command, where it said `blocked: review in progress` (and `next` still answers `No actionable work package (review in progress)` once review is being performed).
5. A `blocked` work package is not handed out, although the foundation declares `blocked -> in_progress`; unblock it with `move-task`.
6. A step's completion failure names the step and its states; Missions without a lifecycle keep the earlier wording.
7. A work-package prompt is the authored prompt plus one command per declared move (claim / start of review through the `agent action` verb, rework or reset with `--review-feedback-file`, the review range on every review).
8. Missions recorded without a lifecycle run as before.

Splitting is the simplest route: for example, one Changed entry for step choice and completion (items 1, 6, 8) and a second for the foundation `software-dev` differences and prompts (items 2-5, 7), each with its own bold headline, `(#8538)` outside the bold, and its own `**Before:**` sentence (or short enough to pass the contrast rule). Aim for 900 or fewer per entry to avoid new warnings, though only the 1200 limit blocks.

Then check every 8538 fragment passes, not only this one:

```
.venv/bin/python -m scripts.docs.check_changelog_style
.venv/bin/python -m pytest tests/docs tests/architectural/test_no_legacy_terminology.py -q
```

Currently `8538.added.md` is 823 characters and the two `8538.upgrade-notes.md` entries are 434 and 827, so they pass; the new upgrade-notes bullet from this cycle is clean. Keep them that way if you touch them.

## This cycle's docs: verified accurate, no change needed

Each of the four "accepted but not acted on" items was checked against lane-f's source:

1. **Guard `limits`**: parsed and kept on `GuardDefinition.limits` (`src/runtime/next/lifecycle_definition.py:417-423`, fields `timeout_seconds`/`network` at :99). Nothing in `src/` reads `.limits` of a guard.
2. **Events on work-package edges**: carried on `Edge.event` (`lifecycle_definition.py:616`), passed into `TransitionEdge(event=...)` for the guards (`src/specify_cli/status/transitions.py:142,160`). Only `transition_context_complete` reads it, for `start`/`reset` (`src/specify_cli/status/guards/builtins.py:85-94`). Edges are keyed by `(source, target)`, and a second transition on the same pair raises `LifecycleEdgeAmbiguousError` (`LIFECYCLE_EDGE_AMBIGUOUS`, :614-615). Step-transition events do choose the transition (`mission_definition.py:872-885`, `runtime_bridge.py:1372-1375`).
3. **Terminal `outcome`**: validated (terminal only) and stored on `LifecycleState.outcome` (`lifecycle_definition.py:512-515`); no reader anywhere in `src/`.
4. **Auto-forced rollbacks**: `build_transition_plan` promotes `emit_force` on a backward move (`tasks_transition_core.py:388-411`), and `_check_recorded_move` returns before the guards when `ctx.force` (`transitions.py:131-133`). The edge is still checked first by `_guard_lifecycle_edge` (`tasks_transition_core.py:838-863`), as the doc says.

The "Still to come" bullet on `asset:` guards matches `GUARD_ASSET_UNSUPPORTED` (`lifecycle_definition.py:27,182`).
