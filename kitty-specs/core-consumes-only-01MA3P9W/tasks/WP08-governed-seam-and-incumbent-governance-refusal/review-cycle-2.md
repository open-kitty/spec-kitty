---
affected_files: []
cycle_number: 2
mission_slug: core-consumes-only-01MA3P9W
reproduction_command:
reviewed_at: '2026-12-20T22:24:56Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP08
---

# WP08 review feedback, cycle 2 (reviewer-renata)

**Verdict: changes requested. One blocking item; the review tool refuses on it.**

`spec-kitty agent action review WP08 --mission core-consumes-only-01MA3P9W --agent claude::reviewer-renata` stopped with a diff-compliance refusal. Because of that refusal the claim was not recorded, and the tool made no commits. I reviewed the rework commits `6999bd2e18..b040a6c0b3` by hand. The lane tip is `4e6da1b887`, which adds only planning and status merges.

## Blocking

### B2: commit b040a6c0b3 edits ADR text, which the Mission's occurrence map forbids

The tool's refusal reads "FR-007/FR-008 — forbidden or unclassified surfaces touched". In `occurrence_map.yaml`, the rule `docs/adr/**` is `do_not_change`, with the reason "ADR text is historical record; only the ledger ADR gains an amendment (FR-019)". The commit rewrites links in two ADRs:

- `docs/adr/3.x/2026-08-31-1-expected-artifacts-loader-relocation.md`, lines 352 and 356: two links become code spans.
- `docs/adr/4.x/2026-10-19-1-activation-ledger-persists-deactivation.md`, line 439: one link becomes a code span.

**Fix:**

1. Revert both ADR hunks.
2. Clear those three dead links through the route the link-fixer test itself names: a justified `_KNOWN_GAPS` entry per link in `tests/docs/test_relative_link_fixer.py`. The justification is that historical ADR text points to files the cut removed (FR-001). The ADR stays as it was recorded.

The edits to `docs/archive/**` and `docs/plans/**` are not flagged by the tool, and I find them fair.

## Verified (no rework needed)

1. **B1 is fixed.** The client-missing cases in the following tests now use `monkeypatch.setitem(sys.modules, "openkitty_charter_client", None)`:
   - `tests/core/test_governance_provider.py`
   - `tests/integration/test_governed_seam.py`
   - `tests/core/test_charter_context_cli.py`

   I re-ran my stub reproduction on the governance set plus `test_charter_context_cli.py`: **93 passed without the stub, and 93 passed with an empty `openkitty_charter_client` stub on `PYTHONPATH`.**

2. **N2 is fixed.** The claim tests now detect what the claim itself does:
   - The first test compares the Op record byte for byte, so a claim that rewrote or verified it would fail.
   - The second test shows that a mismatched `--profile` exits non-zero with "does not match --profile" and records nothing. This exercises the existing product check; there are no `src` changes in the rework.

   The old test is recorded in `removed_tests.json`.

3. **N3 is fixed.** The `# fmt: skip` is gone.

4. **The docs reds are fairly classified, apart from the ADR route in B2.**
   - `test_asset_resolution_wheel.py`: retired. Both of its tests drove the removed `charter pack asset path` against the deleted built-in pack, so they check functionality that no longer exists. The retirement is recorded.
   - `TestPathBearingResolutionsExist`: retired. The manifest's homes now live in Open Packs, so this was an obsolete assumption. The cluster, row, token and parser checks stay. The retirement is recorded.
   - The teaching-surface list drops the deleted `spk-charter-governance` skill files. The three docs that still teach charter selection stay checked.

   Nit: the module docstring of `tests/docs/test_workflow_migration_manifest_complete.py`, around line 29, still says that a path-bearing token pointing at a missing file "goes red here". It no longer does.

## Runs on lane 4e6da1b887

- Governance set, with and without the stub client: 93 / 93 passed.
- `tests/docs` + `tests/acceptance` + the four architectural gates that read `removed_tests.json`: 2410 passed, 2 skipped (performance).
- `ruff check .` and `ruff format --check .`: clean.

The rework changed no `src` files, so I did not re-run cycle 1's owning-directory and `test-fast` runs.
