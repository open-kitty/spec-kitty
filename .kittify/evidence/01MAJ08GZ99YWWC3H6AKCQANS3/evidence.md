# Op 01MAJ08G: stage 2 of the test-provenance work, as it ended

Dispatched as "PATH line, then retire the export, pins and session test venv where responsibilities allow" (Operator ruling A, 23 Dec).
Outcome: nothing retired; one corrective commit. Operator ruling "small corrective PR" (23 Dec, relayed).

Measured by the session lead in a disposable clone with its own install and temp directories:
- Recorder in the merge driver: the child runs on the checkout's interpreter (3.11.15, checkout source and version) under
  `.venv/bin/python -m pytest`, `make test-fast` and `uv run`, with and without a harness PATH line. Six runs, identical.
- 213 test files that start the command by name or mention a merge driver, no PATH line: 480 CLI children, 473 on the
  checkout's interpreter, 7 on the session test venv, 0 on the released CLI.
- Caller's PYTHONPATH names another tree: with the export 11 failed / 2 passed; export removed 13 passed; control 11 failed / 2 passed.
- Non-editable install: with the export 11 failed / 2 passed; export removed 13 passed.
Checks on the commit: export and refusal tests plus tests/docs 2177 passed, 3 skipped; ruff clean; changelog style 0 errors; spelling 0 findings.
