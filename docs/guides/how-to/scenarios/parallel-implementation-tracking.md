---
title: Parallel Implementation Tracking
description: Track several agents implementing a roadmap in parallel and give leadership continuous visibility through Spec Kitty status views and the Mission's recorded lane moves.
doc_status: active
kind: How-To
updated: '2026-10-10T00:00:00Z'
audience:
- profile: external/architect-evaluator
  guidance_text: Written for the External Architect Evaluator reader.
---

# Parallel Implementation Tracking

Use this recipe when multiple agents implement a roadmap in parallel and leadership needs continuous visibility.

## Setup
- Project: Priivacy Rust recognizers
- Active worktree: `.worktrees/001-systematic-recognizer-enhancement`

## Steps
1. **Check status** – Run `spec-kitty agent tasks status` to see the lane-based board for the Mission.

2. **Snapshot lane counts** – The status output shows items in `planned`, `in_progress`, `for_review`, `done`. Capture `spec-kitty agent tasks status --json` for hourly reports.

3. **Move prompts via workflow commands** – Always use `spec-kitty agent action implement/review` so the status log stays accurate:
   ```bash
   spec-kitty agent action implement WP01
   ```

4. **Record history notes** – Lane moves are recorded automatically in the Mission's ledger. Agents add free-form notes to the same ledger for auditability:
   ```bash
   spec-kitty agent tasks add-history WP01 --note "Resumed after dependency install"
   ```
   Read notes back with `spec-kitty agent tasks status`.

5. **Monitor task completion** – Review `kitty-specs/<feature>/tasks.md` checklist to ensure all subtasks are checked before merge.

6. **Automate alerts** (Optional) – Poll machine-readable status for monitoring:
   - `spec-kitty agent tasks status --mission <slug> --json` - Mission state and WP lanes as JSON
   - Build custom alerts when tasks spend >4 hours in `in_progress` lane

## Reporting
- Export `tasks.md` and `spec-kitty agent tasks status` output at daily stand-up
- Summarize agent throughput using the lane moves and history notes (`spec-kitty events tail --log status`)
- Identify bottlenecks by checking lane distribution in the status output
- Use `/spec-kitty.accept --mode checklist` to generate readiness report
- Use `/spec-kitty.consolidate --dry-run` to produce merge preview for executives

The bundled local web dashboard has been removed. A read-only Mission Status Read API ([#5528](https://github.com/open-kitty/spec-kitty/issues/5528)) is planned as the contract for a replacement UI, which will live in its own repository.
