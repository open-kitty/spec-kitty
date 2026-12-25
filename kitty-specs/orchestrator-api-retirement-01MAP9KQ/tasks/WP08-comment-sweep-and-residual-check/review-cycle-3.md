---
affected_files: []
cycle_number: 3
mission_slug: orchestrator-api-retirement-01MAP9KQ
reproduction_command:
reviewed_at: '2026-12-25T21:17:28Z'
reviewer_agent: claude:claude-opus-5-5:reviewer-renata
wp_id: WP08
---

## Aggregate review (architecture and opposed CI lenses): one blocker routed to WP08

**Blocker.** `tests/architectural/test_governance_package_absent.py::test_shipped_skills_templates_and_shells_name_no_removed_command` fails.

- It reports `src/specify_cli/.contextive/orchestration.yml: spec-kitty orchestrator-api` five times.
- The test passes on base `5b203a2e`. CI's "Run architectural fast gates" step runs the whole `tests/architectural/` directory, so the PR would go red.
- **Cause.** The glossary regenerated in `f0a6703e` writes "Withdrawn in 4.0.0 with the `spec-kitty orchestrator-api` interface …" for "Command Envelope", "Contract Version" and "Orchestrator API". WP05 declared `orchestrator-api` a removed command, and the scan refuses the literal `spec-kitty orchestrator-api` under `src/`.

**Fix.**
1. In `docs/context/orchestration.md`, reword those three entries to name "the `orchestrator-api` command group (withdrawn in 4.0.0 …)" without the `spec-kitty ` prefix. Check the rest of the file for the same literal.
2. Regenerate with `scripts/generate_contextive_glossaries.py generate`. Do not hand-edit the yml or allowlist it.
3. Re-run `test_governance_package_absent.py`, `test_no_legacy_terminology.py`, the contextive traceability test, `make docs-lint` and `make test-fast`.
