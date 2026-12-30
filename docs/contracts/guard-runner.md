---
title: Guard runner (guard/1)
description: 'Core''s side of Charter''s guard/1 interface: how an asset guard is invoked and how its result maps to passed, failed, unavailable or unauthorised.'
doc_status: active
kind: Reference
updated: '2026-12-30T10:00:00Z'
related:
- contracts
---
# Guard runner contract (guard/1)

This is Core's side of Charter's released guard/1 interface (`contract-packs-v0.1.0-rc.6`, unchanged in `contract-packs-v0.1.0-rc.7`: `contracts/packs/interfaces/guard-1.input.schema.json` and `guard-1.output.schema.json`; ADR-0054 decisions 4, 5 and 7, as amended 25 Dec 2026).

## Invocation

- Resolve `implemented_by: asset:<id>` to the recorded `assets/<id>` sidecar (`executable: {runtime, min_version, entry, args?}`).
- Run `<runtime executable> -I <entry> [args…]` with no shell. `cwd` is the recorded `assets/`. `-I` (isolated mode) keeps the entry's directory and `cwd` off `sys.path`, adds no user site directory and reads no `PYTHON*` variable.
- An asset guard is one self-contained entry file. The fingerprint covers only the sidecar and the entry, so under `-I` a guard cannot import a sibling module; a guard split across modules does not run. This is a contract change for pack authors (PR #8637).
- Python maps to `sys.executable` when it meets `min_version`; otherwise the outcome is `unavailable`.
- Environment: minimal, with no credentials and no `SPEC_KITTY_*` variables. It carries `PATH`, `LANG` and `LC_ALL` when set, plus `SYSTEMROOT` on Windows.
- stdin: one JSON object shaped as `guard-1.input`, at most 1 MiB. Core builds it; it does not validate it against the schema.
- stdout: read up to 1 MiB and parsed by hand to the shape of `guard-1.output` (exactly `verdict` and `findings`; each finding `message`, with optional `path` and `severity`). Core does not validate it against the schema. More than 1 MiB stops the guard and is `unavailable`.
- stderr: the first 64 KiB is kept and the rest discarded, with no effect on the outcome. Its last non-blank line, shortened to 500 characters, is added to the cause when the outcome is `unavailable` for an exit code or malformed output.
- `parameters`: the generic facts `repository_root`, `mission_directory`, `work_package_id` and `workspace`, each left out when the caller does not hold it. A step transition supplies only `repository_root` and `mission_directory`.
- The process runs in its own group or session. It is killed as a tree at `limits.timeout_seconds` (default 30 s; the definition allows 1 s to 86 400 s and Core sets no ceiling), so Core's wait ends within the limit plus 2 s. A grandchild that escaped the group is not killed; only the wait is bounded.

## Announcement

Each time Core is about to start a pack's code, it first prints a warning on stderr naming the pack, the script and the file that holds the grant. Nothing is asked, and stdout is unchanged. A guard that has no grant is not run and not announced.

## Outcomes

| Exit | stdout | Outcome |
|---|---|---|
| 0 | well-formed, verdict `pass` | passed |
| 1 | well-formed, verdict `fail` | failed |
| 2, any other code, timeout, crash | — | unavailable |
| 0 or 1 | missing, malformed, oversize, or a verdict that disagrees with the exit | unavailable |
| not run (no grant) | — | unauthorised |

## Not enforced

`limits.network` and read-only repository access are recorded but not enforced. Supply prints a notice for each (`GUARD_NETWORK_LIMIT_NOT_ENFORCED`, `GUARD_REPOSITORY_ACCESS_NOT_RESTRICTED`; FR-008).

## Provenance

Copied on 2026-12-28 from `kitty-specs/authored-states-and-asset-guards-01MAPJKZ/contracts/guard-runner.md`
on the Mission branch (at `fad8783a68`), where Mission S1b-α (#8538) authored it, so that `main` carries it.
Its FR numbers are that Mission's spec. The decision behind it is ADR
[`2026-12-28-1`](../adr/4.x/2026-12-28-1-core-runs-pack-guard-code-only-under-a-project-grant.md).
Implementation: `src/specify_cli/status/guards/asset_runner.py` and `src/kernel/process_tree.py`.
