---
affected_files: []
cycle_number: 1
mission_slug: authored-states-and-asset-guards-01MAPJKZ
reproduction_command:
reviewed_at: '2026-12-28T08:53:23Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP05
---

# WP05 review feedback, cycle 1 (reviewer-renata, 2026-12-28)

**Verdict: changes requested.** One blocking defect in the read seam. Everything else checked out; see the end for what was verified.

## Blocking

### B1. A work package with no lines is reported as a missing Mission ledger

`src/specify_cli/status/read_client.py` maps every `404 not_found` to `CoreReadCode.LEDGER_NOT_FOUND` (`MISSION_LEDGER_NOT_FOUND`). In the released contract (`contracts/mission-status` 13.0.0-rc.1), `getWorkPackage` and `getWorkPackageHistory` also answer `404 not_found` when the Mission's ledger exists but holds no line of that work package (`responses/WorkPackageNotFound.yaml`). The body is the same code, so the HTTP answer cannot tell the two apart.

I reproduced it against the real pinned services: write `WP01` of a new Mission, then read `WP02`:

```
overview WPs: ['WP01']
work_package WP02 -> MISSION_LEDGER_NOT_FOUND | work package WP02 of Mission 01MAXX...: the Events storage holds no ledger of Mission 01MAXX...: No work package history with this identifier exists in the Mission.
wp_history WP02 -> MISSION_LEDGER_NOT_FOUND | (same)
```

The message contradicts itself, and the code is wrong. Under DM 01MASHVV1J2M2XNFXT3SX6YT70, `MISSION_LEDGER_NOT_FOUND` is the close-and-keep refusal. Its remedy is to finish the Mission on 12.x, close it, or re-log it. WP06 builds `move-task` and status reads on this seam. A Mission that is fine, but has one work package with no row yet (an unknown or misspelled WP id, or a WP finalized before its first transition), would be refused as a pre-13 Mission, with a remedy that is wrong for it. The seam is the only place that can tell the cases apart.

**Required:**
- On a `404` from `work_package()` or `wp_history(mission_id, wp_id)`, tell the two cases apart. For example, read the overview (`getMission` answers 404 only when the Mission has no ledger), or use the cached overview when there is one.
  - Mission absent → `MISSION_LEDGER_NOT_FOUND`, as now.
  - Mission present, WP absent → a distinct named outcome, for example `STATUS_WORK_PACKAGE_NOT_RECORDED` (the name is yours to choose). The message names the work package, not the ledger.
- Keep the guarantee that no 404 is read as emptiness. Whether the second case is a refusal or a typed "no record" value is your call. Say which in the docstring, because WP06 consumes it.
- Tests:
  - a canned-response unit test for each case;
  - one real-service test, the reproduction above, asserting the new outcome for `work_package` and `wp_history(…, wp_id)`;
  - the existing assertion that a Mission with no ledger stays `MISSION_LEDGER_NOT_FOUND` on every accessor.
- Update the `CoreReadCode.LEDGER_NOT_FOUND` comment ("or, on a work-package route, no line of the work package"), which records the conflation as intended.

## Should fix (cheap, same file)

### S1. Possible unbounded recursion on `409 ledger_unparseable`

`_refusal()` → `_unparseable_lines()` → `mission_overview()` → `_read()` → `_refusal()` … Today this terminates only because the contract says `getMission` never answers 409. It reports ledger faults inline. A `default` Problem with code `ledger_unparseable` on the overview route would recurse until `RecursionError`. Don't look up the count when the refused call was the overview itself (pass a flag, or catch it in `mission_overview`). A unit test with a canned 409 on `get_mission` is enough.

## Non-blocking notes (no action required for approval)

- `WRITE_TOKEN_INVALID` is re-read on each of up to `MAX_ATTEMPTS` (4) attempts. The brief says "re-read `endpoint.json` once". This is harmless (it is bounded), but the docstring says "once".
- `.github/workflows/module-tests.yml` now syncs the full service builds (`extras-only: 'false'`) for every module shard. That is about 185 MB (two linux-x64 natives, 94 MB + 91 MB), cache-restored per shard, although only the shards that collect `tests/status/test_events_client_seams.py` need them. Consider limiting it to the status shard later. This is not a correctness issue.
- `_check_served` refuses after `_start` without discarding a process the launcher just spawned whose contract or storage mismatches. The service has an idle timeout, so this is minor.
- The `kernel/service_pin.py` tag rule accepts both `v*` and `service-v*` for every service. It does not tie `v*` to Events or `service-v*` to Charter. This is acceptable for now. Note it if a third repository appears.
- The consolidation storage guard (`_refuse_uncommitted_service_storage`) is a correct deviation from the brief's wording ("treat as status storage"). Classing `kitty-events/` as residue would let the residue-aware guard discard acknowledged rows. Today the general `assert_worktree_clean` already refuses a tracked modified file there with the same code (`MERGE_UNSAFE_PRIMARY_DIRTY`). The new check only refuses earlier and names the one remedy that keeps the rows, so it adds no new blocking. Its test calls the private function. Covering it through `consolidate` would be better, but this is not required.

## What was verified (no change needed)

- **Pins.** All 12 sha256 values in `pins/write-service.source.yaml` and `pins/read-service.source.yaml` equal the release `SHA256SUMS` of `v13.0.0-rc.1`. The commit `21994b00` is the tag's commit. Both pins round-trip byte-identically through `kernel.service_pin.write_service_pin`.
- **Provenance.** `gh attestation verify` with the pinned signer workflow and `--source-ref refs/tags/v13.0.0-rc.1` passes on a release asset. It fails with a wrong ref and on a junk file. The per-asset `.sha256` cross-check is new and real.
- **Lock.** Both client wheel hashes in `uv.lock` equal `SHA256SUMS`. The manifest entries match them, and the lockstep check is in `check_shared_package_drift.py`.
- **Tag rule.** The negative cases are present (`release-v0.1.0`, `vv0.1.0`, `0.1.0`, `v13.0`, `v0.0.0`, build metadata, trailing newline).
- **Launcher.** It follows LAUNCHER.md:
  - sibling state dirs;
  - a token per service;
  - the same `--storage-dir` for both;
  - root = first `git worktree list` entry, with a linked-worktree test;
  - exit 3 → `STATE_DIR_ROOT_MISMATCH`;
  - contract and storage checks;
  - shutdown header on the write service only.
- **Write seam.** It routes on code and reason. Every `WriteRefusalCode` of rc.1 is mapped, and unknown codes and reasons fall back by name. The key is required before sending. The same key is resent on every attempt, with a fresh `Sent-At` per attempt. Retries are bounded.
- **Mutation check.** I made the key vary per attempt. Four tests failed, including the real-service lost-response test, and the mutation was restored.
- **Retirement.** The retired suites and the nightly corpus compare match the Operator ruling. `removed_tests.json` records them. The router-gate `needs` still lists `tests-corpus-blocking` and `tests-contract-tools`, and `tests/ci` (contracts routing, gate selection, corpus home) passes.
- **Reds attributed to other WPs.** `test_integration_next_shard::test_the_committed_timings_cover_the_live_tree` (25 of 236 untimed) and `test_docs_cli_reference_parity::test_visible_paths_match_reference` (`mission grant`, `mission-type grant`) are both red on `151efbfed2`, the lane-e tip before WP05's commits. Neither is WP05's.
