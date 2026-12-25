---
affected_files: []
cycle_number: 2
mission_slug: lifecycle-consumption-and-legality-01MAMSVZ
reproduction_command:
reviewed_at: '2026-12-24T23:30:18Z'
reviewer_agent: claude:claude-opus-5-5:reviewer-renata:reviewer
wp_id: WP03
---

# WP03 re-review: architectural gate red

`tests/architectural/test_no_dead_symbols.py::test_no_public_symbol_in_all_is_unimported` is red on lane-c at d81beeda and green on main (cf4b560f). The five public names that have no runtime caller are:

- `specify_cli.status.guards.builtins`: `Builtin`, `BuiltinVerdict`, `RESET_EVENT`, `START_EVENT`
- `specify_cli.status.guards.evaluation`: `INDETERMINATE_PASSES`

WP04 and WP05 import none of them.

Fix: make each name non-public. Take it out of `__all__` where it is declared there; otherwise give it a leading underscore. Do this unless a real runtime caller needs the name. Do not add allowlist entries. Change no behaviour.

Run `test_no_dead_symbols.py`, `tests/status`, the guard tests, `ruff` and `mypy` on the changed files.
