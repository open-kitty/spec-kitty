# Tracer: approach

Mission `core-consumes-only-01MA3P9W`. Seeded at planning (charter Standing Order 3); appended during implementation; assessed at close.

## Entries

- 2026-12-18: seeded after the pre-implement squads.
- 2026-12-19 (WP05, census part 1, lane 6073e09e79): census by AST import scan plus a collect-only pass (95 collection errors at start, many from a stale venv: respx, pytest_benchmark, coverage). Repairs bring hand-written fixtures to FR-003 (record or supply the pinned definition) instead of restoring the deleted preflight; tests whose subject was the deleted package are retired with a removed_tests.json entry (43 so far). Stopped at a clean commit for an escalation (decision_required/answer reachable only through runtime-only override missions).
- 2026-12-20 (WP05, census parts 2-4, lane d4b5d9d9fe, c7db09854c, 015deea423): the tree collects again (58169 collected, 0 errors). Import census alone missed a class: tests that name deleted paths as literals (`src/charter/offering/...`, `packs/built-in/...`) without importing anything; a second pass over 68 such files found 55 more failures. Gates whose only subject was the deleted package were retired; gates that still guard something were re-pointed (expected-artifacts construction now guards `specify_cli/dossier/manifest.py`; profile guidance scans `src/specify_cli/assets/`; the kernel vocabulary gate keeps its scan with an empty exemption list).
