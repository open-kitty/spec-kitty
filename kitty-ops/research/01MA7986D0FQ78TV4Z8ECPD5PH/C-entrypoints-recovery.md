# Delegate C — Coordination entry points (Q3) and recovery (Q5)

Operation Unshackled Kitty, read-only research. Core HEAD `dfb06b81` (2026-12-19), instrument `spec-kitty 4.0.0rc9`.
Profile: `debugger-debbie` in squad-delegate mode (no swarm). Applied: "I do not patch — one structural fix plan
that closes the whole class"; Matrix-Maker lens (complete divergence enumeration incl. dormant masks); charter
`DIRECTIVE_044` single canonical authority, `DIRECTIVE_001` architectural integrity; Purpose-before-proxy
(guarantee over mechanism; investigate the generating constraint before compensating). Wayfinder consulted, not
inferred from code. Nothing run except reads, greps and `gh api` searches; no tests executed.

## 1. Guard × entry-point matrix

Legend: Y runs it · N absent · P partial/divergent copy · — not applicable.
CLI = `spec-kitty consolidate` (`consolidation/executor.py`); DRY = `consolidate --dry-run` (`consolidation/forecast.py`);
RES = `consolidate --resume`; OAC = `orchestrator-api consolidate-mission`; OAA = `orchestrator-api accept-mission`;
ACC = `spec-kitty accept`; REV = `agent action review`; MT = `move-task`.

