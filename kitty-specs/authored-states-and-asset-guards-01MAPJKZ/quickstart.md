# Quickstart: research-inquiry on S1b-α

This runs in a scratch project with the Core built from this Mission. It needs the Events 13 write service available (C-001) and Open Packs with the research-inquiry guards aligned to guard/1 (#507).

```bash
spec-kitty init --ai claude --mission-type <open-packs>/packs/analysis-research/missions/research-inquiry --trust-assets
spec-kitty agent mission create inquiry --mission-type research-inquiry --json
# frame-question: write tasks/WP01.md (one per line of inquiry), then
spec-kitty agent mission finalize-tasks --mission inquiry --json         # WP01 starts in `proposed`
spec-kitty agent tasks move-task WP01 --to investigating --mission inquiry
# write <mission dir>/evidence/WP01.md with a `source:` line
spec-kitty agent tasks move-task WP01 --to challenged --mission inquiry   # evidence-cited: passed
# record an opposed review with verdict more-evidence, then take the back-edge
spec-kitty agent tasks move-task WP01 --to investigating --mission inquiry
spec-kitty agent tasks status --mission inquiry                           # authored names, definition on rows
```

Check the negative cases:
- Supply without `--trust-assets`: the `challenged` move is refused `GUARD_UNAUTHORISED` and the guard does not run.
- Remove the `source:` line: refused `GUARD_FAILED` with the guard's finding.
- Run any status command against a Mission created on rc9: refused `MISSION_LEDGER_NOT_FOUND` with both routes, nothing written; the log's bytes are unchanged. A Mission just created on this Core reads.
