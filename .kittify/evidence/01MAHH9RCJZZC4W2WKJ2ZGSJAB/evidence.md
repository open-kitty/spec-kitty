Op 01MAHH9RCJZZC4W2WKJ2ZGSJAB: the harness refuses another checkout's editable install (execution provenance, stage 1), Operation Shattered Glass II.

Ruling (Operator, 23 December 2026): a checkout-specific installed environment is the normal arrangement; a minimal refusal at harness start for an editable installation belonging to another checkout; demonstrate on the false-green scenario, a real implementation lane and the mutation sandbox; keep it minimal; retirements are a later stage. Later the same day: keep apart source provenance, installed composition and ownership of mutable resources; an unreadable record is uncertainty, not correctness.

What the change establishes: source provenance only. Not checked: installed composition (by hand: uv sync --frozen --all-extras --check). Not addressed: shared mutable resources (the pytest temp root, caches, Git state shared by linked worktrees).

Three results, run by me in disposable clones, each with its own temp directory and with the interpreter, its install record and the path a child imports recorded; CLI entry point broken with raise SystemExit(97); file tests/specify_cli/tool_surface/integration/test_doctor_tool_surfaces_cli.py:
1. main 2d3d5077, another checkout's interpreter (install record file:///home/user/spec-kitty-prov; a child imports that checkout's source): 13 passed, exit 0 — the false green.
2. this branch 0a4ad17d, the same interpreter: refused, exit 4, message names both paths, no temp directory created.
3. this branch, the clone's own install (uv sync, --check exit 0; a child imports the clone's source): 11 failed, 2 passed — the true result.
Rule tests (pure function plus one nested run): 20 passed.

From the delegated implementation, not repeated by me: a real `agent action implement` lane in a clone of this repository (refused under the clone root's interpreter; proceeds through `uv run`, through the lane's own install, through the product's lane test invocation, and through the real pre-review gate); real mutmut 3.5.0 narrowed to one module, identical before and after (70 mutants, 29 killed, 37 no tests, 4 survived), the sandbox not refused under its checkout's interpreter and refused under another's; every CI pytest job read as using the checkout's own install; 645 + 2297 passed over harness, gate and docs files; make test-fast 3062 passed, 8 skipped.

Conditions: the delegated task's first round of demonstrations used the shared pytest temp root and overlapped with other tasks; all were repeated with their own temp directories and only the repeats are reported. One early run used the root checkout's interpreter before that was ruled out; it was refused at start and is not evidence.
Not verified: Windows (pipx editable install; inferred not refused); the unmodified mutmut configuration (too slow to finish here); a full consolidate cleanup of a lane holding a .venv.
