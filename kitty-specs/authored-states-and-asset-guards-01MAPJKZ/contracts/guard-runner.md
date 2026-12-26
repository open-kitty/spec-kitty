# Guard runner contract (S1b-α)

This is Core's side of Charter's released guard/1 interface (`contract-packs-v0.1.0-rc.6`, unchanged in `contract-packs-v0.1.0-rc.7`: `contracts/packs/interfaces/guard-1.input.schema.json` and `guard-1.output.schema.json`; ADR-0054 decisions 4, 5 and 7, as amended 25 Dec 2026).

## Invocation

- Resolve `implemented_by: asset:<id>` to the recorded `assets/<id>` sidecar (`executable: {runtime, min_version, entry, args?}`).
- Run `<runtime executable> <entry> [args…]` with no shell. `cwd` is the recorded `assets/`.
- Python maps to `sys.executable` when it meets `min_version`; otherwise the outcome is `unavailable`.
- Environment: minimal (PATH and locale only), with no credentials.
- stdin: one JSON object valid against `guard-1.input`, size-capped.
- stdout: read up to a cap and validated against `guard-1.output`.
- The process runs in its own group or session. It is killed as a tree at `limits.timeout_seconds` (default 30 s), so the guard ends within the limit plus 2 s.

## Outcomes

| Exit | stdout | Outcome |
|---|---|---|
| 0 | valid, verdict `pass` | passed |
| 1 | valid, verdict `fail` | failed |
| 2, any other code, timeout, crash | — | unavailable |
| 0 or 1 | missing, malformed, oversize, or a verdict that disagrees with the exit | unavailable |
| not run (no grant) | — | unauthorised |

## Not enforced

`limits.network` and read-only repository access are recorded but not enforced. Supply prints a notice for each (FR-008).
