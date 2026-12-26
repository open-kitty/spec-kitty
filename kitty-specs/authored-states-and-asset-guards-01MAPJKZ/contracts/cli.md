# CLI contract changes (S1b-α)

## `spec-kitty mission-type add <path> [--trust-assets]` and `spec-kitty init --mission-type <path> [--trust-assets]`

- `--trust-assets` records an execution grant for the supplied pack and its revision with the Mission Type's copy.
- Without it, the pack's asset guards are recorded but refused as unauthorised when a move reaches them.
- Output, human and `--json`, gains `notices`: a list of `{code, subject, message}` for semantics recorded but not acted on:
  - `EDGE_EVENT_NOT_SELECTING`
  - `TERMINAL_OUTCOME_RECORDED`
  - `GUARD_NETWORK_LIMIT_NOT_ENFORCED`
  - `GUARD_REPOSITORY_ACCESS_NOT_RESTRICTED`
  - `TRANSITION_ACTION_RECORDED`: an `on_transition` action, "recorded, not executed until S4" (FR-016, WP16)
- A definition that declares Work Package moves without a `work_package_lifecycle` is refused: `WORK_PACKAGE_LIFECYCLE_MISSING`.

## Execution grant for a Charter-served pack

- The command is `spec-kitty mission-type grant <pack> --revision <rev> [--reason <text>]`. Its name is to be settled in tasks; it must not be confused with Charter authority.
- It records a project grant scoped to pack and revision.
- A Mission created afterwards records the grant with its copy. A later served revision needs a new grant.

## `spec-kitty agent mission finalize-tasks`

- Accepted from any step of a Mission whose recorded definition authors a `work_package_lifecycle`.
- Seeds each Work Package in the lifecycle's initial state.
- For a Mission without one: `MISSION_HAS_NO_WORK_PACKAGES`.

## Refusals (status reads and writes)

| Code | When | Route printed |
|---|---|---|
| `MISSION_CLOSED_EVENTS_12` | the Mission's `meta.json` has no `status_ledger` marker (made before S1b); or the service answers `EVENTS_12_LOG` / `ledger: events_12` for storage edited by hand | "finish or close this Mission on a 12.x release" |
| `MISSION_LEDGER_MISSING` | a marked Mission the read service answers `404 not_found` for: its ledger storage (`kitty-events/`) is not in this clone | names the Mission and the missing storage |
| `STATUS_LOG_DISCONTINUOUS` | the read service serves a `discontinuous` anomaly (the other seven anomaly reasons are reported by name, not as discontinuity) | names the row(s) |
| `MISSION_HAS_NO_WORK_PACKAGES` | a Work Package command on a Mission whose definition authors no lifecycle | — |
| `GUARD_UNAUTHORISED`, `GUARD_UNAVAILABLE`, `GUARD_FAILED` | an asset guard's outcome refuses a move | names the guard, edge and cause |
| `AUTHORITY_NOT_HELD` | the named authority source answers that the actor does not hold the kind an edge or step requires (only a resolver produces it; none ships, so live with the first real resolver) | names the kind, the edge or step, the actor and the source |
| `AUTHORITY_SOURCE_UNAVAILABLE` | a reported notice, not a refusal: an authority source is named but has no resolver for its URI scheme, or does not answer; the move goes through as asserted (transitional, Decision Moment 01MARP9T6N420K2ANDKEMJ41ED) | names the source and the kind |

A move that requires an authority and is admitted reports it, human and `--json` (`authority: {kind, basis, source?}`, plus the `AUTHORITY_SOURCE_UNAVAILABLE` notice when a named source could not be queried), and, from Events 13.0.0 on (WP05), the row records it too.

Codes are provisional until tasks, but the four guard outcomes stay distinct.
