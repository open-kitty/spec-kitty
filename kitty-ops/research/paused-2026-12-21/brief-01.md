# Decision briefs, slice d-01 (planner-priti, 21 Dec 2026, checked at origin/main e7ad884e)

### #7187 Review-cycle merge-driver markers collide with the conflict-marker archive gate
- **Status:** OPEN. There are no comments and no ruling. Both contracts survive #8393: `.gitattributes:19` and `drivers.py:1254` on one side, the gate at `test_archive_root_byte_identical.py:876-881,1242` on the other.
- **Decision:** Which contract gives way, so that a designed review-cycle collision does not read as committed corruption.
- **Who decides:** Operator.
- **Options:** (a) The renderer keeps both bodies but uses neutral delimiters instead of `<<<<<<<`/`>>>>>>>`, with the goldens and the m_3_2_7 note updated. Both guarantees are kept; the cost is a change to the pinned render contract. (b) The gate admits driver envelopes under `kitty-specs/**/review-cycle-*.md`. This needs no driver change, but the gate can no longer distinguish a real corruption marker on that path. (c) The driver emits no envelope at all. This is close to (a), but it drops the "both sides" framing that the goldens pin.
- **Recommendation:** (a). The `.md` is non-authoritative prose because `status.events.jsonl` owns the verdict. R4 says to preserve the guarantee, not the implementation, and to add no exemption. #7140 already showed that (a) passes every gate.
- **Evidence:** `src/specify_cli/consolidation/drivers.py:825,1254`@e7ad884e. Gate exemptions at `:881` already cover the two goldens. #7140's relabel log is in the issue body.
- **If ruled:** Remove the label and narrow the issue to the (a) or (b) change. It stays P2 in M3.

### #7195 Contract-tools CI routing scope beyond the mission-status imports
- **Status:** OPEN. The only comment is a milestone move on 21 Dec (to Infra & Enablers, "RELEVANT, LOW") and contains no ruling. #8393 removed large parts of `src`, so the "29 unnamed imports" count is stale.
- **Decision:** Whether `tests (contract tools)` should also be selected for the dependencies of the other `tests/contract` modules.
- **Who decides:** Operator.
- **Options:** (a) Keep today's mission-status-derived cone and act only on a reproduced selection gap. This adds nothing, but the scope stays deliberately narrow. (b) Widen the cone to every contract module's source imports, derived from a single source. This catches more, at the cost of extra CI time and a second derivation path. (c) Retire the special routing and let ordinary module routing plus the fail-closed fallback cover it. This deletes a mechanism, but someone must first show the fallback already runs these tests.
- **Recommendation:** (a), with (c) worth checking. R4 says to challenge before improving, add no enforcement by default, and not treat counts as completion criteria. The issue cites no proven gap.
- **Evidence:** `.github/ci-module-registry.yml:1048`@e7ad884e. `tests/ci/test_contracts_routing.py`. Body states "not 29 failed tests".
- **If ruled:** Under (a), close it as decided with no change (or keep a gap-hunt only if (c) is wanted). Under (b), remove the label and scope a bounded investigation.

### #7241 `doctor workspaces --prune` misses other users' processes and unreadable own processes
- **Status:** OPEN. A planning-time Operator ruling, `plan.prune.unreadable_process` ("skip and report"), is recorded at `landed_worktrees.py:65-66`. The issue asks to revisit it, and no newer ruling exists.
- **Decision:** Whether prune should fail closed when it cannot prove that no process sits in the worktree.
- **Who decides:** Operator.
- **Options:** (a) Treat `uninspected_processes > 0` as `unproven`, so the worktree is reported, not removed. This is cheap and fail-closed, but it blocks prune on `hidepid` hosts. (b) Scan every readable process regardless of uid and refuse when one sits inside the worktree. This closes the shared-box case, at the cost of more scanning. (c) Keep the current behaviour and leave the runbook "Known gaps" note as the contract.
- **Recommendation:** (a), optionally with (b). Never losing local work is a Legacy 4.0.0 gate in the Core charter, and an unproven-idle worktree gets reported rather than deleted.
- **Evidence:** `src/specify_cli/workspace/process_probe.py:65`, `landed_worktrees.py:65,315`@e7ad884e, and `docs/development/how-to/pr-landing.md:669`.
- **If ruled:** Remove the label. Under (a) or (b) it becomes a small reliability fix; under (c), close it as accepted, keeping the docs note.

