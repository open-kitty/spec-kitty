Op 01MAH2WT77XBT239RJAS6CY78D: fix #8197 (remediation batch 4, Operation Shattered Glass II).

Change: specify_cli.main() calls load_operator_env_file() first; the -m entries policy.commit_guard_hook, session_presence.upgrade_check and completion call it in their __main__ guard; the import-time call in specify_cli/__init__.py is deleted. acceptance/__main__.py is left alone (its main() does nothing, so nothing there reads the environment).

Premise checked before the change: with os._Environ.__getitem__ instrumented, `import specify_cli` (what the console script does before main() runs) reads exactly one variable outside the loader: TYPER_USE_RICH, by typer. A static scan for module-level environment reads in src/ found none (scanner shown to detect a synthetic positive).

Tests: tests/specify_cli/bootstrap 44 passed. Planted breaks: import-time load put back -> test_importing_the_package_reads_neither_tier fails; entry-point load removed -> test_the_cli_entry_point_seeds_the_file_with_the_repo_tier_over_the_home_tier fails. Entry-point, loader, docs and inventory-gate files (80 paths plus tests/docs): 4321 passed, 8 skipped, 2 xfailed, 2 errors; the 2 errors (tests/architectural/test_scenario_contract.py codeowners tests, error at setup) are identical on unmodified main f4038660. make test-fast: 3059 passed, 7 skipped. ruff, ruff format, mypy on changed sources: clean. Changelog and spelling checks: clean.

Retired: tests/architectural/test_bootstrap_import_purity.py (4 tests) and TestStartupOverheadBudget (2 tests): both protected the pre-import ordering this change removes.

Not verified: the three -m entries have no test of their own for the load; Windows.
