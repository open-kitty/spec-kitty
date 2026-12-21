# Decision brief, slice d-00 (10 issues), checked against origin/main e7ad884e, 21 Dec 2026

### #2913 No-dead-modules gate and size-ratchet
- **Status:** OPEN (the Operator concurred with option (f) on 27 Sep, but R4, posted on the issue on 21 Dec, says the milestone does not commit to the original solution; the menu is stale after #8393)
- **Decision:** Keep, delete or rework the remaining presence gate now that the size-ratchet is gone and the friction-heavy migrations category has shrunk.
- **Who decides:** Operator.
- **Options:** (a) Keep the presence gate as it is and close: the ratchet is already retired, and no auto-exempt is built. (b) Delete the gate too, and rely on review and dead-code tooling, which drops the category-7 catches. (c) Build (f) anyway (structural auto-exempt for categories 1 and 9): more machinery to remove 4 plus 5 hand-listed entries.
- **Recommendation:** (a). R4 says "challenge the mechanism, add no replacement enforcement". Category 7 is the demonstrated guarantee (8 catches). The friction driver, the ratchet plus about 100 migrations, no longer exists.
- **Evidence:** `tests/architectural/test_ratchet_baselines.py` and `_baselines.yaml` are absent at e7ad884e. Category 1 lists 4 entries (`test_no_dead_modules.py:117-135@e7ad884e`) and category 9 lists 5 (`:549-557`). The categories 4 and 6 empty ruling of 14 Dec is at `:843-848`. CaaCS tally comment, 22 Aug.
- **If ruled:** (a) remove `triage:needs-decision` and close as resolved by the ratchet retirement, noting that #3508's category-9 auto-exempt is not commissioned. (b) or (c) retitle as an implementation issue.

### #4316 Reopen or next after `--discard`
- **Status:** OPEN (framing stale: the dashboard is deleted per the 1 Oct comment, and `_derive_mission_status` no longer exists)
- **Decision:** Is a discarded Mission terminal (refuse `reopen` and `next`), or can `reopen` revive it by clearing `discarded_at`?
- **Who decides:** Operator.
- **Options:** (a) Clear on reopen: `reopen` pops `discarded_at`, which adds a second recovery path that is rarely exercised. (b) Discard is terminal: `reopen` and `next` refuse a Mission with `discarded_at` and give a named error. (c) Do nothing: the marker stays advisory, and the live cursor over a discarded marker (QA, 29 Sep) remains.
- **Recommendation:** (b). It fails closed, matches the local-integrity gate, and makes the contradictory state unreachable. Branch tips are already kept under `refs/spec-kitty/discarded/`, so nothing is lost.
- **Evidence:** `discarded_at` is read only by `core/mission_creation_duplicates.py:91@e7ad884e`. `reopen_cmd` (`cli/commands/mission_type.py:1453-1540`) and `mission_terminal_verdict` (`runtime/next/committed_authority.py:221`) never check it.
- **If ruled:** remove the label, and narrow the scope to the chosen rule across `reopen` and `next` (per the 29 Sep extension), with one refusal test each.

### #5041 Home for the shared Rich console seam
- **Status:** OPEN
- **Decision:** Do non-CLI layers need a shared console seam at all, and if so, where does it live?
- **Who decides:** Architect.
- **Options:** (a) Package-root `specify_cli/console.py` and migrate every non-CLI `Console()`: a broad sweep and a new public seam. (b) Kernel-owned output adapter: the cleanest dependency direction, but it pulls Rich into kernel. (c) No shared seam: retire the #2634 sweep, and protect only the guarantee (clean `--json` output) by injecting the caller's console where a lower layer prints into a JSON path. Several sites already take `console=`.
- **Recommendation:** (c). R4 says to keep the guarantee, not the mechanism, and to add no new enforcement. The acute corruption (#2635) is fixed, and no other JSON corruption is cited.
- **Evidence:** `Console()` appears at `core/context_validation.py:31`, `core/git_ops.py:39`, `template/manager.py:17`, `upgrade/runner.py:237` and `agent_tasks_ports.py:480` @e7ad884e. `cli/console.py` and `tests/architectural/test_cli_console_single_seam.py` remain. #2634 is open and #2635 is closed.
- **If ruled:** remove the label. With (c), close this issue and #2634, or narrow #2634 to proven JSON-path sites. With (a) or (b), #2634 becomes the implementation issue.

### #5736 #5232 single-path end state (B1)
- **Status:** OPEN
- **Decision:** Should the three unresolved planning-commit degrade arms be deleted (B1), accepting four changed outcomes, or should the documented B2 degrade be kept?
- **Who decides:** Operator.
- **Options:** (a) Accept B1 in full: less code, but a merged Mission with a torn-down coordination branch goes from exit 0 to a refusal, and arm (b) commits before it refuses. (b) Reject B1 and close with the rationale: B2 stays, and it is seam-owned and tested. (c) Partial B1: delete only the arms whose outcome change is harmless (rows L64 and L65).
- **Recommendation:** (b). R4 prefers deletion, but B1 trades code for worse user outcomes: commit-then-refuse runs against local integrity. Per D8 and Crossroads, the incumbent placement executor is assessed after Saving Grace, so do not invest in it now.
- **Evidence:** `PlanningPlacement.resolved` is at `coordination/planning_commit.py:523-537@e7ad884e`. The arms are at `cli/commands/implement_planning_commit.py:448,490,516`. Both pinning tests still exist. #5232 is closed.
- **If ruled:** (b) close as not planned, with the rationale. (a) or (c) remove the label and keep the issue as the implementation ticket.

### #5745 `upgrade` exit code when it only kept local edits
- **Status:** OPEN (ADR 2026-10-04-3 marks this "pending operator confirmation")
- **Decision:** Should a run whose only finding is a managed file kept because of a local edit exit 1 (`drift_unresolved`) or exit 0 with a warning?
- **Who decides:** Operator.
- **Options:** (a) Keep exit 1: scripts notice kept edits, but unattended upgrades fail on a designed, non-destructive outcome after the migrations have already been committed. (b) Exit 0 with a prominent per-file warning, and `--dry-run` predicts the same code: this breaks the exit-code contract (a one-line `SUCCESS_KINDS` change). (c) Exit 1 until a per-file acceptance is recorded: this needs a new product surface.
- **Recommendation:** (b). Keeping a user's edit is the designed outcome, and nothing is lost. Option (c) adds a surface, which R4 warns against. The false-drift argument has also weakened since #702 closed.
- **Evidence:** `upgrade/outcome.py:68,85@e7ad884e`. ADR open decision at `docs/adr/4.x/2026-10-04-3-upgrade-reports-one-outcome.md:87-93`. The 5 Oct comment shows that both "resolve" paths discard the edit (#5677 is open).
- **If ruled:** remove the label, update the ADR status, and narrow to the `SUCCESS_KINDS` change, the dry-run parity and plainer per-file wording.

### #6175 Run architectural docs gates on docs-only changes
- **Status:** NOT-A-DECISION (delivered: docs-only diffs now select the dead-src-path gate through the scan-scope routing, #6994)
- **Decision:** None remains. The residual named on 19 Oct (docs-only coverage of `test_no_dead_src_path_literals.py`) is routed.
- **Who decides:** Operator (confirm closure only).
- **Options:** (a) Close as delivered. (b) Keep it open only if a docs-only gate other than these two is still named.
- **Recommendation:** (a). Gate selection derives triggers from `scan_scopes`, and a scope-only diff runs the gates whose scope it touches.
- **Evidence:** `.github/ci-module-registry.yml:1270-1289,1329@e7ad884e` (`{gate: tests/architectural/test_no_dead_src_path_literals.py, globs: ['docs/**']}`) and `scripts/ci/gate_selection.py:503-527`. The docs-index freshness half landed in #6184 (19 Oct comment).
- **If ruled:** remove `triage:needs-decision` and `triage:needs-revision`, and close as completed, citing #6994.

### #7152 Corpus fallback parity loss from live remote probes
- **Status:** ANSWERED for its stated question (Operator, 3 Nov: a separate governed repair, not folded into other PRs. The receipts step landed in #7160.) The repair choice is still open but waits on evidence.
- **Decision:** (follow-on) How should the corpus lane stop depending on live `ls-remote` timing, once receipts from a red run confirm the timeout hypothesis?
- **Who decides:** Operator.
- **Options:** (a) One shared remote-heads snapshot read by both the reader and the oracle, inside the test only: deterministic, and production stays fail-closed. (b) A longer probe timeout in CI: cheap, but still flaky. (c) Retire the live-remote equality cases from the blocking lane (R4: retiring a check is valid), and keep the offline cases.
- **Recommendation:** (a), after a red run's receipts confirm the hypothesis. It keeps the parity guarantee without weakening the #4979 fail-closed semantics. Use (c) if the receipts show the remote cases protect nothing extra.
- **Evidence:** The receipts are at `tests/contract/test_mission_status_reality.py:2431-2452@e7ad884e`. The parity test is at `:2881`. `LS_REMOTE_TIMEOUT = 5.0` is at `kernel/git/remote.py:48`. Comments of 3 Nov and 5 Nov (a green run of the same diff).
- **If ruled:** remove the label, retitle as the governed repair, and park it until a red run's receipts exist.

### #7162 WP-scoped subtask advice in CLI help
- **Status:** NOT-A-DECISION (the template half is gone with #8393, and the legacy `missions/*/tasks-template.md` copies are absent; what remains is a small help-text edit)
- **Decision:** None at Operator level. Classify each `mark-status` example as one of: WP known, add `--wp`; or a deliberate unscoped example.
- **Who decides:** Operator (only to confirm the narrowing).
- **Options:** (a) Narrow to the `agent tasks` help examples and the help snapshot, then implement. (b) Close: `--wp` already appears in one example, and the code-emitted advice is fixed (#7130).
- **Recommendation:** (a). The 21 Dec assessment already says to narrow it to the CLI help examples. The "frozen help" constraint belonged to #7130's Mission, which has ended.
- **Evidence:** Unscoped `mark-status T001` examples are at `cli/commands/agent/tasks.py:1052-1067@e7ad884e`. `src/specify_cli/missions/*/templates/tasks-template.md` is absent at e7ad884e. Template wording belongs to open-packs #236.
- **If ruled:** remove the label, rewrite the body to the narrowed scope, and mark it ready.

### #7163 Accepted evidence after history compaction
- **Status:** OPEN
- **Decision:** Should Core build a canonical way to supersede accepted-dossier evidence whose anchors no longer resolve, or accept that frozen dossiers stay historical?
- **Who decides:** Operator.
- **Options:** (a) Close as not planned: frozen dossiers stay byte-identical, and the issue and PR comments already serve as append-only supersession notes. (b) Add an append-only supersession record with a named authority, which is new artifact machinery. (c) A full artifact-authority migration for accepted evidence, the largest option.
- **Recommendation:** (a). The 21 Dec assessment calls it "not a defect; no 4.0.0 relevance". R4 says to add no replacement mechanism by default. The sibling #7147 is closed.
- **Evidence:** 21 Dec Milestone assessment comment (moved to Backlog). Four instances recorded in the 5 Nov comments, none with a runtime regression.
- **If ruled:** (a) close as not planned. (b) or (c) remove the label and redirect to Wayfinder for the authority design.

### #7166 Identity reads under a successful explicit Git context
- **Status:** OPEN
- **Decision:** When `GIT_DIR`/`GIT_WORK_TREE` selection succeeds, is that selection the intended repository context (A), or does the physical Mission path override it (B)?
- **Who decides:** Architect.
- **Options:** (a) A: honour the explicit selection as caller intent and document it at the ownership seam. This follows Git's own semantics, and a mistaken override reads the selected repository. (b) B: the physical path is authoritative, and a mismatch is detected at placement admission. This needs compatibility coverage and a recovery path, and it risks breaking legitimate external-gitdir setups.
- **Recommendation:** (a). There is no failing witness. B adds new enforcement and a migration with no observed defect, which goes against R4.
- **Evidence:** `read_tracked_meta` is at `mission_metadata.py:542@e7ad884e`. `_meta_checkout_prefix` runs `rev-parse --show-prefix` at `:669-693`, unchanged since the 21 Dec assessment. #1878 is open.
- **If ruled:** remove the label. With (a), narrow to a docstring and user-doc note plus one intentional external-gitdir test. With (b), it becomes a #1878 child implementation issue.
