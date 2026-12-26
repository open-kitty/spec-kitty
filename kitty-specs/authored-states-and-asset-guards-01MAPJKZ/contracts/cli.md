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
| `MISSION_LEDGER_NOT_FOUND` | before any status read or write, the read service holds no ledger for the Mission (`404`). Nothing is written. One code for every cause (FR-004; Decision Moment 01MASHVV1J2M2XNFXT3SX6YT70). Core does not seed | names the Mission and both routes: "made by an earlier Core: finish or close it on a 12.x release (or re-log it as Events' guidance describes); made on this Core: its ledger storage (`kitty-events/`) is not in this checkout." |
| `STATUS_LEDGER_UNPARSEABLE` | the service answers `LEDGER_UNPARSEABLE` (a line that is not a valid row, an Events 12 row put there by hand included). Nothing is written (FR-004, Core-owner application, confirmed by the Core owner 26 Dec 2026) | names the line's `seq` and says it is repaired by hand |
| `STATUS_LOG_DISCONTINUOUS` | the read service serves a `discontinuous` anomaly (every other anomaly reason is reported by its name) | names the row(s) |
| `STATUS_STATE_MOVED`, `STATUS_AT_REGRESSED` | the write service refuses a transition as `stale_from_lane` or `at_regressed`; nothing written | re-read and decide again |
| `MISSION_STEP_MOVED`, `MISSION_ROW_MOVED` | the write service refuses Mission rows as `stale_from_step` or `stale_previous_event` | re-read and decide again |
| `EVENTS_SERVICE_FAULT` | the service answers `500 SERVICE_FAULT` (an Events defect, not a verdict on the move) | names the route |
| `MISSION_HAS_NO_WORK_PACKAGES` | a Work Package command on a Mission whose definition authors no lifecycle | — |
| `GUARD_UNAUTHORISED`, `GUARD_UNAVAILABLE`, `GUARD_FAILED` | an asset guard's outcome refuses a move | names the guard, edge and cause |
| `AUTHORITY_NOT_HELD` | the named authority source answers that the actor does not hold the kind an edge or step requires (only a resolver produces it; none ships, so live with the first real resolver) | names the kind, the edge or step, the actor and the source |
| `AUTHORITY_SOURCE_UNAVAILABLE` | a reported notice, not a refusal: an authority source is named but has no resolver for its URI scheme, or does not answer; the move goes through as asserted (transitional, Decision Moment 01MARP9T6N420K2ANDKEMJ41ED) | names the source and the kind |
| `Illegal transition` (existing refusal, no new code) | a forced move across an edge the recorded lifecycle does not declare (leaving a terminal state, `done -> planned`, a self-transition): force bridges guards only (FR-009). Nothing is written | names the edge and the lifecycle |
| `LANE_MOVED_AFTER_APPROVAL`, `APPROVAL_STAMP_MISSING`, `RESOLUTION_MERGE_UNREVIEWED` | landing content no recorded acceptance covers (FR-024), keyed on the authored accepting edge and the execution grant | names the commit or Work Package and the re-acceptance route along an authored edge |
| `ACCEPTANCE_NOT_DECLARED` | landing code-lane content of a Mission whose recorded definition declares no acceptance (no `land` action authored, so no accepting edge; Operator ruling "Yes, refuse by name", Decision Moment 01MASTTH4ZTWK1D8WMW98P6M1H) | names the definition |
| `CANCELED_REACHABLE_VIA_DEPENDENCY` (kept) | landing content of a fully canceled dependency lane that an accepted lane carries, even inside that lane's reviewed tip; "fully canceled" is read from the definition's declared terminal outcome or its canceled state, never the state name (FR-024; Operator ruling "Keep the canceled refusal", Decision Moment 01MASTTDMKW2N6WMJKJYDT6YP7) | as today: names the canceled lane, its Work Packages and the carrying lane |
| `REVIEW_NOT_INDEPENDENT`, `IMPLEMENTATION_MISSING`, `OWNERSHIP_UNRESOLVED` | interim checks, retired once the recorded definition declares the guard (FR-025; Charter #897, Open Packs #531). Independence compares the approver with every implementer actor of the review cycle | as today |

A move that requires an authority and is admitted reports it, human and `--json` (`authority: {kind, basis, source?}`, plus the `AUTHORITY_SOURCE_UNAVAILABLE` notice when a named source could not be queried), and the transition row records it (WP06); Mission rows carry no authority member (FR-019).

Codes are provisional until tasks, but the four guard outcomes stay distinct.

## `spec-kitty doctor [--fix]` (FR-023)

- Reports each Mission's ledger by name: a ledger with its served anomalies, `MISSION_LEDGER_NOT_FOUND`, or `STATUS_LEDGER_UNPARSEABLE`.
- `--fix` asks Events' `status-log-repairs` route to cut off a torn tail and prints its answer (`none`, `quarantined`, `completed`). It never repairs an unparseable line.

## Retired

- `spec-kitty events tail` loses its `canonical` kind (`ProjectInitialized` retired); asking for it names the retirement.
- Guarantee review (26 Dec 2026; plan "Guarantee review"):
  - `consolidate --attest-approved-reviewed` and `consolidate --attest-canceled-superseded` retire with the heuristics and the attribution they served (FR-021).
  - `accept` / `consolidate --attest-no-implementation` retire. The attestation is given on the accepting move: `move-task ... --attest-no-implementation --reason ...`, recorded as `policy_metadata.attestation` (FR-009, FR-025).
  - The codes `Divergence.canceled_content`, the mixed-lane attribution refusals, the hollow-review and force-count warnings, and the forced-approval warning retire.
  - A forced operator move across an undeclared edge (for example `for_review -> in_progress` on Open Packs v0.5.0) is refused. The S1 escape routes (`for_review -> in_progress`, `done -> planned`, an exit from `canceled`) return as authored edges once Open Packs ships them within #531's scope (Decision Moment 01MASTTMMYDYFRQFSMWGHN0QE3); Core adds none.
  - `CANCELED_REACHABLE_VIA_DEPENDENCY` is **not** retired (Decision Moment 01MASTTDMKW2N6WMJKJYDT6YP7); see the refusals above.
