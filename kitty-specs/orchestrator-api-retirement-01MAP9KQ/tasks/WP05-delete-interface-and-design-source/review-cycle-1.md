---
affected_files: []
cycle_number: 1
mission_slug: orchestrator-api-retirement-01MAP9KQ
reproduction_command:
reviewed_at: '2026-12-25T17:54:11Z'
reviewer_agent: claude:claude-opus-5-5:reviewer-renata
wp_id: WP05
---

## WP05 review (reviewer-renata): changes requested — one issue

Everything else in WP05 checks out (see the reviewer's report: no capability loss on `next` / `finalize-tasks` / `upgrade`, gates non-vacuous, 27 removed-command rows with no duplicate, shard timings consistent, tests green). One issue blocks approval.

**Issue 1 (major): the four refusal-parity rows record a false origin, and the parity check is vacuous for them.**

- `tests/contract/fixtures/mission_write_refusal_parity.yaml:13-16` now says `TRANSITION_REJECTED`, `WP_ALREADY_CLAIMED`, `DEPENDENCIES_NOT_SATISFIED` and `WP_NOT_FOUND` have `origin: cli` with `source: src/specify_cli/status/write_service_protocol.py`.
- The fixture's own header defines `origin: cli` as "the CLI raises this exact string today, in `source`". After the deletion, no file under `src/` other than `write_service_protocol.py` contains any of the four literals (`grep -rn --include=*.py '\bTRANSITION_REJECTED\b' src` and the same for the other three). `write_service_protocol.py` is the client-vocabulary module: it *defines* every `WriteRefusalCode` member and raises none of them on a live CLI path (the write service is not bound yet, #6195).
- `parity_violations` (`tests/contract/test_mission_write_contract.py:305-310`) checks only that `'"<CODE>"'` occurs in the cited source. The client module holds that literal for every code, so citing it makes the check pass for any code. The rows now say something untrue, and the check that should catch that cannot.
- research.md ("Additions the inventory missed") and the WP05 prompt (T025) both record that these four codes **become protocol-origin**. Orchestrator disposition (2) accepted `origin: cli` only to avoid editing `write_service_protocol.py`. I challenge that disposition. Avoiding a file is not a reason to record a false fact (DIRECTIVE_056: verification must stay able to detect the failure it guards).

**How to fix (choose one, and record it with `add-history`):**

1. **Preferred.** Mark the four rows `origin: protocol` (no `source`) and add the four codes to `PROTOCOL_ONLY_CODES` in `src/specify_cli/status/write_service_protocol.py`. It is a documentation set: the only readers are `tests/contract/test_mission_write_contract.py` and `tests/specify_cli/status/test_write_service_protocol.py` (`:64` stays a strict superset; `:562` is unaffected). Tell the S1 owner, as you did for the other `status/` edits. Then run `tests/contract/test_mission_write_contract.py` and `tests/specify_cli/status/test_write_service_protocol.py`.
2. **If the orchestrator will not touch the S1 file.** Escalate the choice to the Operator through AskUserQuestion; don't settle it in prose. Until they rule, the rows must not claim a CLI raise site: state in the fixture that these four codes have no raising CLI site since #8569 and await the decision, so the record stays honest.

No other changes requested.