| Guard | CLI | DRY | RES | OAC | OAA | ACC | REV | MT |
|---|---|---|---|---|---|---|---|---|
| Experimental opt-in gate | — | — | — | Y refuses unless `SPEC_KITTY_ORCHESTRATOR_EXPERIMENTAL` (`orchestrator_api/experimental.py:26-28,56-71`; `consolidation.py:1319-1321`) | label only | — | — | — |
| Origin freshness | Y (`executor.py:1139-1140`) | N (recorded non-gate) | Y | P own wrapper `_origin_gate` (`orchestrator_api/consolidation.py:133-176,1355-1364`) | Y (`:1194`) | Y (`accept.py:1202`) | Y (warn-only on unreachable, ff lane) | N |
| ACCEPTANCE_NOT_RECORDED / retarget / skip-worktree / protected-target override | Y entry_preflight | P 3rd copy "in its order" (`forecast.py:631-670`) | Y | P 2nd copy `_refuse_*` (`consolidation.py:936-940`) | — | — | — | — |
| PROTECTED_BRANCH_REFUSED bookkeeping preflight | Y | Y (`forecast.py:277`) | Y (points at `--abort`) | Y (`_refuse_protected_status_target :569`) | — | — | — | — |
| Owned-file evidence / independence (#6715) | Y in claim (`reconciliation_claim.py:63,355`) | Y via claim | Y | P separate call `mission_evidence_report` (`:862-900,944`) | P (`:1149-1180`) | Y (`accept.py:55`) | — | Y (`tasks_move_task.py`) |
| Approved bound (#5668) | Y claim + gate re-check (`phase_gate` → `lane_tips_moved_refusal`) | Y (CLAIM_REFUSED_FORECAST) | Y (frozen anchors, `claim_inputs.py`) | P up-front only, via `approved_bound_refusal` (`:689-737,995`) | — | — | — | warn only |
| RESOLUTION_MERGE_UNREVIEWED | Y claim | Y | Y | P inside the same up-front call | — | — | — | — |
| Merge-gate policy (`evaluate_merge_gates`) | Y | Y | Y | P mode-softened copy raising RuntimeError (`:983-993`) | — | — | — | — |
| Reconciliation gate (MergeOutcomeVerifier: blob attribution, presence, canceled content, closed world) | Y | Y (forecast verdict `forecast.py:517`) | Y | **N** (0 references; docstring `:692-694`; #5722 open) | — | — | — | — |
| Pre-mutation safety (dirty checkouts) | Y with resume recovery (`resume_recovery.py:415`) | N | Y + lag reset | P `teardown_coordination=False`, resume leg inert (`:1016-1046`) | — | — | — | — |
| Global merge lock | Y (`executor.py:1023-1042,1281`) | N | Y | **N** (no `acquire_merge_lock` in `orchestrator_api/`) | N (status lock only) | N | N | N |
| Pre-mutation snapshot + record (`ConsolidationState`) | Y | — | Y (reused) | **N** ("There is no resume state on this path", `:1033-1034`) | — | — | — | — |
| Advance intents | Y persisted chain (`executor.py:287,792`) | — | Y | P in-memory sink only for cleanup window (`:1050-1068`) | — | — | — | — |
| Rollback door | Y one try (`executor.py:794-829,897-933`) | — | Y | **N** (`:435,598,629,651` docstrings) | — | — | — | — |
| UNEXPLAINED_BRANCH_MOVE / release | Y | — | Y | N (no record) | — | — | — | — |
| Foreign mission-branch commits at cleanup (#7940) | Y (gate/teardown) | — | Y | P own copy `_refuse_foreign_mission_branch_commits` (`:430-473`) | — | — | — | — |
| Other-Mission status/scope (#7930, R-7) | Y gate | Y | Y | P own up-front copies (`:755-849`) | — | — | — | — |

Divergence pattern (corroborated): OAC replicates **eleven** CLI guards as up-front copies, each docstring
justifying the copy by the absence of a gate/rollback ("This path merges lanes with no claim and no gate behind
it (and no rollback)", `orchestrator_api/consolidation.py:692`). DRY replicates the entry preflights a third
time. The copies reuse shared predicates (good: one rule, three callers) but each caller owns ordering, inputs
and coverage — which is exactly where #7940/#7941-class divergence arose (Independent Lives synthesis: "one
meaning with two mechanisms, in the forecast and the real run, and in the two entry points to landing").

## 2. Findings

### Corroborated (read first-hand, cited)

- [HIGH] `orchestrator_api/consolidation.py:903-1091` - OAC is a second landing executor: it calls `consolidate_lane_into_mission` / `integrate_mission_into_target` / `_mark_wp_merged_done` directly, with no claim, no reconciliation gate, no snapshot, no rollback door, no `state.json`, and no global merge lock. - Do not add more up-front copies; route OAC through the executor (or retire it). Wayfinder First Assembly synthesis already classifies it "CC-19 Second landing executor — Retire or compose" (`docs/research/first-assembly/5-synthesis.md:818`).
- [HIGH] OAC holds no `acquire_merge_lock` (grep: only `executor.py`, `cli/commands/consolidate.py`, `state.py`, `mission_number/bake.py`). - An opted-in OAC can interleave with a CLI consolidate/`--abort` of another Mission; only per-ref CAS protects. Same fix as above.
- [MEDIUM] Containment already exists: OAC is gated experimental and refused by default (`experimental.py:11-13,26-28`, contract ≥1.37.0). The risk is bounded to opted-in callers; it is a dormant mask, not live default exposure. - Treat the gate as the interim containment that makes retirement cheap.
- [MEDIUM] `forecast.py:631-670` re-implements entry-preflight order by hand ("in its order"). - Make entry_preflight expose one ordered `refusals(context) -> list` that both the run and the forecast iterate.
- [MEDIUM] CLI entry preflights run before the lock is taken (`executor.py:1213-1222` then `:1224`). - Inference: a TOCTOU window; the claim re-reads most inputs under lock, so effect likely small. Verify, not fix now.
- [MEDIUM] Recovery state is CLI-only: a killed OAC leaves lanes merged into the mission branch and maybe target advanced with no record; `consolidate --resume` sees no record and starts fresh. (#5722, #5782 open.)
- [INFO] Rollback authority (`rollback.py`) is one module, AST-pinned single door (`tests/consolidation/test_single_rollback_authority.py`), CAS restore, intent-chain proof (`rollback.py:612`, ADR 2026-09-19-1 Amendment 2026-12-08). This is capital.
- [INFO] ADR 2026-09-19-1 itself frames the rollback as "best-effort defense-in-depth" and the precondition as "the load-bearing guarantee" (Transactional rollback section). Ten amendments/follow-ups since (lines 179-1009).

### Inferences (reasoned, not run)

- The generating constraint for the OAC copies is "the API path must emit a JSON envelope and never print/prompt", while the executor renders via `console` and `typer.Exit`. The executor's phases already take a `_MergeRunState`; the blocker is presentation coupling (console output, `typer.Exit` codes, `assume_yes` prompts) and attestation flags, not domain logic.
- The intent-chain / unsettled-branch / re-baseline machinery (#5686, #6770, #8030, #8051) is compensation for one generating constraint: **the record is written by the performer only, and branch moves are not self-identifying** (a commit on a branch does not name the operation that made it). Each amendment closes a window where the record and refs disagree. First Assembly line 3 names the alternative: "an operation intent ... before its first effect; or each of its effects names the work it belongs to".
- `repair_coord_strand` (`coordination/coherence.py:1004`) remains a second restore path (CLAUDE.md, ADR); the #8030 amendment deliberately stopped folding the heal into own moves, so a partial heal becomes UNEXPLAINED_BRANCH_MOVE. That is a symptom of two restore authorities.
- The raw `git reset --hard HEAD` in `resume_recovery.py:322-399` is guarded (`guarded_reset_hard`, `is_pure_behind_head_lag`, resume-only) — a proven-pure lag repair, i.e. a legitimate compensation for an interruption between ref advance and checkout refresh. The generating constraint is "advance a ref then separately refresh a checked-out worktree" (two effects, no single act).

### Unverified

- Whether OAC + CLI concurrent runs actually corrupt anything (no probe run).
- Whether any external caller sets `SPEC_KITTY_ORCHESTRATOR_EXPERIMENTAL` today (no telemetry; would decide retire vs compose).
- The relayed "~22.5k → 38.6k lines, 3 → 25 amendment headings" figures (Independent Lives synthesis:377, [RELAYED]) — not recounted.
- Whether the forecast and run preflight orders currently agree exactly (read, not diffed mechanically).

## 3. Operational scenarios (interruption points) and counterexamples

| # | Interruption point | CLI today | OAC today |
|---|---|---|---|
| S1 | Kill before first mutation | Nothing moved; no record or bare record | Nothing moved |
| S2 | Kill after lane N of M merged into mission branch | Record + intents; `--resume` continues, `--abort` restores mission branch (CAS) | Mission branch holds partial lanes, no record; next CLI run is a fresh run from that state |
| S3 | Kill after target ref advance, before checkout refresh | `--resume` proves pure lag and resets (`resume_recovery.py:322`) | Root checkout shows phantom staged deletions; CLI fresh run refuses dirty primary; no resume record to prove lag → reflog |
| S4 | Kill after target advance, before done bookkeeping | Unsettled; resume or `--abort` (intent proves move) | Target holds code, WPs not `done`; no record |
| S5 | Gate FAIL | Single door restores to snapshot | No gate → lands (#5722 case 1) |
| S6 | Foreign commit lands mid-phase | Not recorded as own; reported NOT restored; release offered (#8030) | Unprotected except cleanup-window check |
| S7 | Kill-left landing the record cannot prove | UNEXPLAINED_BRANCH_MOVE; no attested undo (#5784 open) | — |
| S8 | Kill after PASS, during teardown | PASS anchor keeps landing; teardown CAS; COORD_MOVED_AFTER_LANDING | No PASS anchor exists |
| S9 | Coord-strand heal partial | Refuses, names `doctor coordination --fix` | — |

Counterexamples to "one pipeline is free": (a) `accept-mission` moves no branch; forcing it through the
consolidation transaction adds a lock and record for nothing — acceptance should share the *evidence verdict*,
not the transaction. (b) REV and MT are per-WP transitions, not landings; they should share predicates
(origin freshness, evidence, stamp warnings) but not the executor. One pipeline is right for **landing**, not for
every coordination verb. (c) `--dry-run` must not take the lock or write a record; it shares the claim and
refusal list but not the transaction.

## 4. Minimum recovery guarantees (must survive) vs accreted compensations

Must survive (purpose-level):
1. **Gate before mutate**: every refusal derivable before the first effect happens before it (ADR D2/D4: "the load-bearing guarantee").
2. **Discoverable partial success without the performer**: a durable record exists before the first effect and names what the run intends to move (First Assembly C1 "intent before effect").
3. **Undo only your own writes, by compare-and-swap**: never restore over a commit the run did not provably write (#8030).
4. **No silent completion**: exit 0 only after the landing's content is verified against the approved claim; a run never reports restored what it did not restore.
5. **Every stop names a spec-kitty remedy, no reflog** (#7359 intended effect).
6. **Mutual exclusion per repository** for landing, with a holder name (#8097).

Accreted compensations (symptoms of generating constraints; candidates for simplification, not removal now):
- Advance-intent chains + `extend_intent_chain` tail-dropping + recorder FR-011 taint + unsettled refs (four mechanisms answering "did I write this?") — generating constraint: effects are not self-identifying.
- Re-baseline after full restore + `coord_window_sha` (#6770, #8051) — generating constraint: the record doubles as both the run's *intent* and the next run's *baseline*; one record, two meanings.
- Resume behind-own-HEAD reset across four checkout roles — generating constraint: ref advance and worktree refresh are separate effects on live checkouts.
- `repair_coord_strand` as a second restore path; heal-specific refusal text — generating constraint: the coordination branch is both a shared status surface and a run-owned artifact (Independent Lives §1.5).
- OAC up-front copies — generating constraint: a second executor exists.

## 5. Candidate evolutionary approaches (small steps toward one landing pipeline)

1. **Freeze** (cost ~0): keep OAC experimental-gated; add no new OAC guard copies; new guards land only in the executor. Benefit: stops divergence growth immediately.
2. **Extract one refusal list** (cost S): `entry_preflight.ordered_refusals(ctx)` consumed by CLI, DRY and OAC; delete forecast's hand-ordered copy. Benefit: closes forecast/run parity class.
3. **Split presentation from the executor** (cost M): phases raise typed `ConsolidationOutcome`/refusal values; CLI renders to console + `typer.Exit`, API renders to envelope. Attestation flags become optional inputs (API passes none). Benefit: makes (4) possible. Risk: large diff over god-surface; campsite-first.
4. **Route OAC through the executor under the lock** (cost M after 3): `_execute_lane_merge` becomes a thin adapter; deletes ~600 lines of copies; OAC inherits gate, rollback, record, resume, lock. Contract bump (envelope gains rollback report / error codes; CONTRACT_VERSION `2.0.0` at `envelope.py:325`). Alternative: **retire** OAC (cost S) if no opted-in consumer exists — Wayfinder's "retire or compose" choice.
5. **Make the record the intent, visibly** (cost L, Wayfinder-dependent): record written before first effect and readable from the coordination record; effects carry the operation id (commit trailer / ref namespace) so "did I write this?" becomes a lookup, allowing intent-chain/taint/unsettled to collapse.

Capital to preserve: `rollback.py` single door + AST pin; CAS `advance_branch_ref`/`restore_branch_ref`; `in_span_intent_gate_8030` reference-transaction test harness; shared predicates (`approved_bound_refusal`, `mission_evidence_report`, `acceptance_not_recorded_refusal`, `skip_worktree_landing_refusal`, `target_override_verdict`); OS-lock with holder (#8097); `claim_inputs.py` LIVE/SAVED constructor; refusal-with-named-remedy rendering.

Rough cost/benefit: steps 1-2 cheap, high value; 3-4 medium, retire ~600-1000 lines and the whole #5722 class; 5 expensive and needs architectural decision first.

## 6. Questions referred to Wayfinder (not resolved here)

1. Retire or compose the second landing executor (CC-19)? Is any orchestrator consumer entitled to a landing verb at all, or only to "invoke an appropriate operational coordination capability" (ADR-0008 note, 18 Dec)?
2. Where does the operation intent live — the consolidation record (`state.json`, local, gitignored runtime) or the coordination record — and must it be visible to other actors (First Assembly J-3, C1)?
3. Should effects be self-identifying (operation id on commits/refs) so ownership proof is a lookup rather than an inferred chain?
4. Is rollback a domain guarantee or a Git-arrangement property (First Assembly J-8: "all-or-nothing restoration is the Git arrangement's own guarantee, not the domain's")? Decides whether #5784 attested undo belongs in Core.
5. Who answers for a recovery statement being true (Independent Lives Q7)?
6. Is the coordination branch a run-owned artifact or a shared status surface (decides `repair_coord_strand`'s fate)?
7. Should acceptance and landing share one evidence verdict object (ACC/OAA/CLI each compute `mission_evidence_report`)?

## 7. Where my lens does not apply

Gate-verdict soundness (blob attribution, line attribution, canceled-content axes) and teardown honesty are sibling
sub-epics (#7358, #7360); I mapped only where they run, not whether they are right. Lifecycle-semantics
questions (ADR-0008 transition authority) are another delegate's.

## Verdict

The duplication is structural, not incidental: one second executor (OAC) and one hand-ordered forecast copy
generate the parity-defect class, and each new guard is copied up to three times. The recovery machinery is
largely sound capital (single CAS door, intent proof) but has accreted four overlapping "did I write this"
mechanisms because effects are not self-identifying and the record doubles as baseline. Recommend: freeze OAC
(already gated), extract one ordered refusal list, decouple presentation, then route-or-retire OAC through the
executor; refer the intent-placement and self-identifying-effects questions to Wayfinder before simplifying the
recovery compensations.
