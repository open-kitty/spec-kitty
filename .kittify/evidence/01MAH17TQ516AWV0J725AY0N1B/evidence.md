Op 01MAH17TQ516AWV0J725AY0N1B: fix #8469 (remediation batch 1, Operation Shattered Glass II).

Change: tests/conftest.py::pytest_configure drops kernel.git_anchor.GIT_REDIRECT_ENV from os.environ first; helper drop_inherited_git_redirects in tests/_support/git_ceiling.py; tests in tests/unit/test_harness_git_redirects.py; changelog fragment docs/changelog/unreleased/8469.internal.md.

Sequence as it happened: cause reproduced first (disposable clones, git 2.43.0), then the fix, then the tests; the wiring test was then shown red with the conftest call removed (planted break, restored).

Reproduction before the fix (linked worktree of a disposable clone, git bisect run, the reported test): FAILED in 2.6 s; enclosing clone core.bare=true; branch dev with the fixture Mission's commits. Control with env -u GIT_DIR: 1 passed, clone untouched.
After the fix (same run, child still receives GIT_DIR from git): 1 passed in 60 s; core.bare=false; no dev branch; worktree clean.

Tests run:
- tests/unit/test_harness_git_redirects.py: 2 passed, 1 skipped (the probe, by design outside the nested run).
- Planted break (call removed): 1 failed, 1 passed, 1 skipped.
- Harness tests plus every test file that sets a git redirect variable on purpose (16 paths): 374 passed, 5 skipped.
- make test-fast: 3060 passed, 8 skipped.
- tests/git tests/git_ops: 14 failed, 472 passed, 2 skipped; the same 14 fail on unmodified main f4038660 (mission_definition_not_found in fixtures; the directory is collected by no CI lane).
- ruff check and ruff format --check on the changed files: clean.

Not verified: git hooks that run tests, other git versions, macOS/Windows. CI selects only the unit shard for this diff (tests/conftest.py and tests/_support select no module, #8204).
