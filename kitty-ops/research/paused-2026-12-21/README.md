# Paused on 21 Dec 2026 at the Operator's request (decision fatigue)

## Decision queue (Op `01MAD6SJ`)

Ruled and recorded on their issues (24): #6175, #7162, #7152, #8387, #7862, #8392, #8400, #8361, #8356, #8375, #8402, #7856, #5041, #7166, #8179, #2913, #4316, #5736, #5745, #7163, #7187, #7195, #7241, #7329, #7353, #7647, #8123. Also filed: wayfinder#131 and #8407.

Still open (9): #8124, #8125, #8199, #8200, #8201, #8242, #8255, #8326, #8390. No assumptions were recorded for these. Their briefs are in `brief-0*.md`.

## Crossroads filing commission (Op `01MAD9G0`)

Ten issue drafts are prepared in `crossroads-issue-drafts.json`, with Crossroads' evidence and corrections applied. **None has been filed.** The correction to #8393's description of removed_tests.json (1,973 entries; fields file, kind, reason, subject, test, work_package; 51 mention all three words) has not been posted either.

## Later addition from Crossroads (X-A; cite Wayfinder `research/operation-crossroads` at `c697a1efe958f00884785b2f885cd8bf1c1b63bd`)

Not filed; held for when the pause ends.

1. **`next` issues `implement` for a definition that has no such step.**
   - Once WPs exist and `finalize-tasks` has run, `next` issues `implement`; before that it answers "blocked, no actionable wp" and doesn't offer the definition's own first step.
   - Cause: `_WP_ITERATION_STEP_IDS` at `runtime/next/runtime_bridge_cores.py:813`.
   - Evidence: `P/x-a/lead-recheck/b1-journey.txt:3-5,10,23`.
   - Fold into the step-name draft.
2. **`agent mission create` reports a `spec.md` it does not write.**
   - It also returns `SPEC_NOT_SUBSTANTIVE_OR_UNCOMMITTED` and appends a `SpecifyStarted` event whose `artifact_path` is that `spec.md`, for a definition with no `specify` step that declares no `spec.md`.
   - Evidence: `P/lead-checks/lead-check-xa-claims/transcript.txt:130-149`.
   - Fold into the software-dev-defaults draft.
3. **`next` and `accept` resolve the definition's paths against different bases.**
   - `next` accepts outputs under `kitty-specs/<mission>/research/…`; `accept` looks for `path_conventions` at the repository root.
   - Evidence: same transcript, l.300-305 and l.345.
   - Caveat: Crossroads has not checked how Open Packs' shipped Mission Types intend these two fields.
   - Probably its own issue.
4. **Not to be filed.** "A refused `finalize-tasks` leaves events behind" was seen only on a patched copy.

## Crossroads correction to the step-name draft (apply before filing)

Keying step guards on step names is a **recorded Operator decision**, not an oversight. The Operator's answers of 20 Dec 2026 are in `kitty-specs/core-consumes-only-01MA3P9W/tasks/WP07-closed-world-definitions-and-declared-capabilities.md:132-135` at `e7ad884e`:

- Step guards apply when the recorded definition declares the step.
- Declared blocking outputs are always checked.
- The stated consequence: any definition that declares `validate`, `publish`, `audit` or `design` gets those steps' guards.

What the record does not state, and the run shows, is narrower. A fixed-file guard cannot be satisfied when the definition does not declare that file, because presence is gathered only for declared files (`runtime/next/runtime_bridge_io.py:1190-1193`), so the Mission cannot finish. The acceptance check for a step named `review` (`acceptance/non_wp_runtime.py:80-81`) is not covered by those notes. Reword the draft to cite the decision and scope it to these two points.
