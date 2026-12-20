# Tracer: tooling-friction

Mission `core-consumes-only-01MA3P9W`. Seeded at planning (charter Standing Order 3); appended during implementation; assessed at close.

## Entries

- 2026-12-18: seeded after the pre-implement squads.
- 2026-12-18 (WP01 review): the bulk-edit diff-compliance gate measures a lane against the WP's base, not against the Mission branch the lane merged on reclaim, so a planning-artifact fix made after the base (here `occurrence_map.yaml`) shows as WP work and hits the map's own `kitty-specs/** : do_not_change` exception. Worked around with a first-match exception for this Mission's map. Also: the map's `serialized_keys` category matched by file extension and blocked the cut's own YAML/TOML build files; and appending exceptions at file end silently placed them under `moves:` (my error; the gate then refused the parse). Candidate rc9 instrument issue: gate base should exclude merged Mission-branch planning commits.
- 2026-12-18 (WP01 approval): move-task --to approved refuses until every #NNN in the Mission's documents (including research notes and PR/other-repo references) has an issue-matrix verdict, and reports them one batch at a time. Pre-fill all of them before the first approval.
- 2026-12-18 (WP02 review): same gate friction for the research tracer; widened the first-match exception to this Mission's own planning directory. Also: a fix committed after the for_review stamp is outside the printed review range; re-submit to restamp.
- 2026-12-19 (WP05): the commit guard warns ACTIVE_WP_SCOPE_VIOLATION for every catch-all census file outside WP05's owned_files, although the WP prompt assigns the catch-all census to WP05. Warning only; the owned_files list does not express "every remaining importer of the deletion set".
- 2026-12-19 (WP05): `make sync-packs` no longer exists (WP01 removed it with the governance package); the lane needed `uv sync --frozen --all-extras` (stale-venv reds).
- 2026-12-20 (WP05): the CI routing stack (`.github/ci-module-registry.yml`, `ci-router.yml`, `scripts/ci/gate_selection.py` pack fan-out groups, `tests/release/ci_retirement_scrub.json`, `.github/ci-shard-timings.json`, the consumer census) is one interlocked transcription: removing the `charter` row from the registry alone reds about 90 CI-wiring tests until router, scrub, timings and fan-out groups agree. It needs one dedicated pass, not piecemeal edits.
- 2026-12-20 (WP05): `retire.py`-style helpers were needed to keep `removed_tests.json` in step with deletions; nothing reads that file, so its completeness rests on discipline.
