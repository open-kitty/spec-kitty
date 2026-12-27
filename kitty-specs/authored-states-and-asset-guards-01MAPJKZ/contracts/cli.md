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
| `STATUS_LEDGER_UNPARSEABLE` | the service answers `LEDGER_UNPARSEABLE` (a line that is not a valid row, an Events 12 row put there by hand included). Nothing is written (FR-004, Core-owner application, confirmed by the Core owner 26 Dec 2026) | reports the unparseable-line count and says it is repaired by hand |
| `STATUS_LOG_DISCONTINUOUS` | the read service serves a `discontinuous` anomaly (every other anomaly reason is reported by its name) | names the row(s) |
| `STATUS_STATE_MOVED`, `STATUS_AT_REGRESSED` | the write service refuses a transition as `stale_from_lane` or `at_regressed`; nothing written | re-read and decide again |
| `MISSION_STEP_MOVED`, `MISSION_ROW_MOVED` | the write service refuses Mission rows as `stale_from_step` or `stale_previous_event` | re-read and decide again |
| `EVENTS_SERVICE_FAULT` | the service answers `500 SERVICE_FAULT` (an Events defect, not a verdict on the move) | names the route |
| `MISSION_HAS_NO_WORK_PACKAGES` | a Work Package command on a Mission whose definition authors no lifecycle | — |
| `GUARD_UNAUTHORISED`, `GUARD_UNAVAILABLE`, `GUARD_FAILED` | an asset guard's outcome refuses a move | names the guard, edge and cause |
| `AUTHORITY_NOT_HELD` | the named authority source answers that the actor does not hold the kind an edge or step requires (only a resolver produces it; none ships, so live with the first real resolver) | names the kind, the edge or step, the actor and the source |
| `AUTHORITY_SOURCE_UNAVAILABLE` | a reported notice, not a refusal: an authority source is named but has no resolver for its URI scheme, or does not answer; the move goes through as asserted (transitional, Decision Moment 01MARP9T6N420K2ANDKEMJ41ED) | names the source and the kind |
| `Illegal transition` (existing refusal, no new code) | a forced move across an edge the recorded lifecycle does not declare (leaving a terminal state, `done -> planned`, a self-transition): force bridges guards only, and a terminal state (`done`, `canceled`) is never left (FR-009; Decision Moment 01MASVE6ABTG14NRCDNFDK1V94). Nothing is written | names the edge and the lifecycle |
| `LANE_MOVED_AFTER_APPROVAL`, `APPROVAL_STAMP_MISSING`, `RESOLUTION_MERGE_UNREVIEWED` | landing content no recorded acceptance covers (FR-024), keyed on the authored accepting edge and the execution grant | names the commit or Work Package and the re-acceptance route along an authored edge |
| `ACCEPTANCE_NOT_DECLARED` | landing code-lane content of a Mission whose recorded definition declares no acceptance (no `land` action authored, so no accepting edge; Operator ruling "Yes, refuse by name", Decision Moment 01MASTTH4ZTWK1D8WMW98P6M1H) | names the definition |
| `Divergence.canceled_content` (kept; the verdict has no other literal code) | landing a canceled Work Package's content that survives on the target from a lane it shares with an accepted Work Package, even inside the accepted tip; judged per Work Package and line by line, "canceled" read from the definition's canceled outcome (FR-024; Operator ruling "Both, keep attribution", Decision Moment 01MASV9YAKVJ52D6WBXNSCMFQV) | as today: names the path, the canceled Work Package and its pre-state |
| Mixed-lane attribution refusals (kept): `no_stamp`, `open_window`, `stamp_not_ancestor_of_lane_tip`, `contested_commit`, `events_unreadable` (the served history), `spine_unreadable`, `commit_outside_windows` (the closed world for mixed lanes), `canceled_lane_content`, and "merged with an independent change" | the canceled Work Package's content on a shared lane cannot be attributed; fail closed (FR-024; Decision Moment 01MASV9YAKVJ52D6WBXNSCMFQV) | as today: rework, or for the attribution-evidence reasons only (not `events_unreadable` or `spine_unreadable`) `consolidate --attest-canceled-superseded <WP> --attest-reason "..."`, now an authorised annotation (Decision Moment 01MASX80TY8X3N49VD3BSHH2XX; offered only once the pinned Events rc can record it, plan C-001) |
| `CANCELED_REACHABLE_VIA_DEPENDENCY` (kept) | landing content of a fully canceled dependency lane that an accepted lane carries, even inside that lane's reviewed tip; "fully canceled" is read from the definition's declared terminal outcome or its canceled state, never the state name (FR-024; Operator rulings "Keep the canceled refusal" and "Both, keep attribution", Decision Moments 01MASTTDMKW2N6WMJKJYDT6YP7, 01MASV9YAKVJ52D6WBXNSCMFQV) | as today: names the canceled lane, its Work Packages and the carrying lane |
| `REVIEW_NOT_INDEPENDENT`, `IMPLEMENTATION_MISSING`, `OWNERSHIP_UNRESOLVED` | interim checks, retired once the recorded definition declares the guard (FR-025; Charter #897, Open Packs #531). Independence compares the approver with every implementer actor of the review cycle | as today |

A move that requires an authority and is admitted reports it, human and `--json` (`authority: {kind, basis, source?}`, plus the `AUTHORITY_SOURCE_UNAVAILABLE` notice when a named source could not be queried), and the transition row records it (WP06); Mission rows carry no authority member (FR-019).

Codes are provisional until tasks, but the four guard outcomes stay distinct.

## `spec-kitty doctor [--fix]` (FR-023)

- Reports each Mission's ledger by name: a ledger with its served anomalies, `MISSION_LEDGER_NOT_FOUND`, or `STATUS_LEDGER_UNPARSEABLE`.
- `--fix` asks Events' `status-log-repairs` route to cut off a torn tail and prints its answer (`none`, `quarantined`, `completed`). It never repairs an unparseable line.

## Retired

- `spec-kitty events tail` loses its `canonical` kind (`ProjectInitialized` retired); asking for it names the retirement.
- Guarantee review (26 Dec 2026; plan "Guarantee review"):
  - `consolidate --attest-approved-reviewed` retires with the heuristics it served (FR-021).
  - `consolidate --attest-canceled-superseded <WP> --attest-reason "..."` is **kept**, re-recorded (Operator ruling "Keep as an authorised annotation", Decision Moment 01MASX80TY8X3N49VD3BSHH2XX). Its old record, a forced `canceled -> canceled` self-transition, is refused (a terminal state has no leaving edge, self-edges included, DM 01MASVE6ABTG14NRCDNFDK1V94). It now writes an annotation on the canceled Work Package carrying `attestation: canceled_superseded`, the reason and the `lane_head` stamp, with the authority record `{kind: operator, basis, source?}` (WP17: `asserted` while no resolver answers; `AUTHORITY_NOT_HELD` once one answers "does not hold"). Without `--attest-reason` it is refused with nothing written. `consolidate` reads it from the served history: it lifts only the attribution-evidence refusals, never a FAIL and never unreadable history, and exempts lane commits up to its stamp. It needs room on Events 13's annotations (plan C-001); until the pinned Events rc has it, the flag is refused by name and no remedy offers it.
  - `accept` / `consolidate --attest-no-implementation` retire. The attestation is given on the accepting move: `move-task ... --attest-no-implementation --reason ...`, recorded as `policy_metadata.attestation` (FR-009, FR-025).
  - The hollow-review and force-count warnings and the forced-approval warning retire. `Divergence.canceled_content` and the mixed-lane attribution refusals are **kept** (Decision Moment 01MASV9YAKVJ52D6WBXNSCMFQV); see the refusals above.
  - A forced operator move across an undeclared edge (for example `for_review -> in_progress` on Open Packs v0.5.0) is refused. No move leaves `done` or `canceled`, forced or authored. The S1 escape routes return as the two edges Open Packs #531 authors, once a pinned definition carries them: the withdrawal (`for_review -> in_progress`, `authority: operator`, guard `review-ref`) and the reopen from the accepting state (`approved -> planned`, `operator` authority, with a reason) (Decision Moments 01MASTTMMYDYFRQFSMWGHN0QE3, 01MASVE6ABTG14NRCDNFDK1V94); Core adds none.
  - `CANCELED_REACHABLE_VIA_DEPENDENCY` is **not** retired (Decision Moments 01MASTTDMKW2N6WMJKJYDT6YP7, 01MASV9YAKVJ52D6WBXNSCMFQV); see the refusals above.
