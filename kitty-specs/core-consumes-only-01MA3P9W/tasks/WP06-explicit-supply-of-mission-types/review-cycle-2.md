---
affected_files: []
cycle_number: 2
mission_slug: core-consumes-only-01MA3P9W
reproduction_command:
reviewed_at: '2026-12-20T15:50:00Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP06
---

# WP06 review feedback (cycle 2): changes requested (one item)

Reviewer: claude::reviewer-renata. Range reviewed: f5108fcb63..3eb75f0f7e (the cycle-1 fixes). I re-checked the WP06 code before that range in cycle 1.

## Blocking

### B2. The committed shell-completion manifest is out of date for WP06's commands

`tests/architectural/test_completion_manifest_freshness.py::test_committed_completion_manifest_matches_live_cli` fails on the lane at 3eb75f0f7e. It compares the live CLI with the committed manifest:

```
only live: /commands/mission/commands/add
only live: /commands/mission-type/commands/add
diff: /commands/mission/help       (WP06's new group help: "Use 'add <path>' to supply a definition, ...")
diff: /commands/mission-type/help  (same)
```

All four differences come from WP06:
- the `add` command in `mission_type.py`;
- the rewritten `app` help (the `mission` alias has the same help).

The manifest `src/specify_cli/_completion_manifest.json` was last regenerated in WP05 (3312984789). It does not appear in this Mission's other reds or in any coordinator ruling.

This is the same kind of problem as B1. The CI's cross-cutting architectural lane will go red on it, and users get shell completion without `mission-type add`.

Fix:
1. Run `python -m specify_cli.completion --regenerate`.
2. Commit only the manifest. It is an out-of-map edit; give the one-line rationale "WP06 added mission-type add and changed the group help".
3. Re-run `test_completion_manifest_freshness.py`.

I found this gate in cycle 2 because I widened the architectural gate files I ran. I did not run it in cycle 1.

## Cycle-1 items, verified first-hand

- **B1 (edc743c2ad): fixed.** Only the four documentation `message` lines and `base_commit` changed in the two goldens. `tests/core/` is green.
- **N1 (338d8d024e): fixed.** A refusal names the supply directory, or `<archive>: <dir>/`, and the archive-relative member. There are three tests. Each asserts the message has no `.mission-type-supply-` text.
- **N2 (fc37f04aae): fixed.** I disabled `_member_path` in a scratch process: the five-deep member then wrote `tmp_path/planted-escape`. With the guard it is refused. The escape assertion now runs first and can fail.
- **N3: accepted.** The Windows `skipif` has a stated reason, and the new N4 test has the same marker.
- **N4 (338d8d024e): fixed.**
  - A symlinked `.kittify` or `.kittify/mission-types` is refused with `SUPPLY_UNSAFE`, before any staging.
  - The test checks that the outside directory stays empty, for both links.
  - The control: a real directory receives the supply.
- **N5: accepted** as a recorded residual.
- **N6: resolved.** The spec edge case now allows new codes in the family.
- **aeb56d903f: correct.** The hybrid deploy check is retired with a `removed_tests.json` record that cites WP02 T007 and round 12. The rest of `test_init_hybrid.py` passes.
- **3eb75f0f7e: green.** The CLI reference gains only `mission add` and `mission-type add`, and `test_docs_cli_reference_parity` passes.
