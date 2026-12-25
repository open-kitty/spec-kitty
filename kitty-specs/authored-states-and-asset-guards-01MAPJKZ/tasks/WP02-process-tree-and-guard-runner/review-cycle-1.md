---
affected_files: []
cycle_number: 1
mission_slug: authored-states-and-asset-guards-01MAPJKZ
reproduction_command:
reviewed_at: '2026-12-25T21:27:20Z'
reviewer_agent: claude
wp_id: WP02
---

# WP02 review — changes requested (reviewer-renata)

Reviewed range e2a272145cbb..03a5b6c8817e. Most of this WP is good: the kernel helper is a faithful extraction, the pre-review gate's tests are unmodified and green (576 passed, 6 skipped), the vendored schemas are byte-identical to `contract-packs-v0.1.0-rc.6` (sha256 in SOURCE.md verified), there is no shell, the env is minimal, entry containment handles `..`, absolute paths, drives and symlinks, and ruff/format/mypy are clean. One blocking defect.

## Blocking

**Issue 1: malformed guard output can crash the runner instead of yielding `unavailable`.**
`parse_guard_output` lets two kinds of well-capped but hostile/broken stdout raise out of `run_asset_guard`:

- a non-hashable verdict: `{"verdict": [], "findings": []}` (or `{}`) → `verdict not in _VERDICTS` raises `TypeError: unhashable type: 'list'`;
- deeply nested JSON within the 1 MiB cap (for example `[` * 100000 + `]` * 100000) → `json.loads` raises `RecursionError`.

Reproduced directly against `parse_guard_output`. The contract (`contracts/guard-runner.md`, Outcomes; data-model "Guard evaluation") says exit 0/1 with malformed output is `unavailable`, and FR-006 requires each outcome be named. An exception propagating to WP04's caller is not a named outcome.

Fix: check `isinstance(verdict, str)` before the membership test, and catch `RecursionError` (with the JSON errors) when decoding. Add the two cases to `test_every_other_result_is_unavailable_with_a_named_cause` (exit 0 with `{"verdict": [], ...}`, and a deeply nested array) so the guarantee is pinned.

## Non-blocking (fix if cheap, otherwise note)

2. **Timeout bound docstring is off by one grace.** `run_bounded` says it returns within `timeout_s + 3 * grace_s`; the worst case is `4 * grace_s` (TERM wait, KILL wait, then `out.join` and `err.join` sequentially, each up to `grace_s`) = limit + 2.0 s at the default 0.5 s — exactly at NFR-002's edge. Measured: limit 1 s, a child ignoring SIGTERM plus a `setsid` grandchild holding the pipes → 2.50 s (within +2 s, but with no margin in the theoretical worst case). Consider joining both readers against one shared deadline, and correct the docstring.
3. **Output validation is more lenient than `guard-1.output`.** A finding with `"path": null` or `"severity": null` is accepted; the schema requires strings when present. Reject `None` for present keys to match the vendored schema.
4. **Non-finite floats.** `_check_parameter` accepts `float('nan')`/`inf`; `json.dumps` then writes `NaN`, which is not valid JSON. Use `allow_nan=False` and refuse (or reject at `_check_parameter`).
5. **Input-over-cap path is untested** (`input exceeds 1048576 bytes`). A one-line case would keep that negative path pinned.

## Accepted as reported

- `AssetGuardOutcome` naming; `from_state` required (matches `guard-1.input`, where `definition.from` is required).
- Dead-symbol allowlist category `category_c_authored_states_wp04_held` (6 entries): names an owner (WP04) and an ending condition, as the charter's Allowlist Policy (b) requires, and follows the existing `category_c_core_consumes_only_wp09_held` precedent. WP04 must remove the entries.
- `ci-windows.yml` path-filter addition: in scope per T010, rationale recorded in the history.
- Residual: a grandchild that calls `setsid` escapes the group kill; the wait on it is bounded, and the module docstring states it.