### #7329 Reworking an approved WP after a conflicting consolidation refresh needs `--force`
- **Status:** OPEN. There are no comments. The freshness block still exists (`tasks_parsing_validation.py:536-577`). #5604 has landed (`implement --incorporate`, `RESOLUTION_MERGE_UNREVIEWED`), but its send-back path covers sibling incorporation, not a target refresh that conflicts.
- **Decision:** Whether Core gets a supported refresh-and-rework path that needs no `--force`, and what shape that path takes.
- **Who decides:** Operator.
- **Options:** (a) `implement` leaves a conflicted refresh merge in place, or gains a `--refresh` mode, so the implementer resolves it, and the resolution then goes through review. (b) The `for_review` freshness check accepts a lane whose only gap is a target refresh already merged into it. (c) Keep `--force` with a note as the route and document it. This needs no code, but the forced transitions stay in the record.
- **Recommendation:** (a)+(b) together, with the resolution merge still required to reach a review. S20 (Crossroads) says a `force` flag is not evidence of authority, and the #7862 hole shows why refresh resolutions must be judged.
- **Evidence:** `src/specify_cli/cli/commands/agent/tasks_parsing_validation.py:536`@e7ad884e and `approved_bound.py:89`. The issue records 9 lanes forced in Mission `lane-worktree-model-hardening-01M6QY1M`.
- **If ruled:** Remove the label and scope it as a usability fix. Sequence it after the #7862 fix approach is set.

### #7353 A Mission closeout after its files reach main lands only through an archive-freeze exception
- **Status:** OPEN. There are no comments. The issue's "`_OPERATOR_SANCTIONED_CORRECTIONS` is empty" is stale: it now holds 6 unrelated #7442 entries (`:141`). The problem itself stands.
- **Decision:** The supported route for closing out a Mission whose `kitty-specs/` files are already on main.
- **Who decides:** Operator.
- **Options:** (a) Refuse early landing, so `accept` and `consolidate` must run before the files reach main. This is consistent with R2's accept-then-consolidate order, but it needs a pre-merge check. (b) Widen `_terminal_lifecycle_paths` to the `meta.json` keys that `accept` and `consolidate` actually write. Closeout needs no exception, and the freeze still guards everything else. (c) Keep exceptions as the route and say so in the charter and the comment. This costs no code, but each closeout needs an Operator act.
- **Recommendation:** (b). R4 says to preserve the archive guarantee, not its incumbent scope, and to add no new refusal machinery, which (a) would add. Exceptions in (c) are recurring friction (#6113, #6167, #7146, #7203).
- **Evidence:** `tests/architectural/test_archive_root_byte_identical.py:141,372,782`@e7ad884e.
- **If ruled:** Remove the label and narrow the issue to the carve-out change, or to the chosen route. Cross-link #5608.

### #7647 Adopt blockwatch, an external linter for cross-file drift
- **Status:** OPEN. This is an outside contributor's proposal (mennanov, Nov 14) with no maintainer reply. Part of the cited drift is already fixed on main (the README `merge --push` line and the `llxprt` rows). `contributing.md:403` still says `4.0.0rc5` is open while the version is `4.0.0rc10`.
- **Decision:** Whether to adopt blockwatch as a CI gate, and what to tell the contributor.
- **Who decides:** Operator.
- **Options:** (a) Decline the gate with thanks, and fix the remaining real drifts as a docs fix. This adds no dependency or enforcement, and future drift is still caught by hand. (b) Adopt blockwatch only where it deletes existing bespoke checks (slash-command freshness, version checks), so the net amount of enforcement goes down. This needs an audit of what it would replace. (c) Adopt it broadly as proposed. This gives wide coverage, but it adds a third-party gate and new enforcement.
- **Recommendation:** (a), with (b) open as a follow-up proposal. R4 says to add no replacement enforcement by default and that deletion beats improving coverage. The current direction is to shrink Core's own checks.
- **Evidence:** `docs/development/contributing.md:403`, `pyproject.toml:3`@e7ad884e. Fork PR mennanov/spec-kitty#1 is cited in the body.
- **If ruled:** Reply to the contributor. Under (a), close it as not planned and open a small docs-drift fix. Under (b), remove the label and re-scope.

### #7856 Approved commits inside a canceled WP's review window are attributed as contested
- **Status:** OPEN. There are no comments. The Operator only asked for the split on 25 Nov. The behaviour fails closed today: `consolidate` refuses with `CONTESTED_COMMIT`.
- **Decision:** Whether a commit that sits only in a canceled WP's review window, with no implementation window, should stop counting as canceled content. This amends ADR 2026-09-29-1 and ADR 2026-11-08-2.
- **Who decides:** Architect.
- **Options:** (a) Keep today's semantics, with the canceled-superseded attestation as the only relief. This is safe, but approved work is refused. (b) Never count review-only-window commits as canceled. This is simple, but rework done while in review on the canceled WP would slip through. (c) Attribute `canceled_review ∩ sibling_impl` commits to the approved sibling, and keep `canceled_review ∩ sibling_review` contested. This is narrow, but it needs red tests in both directions.
- **Recommendation:** (c). It removes the observed false refusal and keeps genuinely canceled work refused. That preserves the guarantee, not the incumbent window rule (R4).
- **Evidence:** `src/specify_cli/consolidation/wp_attribution.py:487-490`@e7ad884e. #5604 is closed.
- **If ruled:** Remove the label. The work is an ADR amendment plus bidirectional red tests. It stays P2.

### #7862 Squash `consolidate` does not judge a dropped target change when both sides changed a path
- **Status:** OPEN (fix approach only). R5 and the Operator's escalation comment (21 Dec) settle that this is a P0 that must be fixed. The sequencing precondition from 25 Nov has been met: #5604 is closed and `RESOLUTION_MERGE_UNREVIEWED` is on main.
- **Decision:** What the squash gate and the dry-run forecast do when a squashed tree reverts a target change made inside the window.
- **Who decides:** Architect, because it needs an ADR 2026-09-29-1 amendment.
- **Options:** (a) A target-presence axis that refuses: a path the target changed in `window_base..target` must land as the target's blob or as a clean merge of the target and approved content. This matches merge/rebase, which already fails, but needs design work. (b) The same axis, flagging only with exit 0 plus a warning. This is less disruptive, but under the P0 criterion it is still a false success. (c) Extend `RESOLUTION_MERGE_UNREVIEWED` to resolutions made before approval and on the Mission branch. This reuses an existing mechanism, but leaves unreviewed-but-approved drops uncovered.
- **Recommendation:** (a). A warning does not cure silent false success, the P0 ground. It aligns squash with the merge/rebase closed world (`test_merge_keeping_the_lanes_change_over_a_target_fix_fails`).
- **Evidence:** `src/specify_cli/consolidation/reconciliation_verifier.py:989`, `approved_bound.py:89`@e7ad884e. Comments of 25 Nov and 21 Dec. A red-first `p0_repro` PR is still to be opened.
- **If ruled:** Remove the label. Next comes the `pr:p0-repro` PR, then the ADR amendment and the fix. It stays P0 and blocks release.

### #8123 A lanes Mission can deadlock across a schema-bumping upgrade
- **Status:** OPEN. Operator ruling of 13 Dec: deferred past rc9, and it must be settled before the next schema-bumping release. rc10 does not bump the schema (`MAX_SUPPORTED_SCHEMA = 3` before and after #8393). #8393 adds precedent: its rc10 crossing stops on in-flight Missions with `--in-flight wait|salvage` (the Operator's answer of 21 Dec).
- **Decision:** The supported route for an in-flight lanes Mission across a future schema bump.
- **Who decides:** Operator.
- **Options:** (a) Generalise #8393's FR-009 pattern to any schema bump: refuse while lane Missions are unfinished, then let the operator wait (finish on the old CLI) or salvage. This reuses shipped code, but the crossing is keyed to rc10 today. (b) Upgrade on the primary checkout, then refresh the lanes through the CLI. This is smoother, but it is new machinery that touches every lane. (c) A documented finish-or-park prerequisite plus an actionable refusal. This is the least code, and the operator does the work.
- **Recommendation:** (a). It is the route the Operator ruled for the 4.0.0 crossing, with no new mechanism (R4).
- **Evidence:** `src/specify_cli/upgrade/in_flight.py:1-30,100-108`, `checkout_guard.py:184`, `migration/schema_version.py:24`@e7ad884e. The 13 Dec ruling comment.
- **If ruled:** Remove the label and narrow the issue to generalising `stop_applies` beyond rc10. Keep it P2, but due before the next schema bump.
