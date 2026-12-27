# Core issue triage — open-kitty/spec-kitty, 27 December 2026

**Status: ADVICE ONLY.** Nothing has been written to GitHub. The Operator confirms a specific list; then exactly that list is applied, each closure with its own reasoned comment and the Claude Code footer.

- **Op:** `01MAV6X9H6DYWXWG7DJBYR9NGE` (planner-priti; `spec-kitty dispatch`, topic branch `claude/core-issue-triage-*`).
- **Scope:** all 662 open issues (read 27 Dec, 07:20 UTC).
- **Baseline:** Core `origin/main` at `0544370f`. Wayfinder `docs/plans/roadmap.md` (updated 25 Dec) and `open-decisions.md`.
- **Method:**
  - Nine planner-priti subagents worked in parallel, one per milestone slice. Each was loaded from the installed profile file, because no Charter provider is established in Core (`CHARTER_PROVIDER_NOT_ESTABLISHED`).
  - **Then an opposed reviewer (reviewer-renata, also loaded from the installed file) tried to refute every close-now proposal.** It also checked the 86 issues where this pass disagreed with the dispatcher's unreviewed first pass (Wayfinder branch `ops/triage-first-pass-2026-12-27`, `a6c9843`), along with every P0 call and the Cloud Kitty rule.
  - The reviewer is a different agent with a different brief from the triage squad, which does not by itself make it independent. It read the issues, origin/main and the merged PRs itself.
- **Limits:**
  - spec-kitty-charter, open-packs, spec-kitty-events and spec-kitty-planning returned 403 from this session, so claims about their state are unverified.
  - Many "keep" rows rest on the issue data and the 21 Dec assessments rather than a fresh code check. Close rows were verified positively.
  - Only a few reproductions were run: #3048, #5225, #5677, #2315, #6176 and #6835. #4937 still needs one before it closes.
  - The milestone "Done when" texts were read at 07:20 UTC.

## Roadmap frame used for priority

1. **4.0.0 gate:** the governed Charter qualification (#8410, M2), plus "no open P0 Bug" (A2, 19 Dec).
2. **Destination, not a release prerequisite:** definition-driven execution under #8538, owned by Cloud Kitty.
   - S1 has landed: #8565, merged 25 Dec.
   - S1b, S2b, S3, S4, S5 and S6 have not. Issues their surfaces replace are "supersede once it lands" and stay open.
3. Events facts go only through the Events services' clients (part of #8538). Events integration does not gate 4.0.0.
4. Priority rule: operational utility before release administration; purpose before proxy (DIRECTIVE_056).
   - Defects that break or lie in real operator journeys rank high.
   - Coverage, metrics and enforcement-for-its-own-sake rank low.
5. Close candidates:
   - work on retired surfaces (Saving Grace, sync, hosted, Team Kitty, tracker, dashboard, PyPI);
   - work that depends on private or wind-down repositories.


## Totals (after the opposed review)

| Disposition | Count |
|---|---|
| keep | 470 |
| narrow | 94 |
| close completed | 31 |
| close not planned | 28 |
| supersede once lands | 21 |
| supersede | 11 |
| move | 6 |
| split | 1 |


Priority changes proposed: 184, mostly P2→P3 deferrals and P1→P2 where the fault is loud and recoverable. No new P0 is proposed. Issues flagged cloud-kitty: 59; their priority is left as it is.


## Decisions that need the Operator

Ordered by consequence. Every other row is a recommendation you can confirm in bulk.

### A. Release gate (M2)

1. **#5458 and #5464 are open P0 Bugs. Both still fail in the 26 Dec nightly (run 51931559759, "Open-P0 reproductions").**
   - #5458: a work package with no implementation reaches `approved`.
   - #5464: `accept` exits 0 and `consolidate` lands code that violates the Mission's negative invariant.
   - Both are false-success defects. On 22 Dec you deferred them to Undertaking II, but M2's "Done when" says "no open P0 Bug".
   - **Choose:** fix them before 4.0.0; or record an explicit gate exception on #8410; or re-rate them, with a stated reason.
2. **#8410 (the M2 gate) has no priority label, and its body's composition table is stale.** The 22 Dec decision and the interim run (rc.10 with Open Packs v0.4.0, 18 of 18 passing) appear only in comments.
   - Proposal: set P0 (planned-work priority, not a defect) or P1.
   - Proposal: edit the body so the composition it qualifies is named in one place.
3. **M1 is delivered:** #8393 merged, #8389 closed, and Core pins the rc.10 client. Only #8462 still fits M1.
   - **Choose:** close M1 after #8462, or move #8462 and close M1 now.
   - The milestone text names rc.7, which is out of date either way.

### B. P0 calls (none proposed)

The opposed reviewer agreed that none of the following should be raised to P0:

| Issue | Verdict | Why |
|---|---|---|
| #5677 | stays P1, narrowed | `doctor --fix` regenerating derived command skills is directed by #6113 FR-001. The residual is that it does not name what it replaced and over-counts "Repaired". |
| #7121 | stays P2 | Reproduces by code reading (`phase_teardown.py:585-598`), but needs an unresolvable coordination placement plus a commit inside a narrow race window. You choose the fix option (1, 2 or 3 in the issue). |
| #5471 | stays P1 | Reachable only from below the 3.2.7 upgrade floor. |
| #5933 | stays P1 | Loud (exit 1), but no route finishes the teardown. |
| #6300 | stays P2 | A false "clean", but with a `--json` workaround and no CI gate depending on it. |
| #4937 | closes completed | Both refusals already exit 1. The squad's P1 raise is rejected. |

**Say if you want any of these escalated anyway.**

### C. Nightly P0s: test defects, proposed as P1 Tasks

#8572, #8573, #8582 and #8488 were opened by the nightly as P0 Bugs. All four are stale tests asserting behaviour that a merged PR deliberately changed:

- #8572 and #8573: after #8548. The tests are in an out-of-matrix directory, so PR CI never ran them.
- #8582: after #8571.
- #8488: after Afterimage Q1.

**Proposal:** retype them as Task, P1, M8, and leave them open to auto-close when green. #8488 is the most urgent of the four: all 41 acceptance BDD scenarios are blind until its fixture passes `--mission-type`.

**One product question from #8548:** a pip hint of `pip install --upgrade --pre` moves stable users onto release candidates after GA. Revisit it at 4.0.0 GA.

### D. Closures resting on a judgement rather than delivered code

Confirm or refuse each one:

- **#135:** orphan specs branch. The placement seam already keeps churn off the target.
- **#5351:** leave ruff PT018 off.
- **#3959:** shared test venv, which conflicts with the #7760 ruling.
- **#5075:** split it. Close the CI mutation lane under ADR 2026-04-20-1, and open a small Task to delete the two dead `_3115` mutation plugins.
- **#1059, #3446, #5084:** each proposes new enforcement machinery, which M12 says not to add by default.
- **#2730:** the remaining "repository root checkout" internal rename is accepted under M12.
- **#5162:** an unbounded historical sweep, which DIRECTIVE_056 rules out.
- **#3047:** weekly RC cuts. The prerelease update checker is already delivered in `channel.py`. RC cadence is release administration.
- **#7185, #7256, #7912:** one-off CI or git transients with no recurrence on open-kitty.
- **#7935:** record-only; the residual is documented in code.
- **#7496:** its fixture targets are below the 3.2.7 floor.
- **#4902, #7858:** accepted or unreproduced Windows limitations.

### E. Moves out of Core

GitHub transfer is GraphQL-only, so each move is a recreate in the owning repository with a "Moved from" header, then a `not_planned` close here.

- #3056 → spec-kitty-charter.
- #5193, #7821, #5093, #8512 → open-packs.
  - **#7821 is flagged cloud-kitty:** since #8565 the withdraw edge belongs in the software-dev lifecycle definition.
- #2789 → spec-kitty-events.
- **#5093, choose:** move it, or close it as not planned.
- **#901, choose:** close it, or re-home it.

### F. Responsibility and scope questions

- **#6469:** narrow to the in-repo scope of the 19 Oct ruling (P3). The opposed review refused closing it.
- **#4122:** blocked on `spec-kitty-planning#2660`, which this session cannot read (wind-down). **Choose:** narrow it to Core's own scope, or hand the integration-shape question to Wayfinder (Native Kitty D2 and D3).
- **#6101:** depends on the spec-kitty-qa repository; its state after the wind-down is unverified. Same choice: narrow or close.
- **#5497:** keep or retire the dead-symbol gate. #3508 (contributor PR #8343 open) and #5200 depend on that ruling.
- **#8390:** keep as Core research, or close as Wayfinder input.
- **#7627:** a Core verb, or an Events read-service export?
- **#8598 and #8590:** where issue-verdict gating of `move-task` belongs.
- **#8570:** the charter's "Issue branch first" line.
- **#2539 and #2540:** the pack-trust declaration (#2541 stays deferred).
- **#2973:** does it wait on Wayfinder's open "representation of a refusal" decision?
- **#1746:** does the mission card overlap the Mission Status Read API and #8538?
- **#6940:** is a glossary still wanted, now that #8579 retired its source and pages?
- **#637:** does CLI-owned checklist state survive definition-driven execution?
- **#5282:** fix the `rebase` consolidation strategy, or retire it?
- **#7120:** narrow it (size-based default topology and #7894 cover most of it), or close it?
- **#7543:** reduce it to a pointer epic, or close it?
- **#2685 and #5069:** both add enforcement (DIRECTIVE_056). Narrow or close?
- **Open design calls the issues themselves ask for:** #5784, #5871, #5791, #5712, #8124, #8125, #8199, #8255, #5985, #7337, #7986.
- **Priority alignment:** #8358 is P3 and deferred, but its acceptance case #8387 is P2.
- **Milestone gap:** no milestone fits post-4.0 Charter-consumption work such as #8380. **Choose:** M7, or a new functional milestone.

### G. Cloud Kitty (coordinate before applying)

- **Issues flagged cloud-kitty keep their current priority.** The squad's changes to #957, #2819, #8470, #8427 and #2849 are reverted in the table, and the proposals are noted for Cloud Kitty instead.
- **Three close-now rows touch Cloud Kitty work. Tell Cloud Kitty before applying them:**
  - #3420: superseded now; #8565 runs definition-declared guards.
  - #5211: superseded by #8565.
  - #8379: duplicate of #8538.
- **Confirm with Cloud Kitty that the rebuild replaces:**
  - #5629, #5735, #5737, #5841 and #5842;
  - the S3 cluster (#3932, #4898, #3975, #5970, #4518, #5456, #7563);
  - the S4 cluster (#3894, #3965, #3966, #3967).
- These issues are not native sub-issues of #8538, which has none: linkage rests on body references only.

## Small live defects the review found that have no issue

1. `verify_enhanced.py:371` tells operators to "run spec-kitty init --here", but no `--here` flag exists. It is a remedy that cannot work. File it as a small Bug, or fold it into #3987, which is otherwise P1→P3.
2. **M12 residue:**
   - `_events_tail_logs.py:115` keeps a `glossary` tail kind that reads a log nothing writes, and cites the deleted `src/glossary/events.py`.
   - `state/contract.py:422`.
   - File one M12 Task for both.

## Label needs for the cross-repo consistency session

No label definitions are proposed here. These are observations only.

- **`domain:charter`** now has no code domain in Core, since `src/charter` is deleted. It is still on #2400, #5099, #2703, #4182, #3042, #4363 and #5917. Decide whether it is re-scoped to the provider seam or retired.
- **Ownership of in-flight work:** there is no marker for "owned by an in-flight umbrella or its slices" (Cloud Kitty, #8538), or for "supersede once N lands". Both are carried in prose only.
- **Nightly escalation:** it stamps every red as a P0 Bug. There is no type or label route for "red because of a stale test".
- **Old-version defects:** no convention marks a defect present only in an older release that will not be patched (#8397, #8461).
- **Deferral:** `status:deferred` with a "Reopen when" line on an open issue (#7686, #8470), against closing as not planned with a reopen trigger. Pick one convention.
- **Possibly stale labels:**
  - `triage:needs-revision` on #6152, #6469, #6471, #6472 and #6479.
  - `status:triage` on #8442, #8451 and #8461.
  - Bot-set `status:ready` on items now narrowed.
- **Synonyms:** `design-spike` and `research` are used interchangeably (#752, #891, #1646, #4122).
- **Harness adaptation:** no label marks it as a responsibility apart from `domain:skills` content (Native Kitty D3); the Core/open-packs line depends on it.
- **Legacy labels:** none on partly-residue issues (#4414 and #1801, Team Kitty; #5122, tracker).
- **Missing `domain:*` labels:**
  - #6721, #7197, #7735, #7736, #7749, #7750, #7751, #7766, #8153;
  - #6959, #7488, #8151, #8451, #4666, #4017.
- **Cross-repo split half:** #2771's half is at `spec-kitty/spec-kitty-open-packs#217`, in the closing org. It may need re-filing in `open-kitty/open-packs`.


## Proposed closures, supersessions and moves (final, after the opposed review)

A draft closing comment for each is in Appendix A; the reviewer's findings are in Appendix B.

| # | Title | Final disposition | Evidence | Review |
|---|---|---|---|---|
| #135 | Put specs into orphan branch | close not planned — Operator decision (cite placement seam, ADR 2026-11-06-3) | Orphan specs branch never built; Mission topic branch (ADR 2026-11-06-3) and coord branch already keep lifecycle churn off target; reporter silent since Jul; no roadmap objective. | review amend: Orphan-branch proposal is undelivered (07-04 adversarial check refused closure for that reason). Real ground for not-planned is design, not silenc |
| #425 | Define canonical JSON schemas for structured planning artifa | supersede by #1676 | Parent PRD #424 closed. #1676 (its native parent) holds the remaining need. Under D8, artefact schemas come from the recorded Mission Type definition. Clean-out Op 01MAD180 already proposed folding it. | review uphold: #424 closed; #1676 open; 21 Dec clean-out already proposed folding. |
| #648 | Host the project docsite on doc-kitty (History, Vision, Road | close completed | The docsite is on doc-kitty (#6938 cutover, #6943 DocFX retired, #8596 doc-kitty 0.9.1). Visions and product-line framing were retired by #8579. The roadmap lives in Wayfinder. Glossary is tracked in #6940. | review uphold: #8596/#6943 merged; #6940 open for glossary; vision/roadmap retired or moved to Wayfinder. |
| #901 | Spec Kitty 4.0 central /spec-kitty governed front door | close not planned | Its premise is retired: Core loads no doctrine, `dispatch` loads no governance by design (FR-015, dispatch.py:59), and Team Kitty moments are retired. All 5 children are closed. A routing skill would belong in Open Packs | review uphold: All children closed; doctrine-loading/charter-clause/synthesizer effects retired with governance; `dispatch` is the lightweight front door. |
| #1059 | Legacy cleanup: compatibility inventory and sunset policy | close not planned | The proposal is new machinery: a registry, a CI guard and doctor output. Saving Grace (#8393) and #8576 deleted the legacy surfaces wholesale. M12 says add no replacement enforcement by default, and delete before catalog | review uphold: Proposal is pure mechanism (registry, CI guard, doctor). M12 disposition (Operator 21 Dec) permits retire/accept and "no replacement enforcement  |
| #1928 | Code smells — reduce ruff / mypy --strict / Sonar debt | supersede by #1932 | 3 of 46 children are open (#4304, #5084, #5917). #5917 is now the single home for strict-mypy debt (23 Dec). The epic's goal ("trend to zero") is a metric target, which M12 rules out. Re-parent the children to #1932 (#43 | review uphold: #1932 open; epic target is a metric (M12 rules out). |
| #2093 | WP-metadata authority split: static design-intent stays fron | close completed (05 Jul ruling; #2684/#2816 delivered; residue #2849) | Dynamic half shipped (#2817 InnerStateChanged); remaining WP-metadata authority split is the authored-lifecycle/write-transport rebuild (#8538 S5). Supersede once #8538 lands. | review reject: The 05 Jul ruling answered the question; #2684 and #2816 are closed completed; residue is #2849. The squad's "remaining half is S5" rests on unla |
| #2400 | Metadata & profile authority — enforce single canonical sour | close completed (profile half retired with governance; metadata half delivered by #2684/#2816) | 12-21 note: profile-loading half gone with governance (SG); remaining metadata-authority half is #2093's scope. | review amend: #2093 is itself closable: its question was answered by the 05 Jul architect ruling and its dynamic half shipped (#2684, #2816 closed completed); r |
| #2617 | build-aware `upgrade --project`: newer builds, same version | close completed | Ledger-diff selection retired the version window (`upgrade/registry.py:87`, ADR 2026-10-17-1). A same-version run still passes (upgrade.py:2885) and ends in surface repair. | review uphold: Confirmed: `MigrationRegistry.get_applicable` (registry.py:86ff) selects by ledger-diff and discards `from_version`; a same-version build with a  |
| #2730 | Track 2: Sense-C "repository root checkout" symbol rename | close not planned | The parent #2653 and Track 1 (#2729) closed completed, so the glossary disambiguation is done. What remains is an internal rename of about 490 occurrences (`primary_feature_dir_for_mission` and others in `mission_runtime | review uphold: Parent #2653 and Track 1 #2729 closed; internal rename with no operator effect. |
| #2788 | E2: `lanes write-scope --json` external read-model projecti… | close not planned | No named consumer remains: the dashboard is deleted (#5530), the orchestrator-api withdrawn (#8578), Team Kitty retired. Its "#956/MissionRegistry" anchor is closed. Reopen with a consumer (DIRECTIVE_056). | review uphold: No consumer; #956 closed; external readers use the Read API (events) boundary. Alternative: move home:events. |
| #2789 | E3: schema-versioned `--since <cursor>` read-contract on th… | move home:events | A journal-read cursor belongs to the Events read service: Core reads only via its client (25 Dec ruling 1). #7627 depends on it. | review uphold: Journal cursor belongs with the read service. |
| #2961 | Post-merge review: retired retrospective path; baseline anch | supersede by #3996 | B1 delivered: the skills now cite `kitty-specs/<slug>/retrospective.yaml`, and there is no `.kittify/missions/...` path in `assets/skills`. B2 (the baseline is the target tip, `phase_advance.py:481`) is #3996's defect. | review uphold: B1 verified delivered: skills cite `kitty-specs/<slug>/retrospective.yaml` (mission-review SKILL.md:43, implement-review :900). #3996 open, cover |
| #3024 | Migrate docs/context glossary entries into internal pack | close completed | Narrowed scope is settled. docs/context stays the Contextive source, gated in CI (#8307; Makefile:37, ci-router.yml:1179). The internal pack is no longer loaded (17 Dec). src/specify_cli/glossary is absent. #8579 trimmed | review uphold: `src/specify_cli/glossary` absent; docs/context kept and gated (PR #8307 merged; Makefile:37). Decision is de facto; say so in the comment. |
| #3047 | Automatic weekly release-candidate cuts | close not planned (update checker delivered in channel.py; weekly cadence not planned) | It is built on PyPI publication (retired; release index ADR 2026-12-15-1). An unattended cadence conflicts with Operator-cut tags and with "we ship when it works" (22 Dec). | review amend: Better evidence than the squad gave: the prerelease-aware update checker is delivered (`core/channel.py`, `SPEC_KITTY_PRERELEASE`, `upgrade_probe. |
| #3048 | Home-dir fan-out installs all agent command dirs | close completed | PR #8045 (de1f619a, 10 Dec): startup only refreshes configured agents' existing files and never first-installs. Repro on 0544370f: zero agent-home writes for `--help`, `doctor --help` and `agent tasks status`. | review uphold: PR #8045 merged 10 Dec; squad repro on 0544370f (not re-run by me). |
| #3056 | Progressive disclosure: instruct agents to fetch linked arte | move (home:charter) | ADR 2026-07-28-1 retired from Core. `docs/adr/RETIRED.md:62` names the owner as Charter (`open-kitty/spec-kitty-charter`) under ADR-0007. Doctrine delivery is not Core's after Saving Grace. Native Kitty D4 states the pri | review uphold: RETIRED.md row for ADR 2026-07-28-1 names Charter as owner (verified). |
| #3071 | FR-007 follow-up: route #2663 implement-partition + #2966 st | close not planned | Premise reversed: #2160 closed completed; implement arm already partitions (09-14 comment). Residual 'route via write seam' guarantees nothing new; status writes move to Events transport (#8538). | review uphold: Deferral premise reversed (14 Sep comment). |
| #3154 | Migrate CLI compat identifiers to Team Kitty vocabulary | close not planned | Team Kitty was retired (25 Dec). #8576 removed the hosted and TeamSpace residue. Only one docstring hit is left (`migration/mission_state.py:2039`). The issue depends on the private Priivacy-ai/spec-kitty-saas#704 (wind- | review uphold: One `teamspace` hit left in src (mission_state.py); Team Kitty retired 25 Dec; depends on a private repo. |
| #3420 | [ADR-1/2] Re-home gate binding onto the unified MissionStep… | supersede by #8538 (now) | `MissionStepContract`/GateBinding deleted by #8393. `review/gate_bindings.py` is now an interim constant, "removed by the lifecycle transfer". Definition-declared guards landed in #8565. | review uphold: `MissionStepContract` absent in src; `review/gate_bindings.py` is the interim constant. Rests on landed work (#8565 is an ancestor of main: compa |
| #3445 | Configurable-strictness reviewer independence | supersede by #8358 | The 13 Dec proportionate-review ruling makes independence relational. The Operator ruled on 21 Dec (on #8387) that the rule change belongs in #8358. A configurable identity-strictness knob would extend the rule being rea | review uphold: #8358 open; Operator ruling on #8387 puts the rule change there. |
| #3446 | Contract registry: payload-contract kind + handoff-packet-v1 | close not planned | It extends the registry schema, loader and doctor gate. That is new enforcement machinery, which M12 says not to add by default. `handoff-packet-v1` is already governed by its ADR and `docs/contracts/handoff-packet-v1.md | review uphold: Registry, loader and handoff contract exist; extending the registry is bookkeeping with no guarantee anyone relies on. Weak but acceptable. |
| #3451 | move-task double-increments the review-cycle counter | close completed (cite #7571) | `tests/integration/test_review_cycle_rejection_only.py` pins exactly +1 per `move-task --to planned` rejection, and `test_review_cycle_counter.py` pins the counter as a no-op on implement. It was repro-needed for 4 month | review amend: Stronger evidence: the 12 Nov reproduction (+2 when the reviewer writes a cycle) names #7571 as the cause, and #7571 is closed completed. The +1 p |
| #3652 | `$HOME` self-qualifies as a project (.kittify marker) | supersede by #8255 | The destructive upgrade from `$HOME` now refuses: an unknown version has no ledger evidence (`upgrade/floor.py:119-155`, PR #8252). Telling the states apart is #8255 case 4. | review uphold: #8255 body names "every command run from a non-git directory under `$HOME`" (case 4); destructive upgrade now refuses. |
| #3926 | merge: coord-triple teardown deletes the branch before remov | close completed, after addressing the 1 Oct recurrence and three residuals | PR #4378 (f194d10956) orders worktree->branch->flatten, raises CoordinationTeardownError; tests/consolidation/test_coord_teardown_order_3926.py; cleanup now resumable (cleanup_started, consolidate.py:638). | review amend: #4378 merged and its test exists. A 1 Oct report (zohar) shows the teardown failing again with no recovery; `cleanup_started` (FR-035, phase_teard |
| #3943 | Run fast tier and architectural gates on the merged mission | supersede by #3966 | Running the Mission's verification on the merged tree is #3966's 'mission-declared contracts against the true merge candidate'; Core-suite specifics are this repo's own gates. | review uphold: Mission-declared verification against the merge candidate covers it. |
| #3959 | Share the pytest test-venv across lane worktrees | close not planned | Sharing a source-carrying test venv across checkouts contradicts the operator ruling of 2026-12-23 (#7760): every checkout is tested with its own environment. | review uphold: Stronger reason than the squad gave: the shared test venv is `pip install -e REPO_ROOT` (tests/conftest.py:1140). Sharing it across worktrees giv |
| #4363 | 10 of 27 occurrence_map.yaml fail their own schema | close not planned | `src/charter` is gone. The schema now lives at `specify_cli/assets/schemas/` and has a canonical template (`assets/templates/occurrence-map-template.yaml`). Landed maps are immutable history, and a corpus validator would | review uphold: Schema and canonical template exist under assets/; landed maps are history. |
| #4625 | safe-commit refuses main while specify targets it: two branc | close completed | Create now mints a Mission topic branch on every target (ADR 2026-11-06-3); --commit-to-target is the explicit per-Mission opt-in; charter-commit flow gone with governance (4.0.0). #4632 folded. | review uphold: Create mints a topic branch by default (`topology_source`, mission_creation.py); `--commit-to-target` is the explicit opt-in; charter-commit flow |
| #4793 | Epic: complete TeamSpace→Team Kitty rename | close not planned | The target term was retired (Team Kitty retired 25 Dec, hosted removed in #6164). #8576 deleted the TeamSpace residue and renamed `teamspace-blocker` to `blocker` with no alias. #7389 removed the dry-run flag. One docstr | review uphold: Same as #3154. |
| #4802 | Evidence gate made non-blocking; orchestrator merge path ung | close not planned | #8578 withdrew `orchestrator-api` (merged 26 Dec, ADR 2026-12-25-1). No `orchestrator_api` remains in src. CLI `consolidate` runs `_assert_mission_terminal_ready` (`phase_claim.py:152`) before any mutation, so the docstr | review uphold: API leg removed (#8578); 26 Dec comment itself says closeable; `blocking=False` at merge_gates.py:193/199 is now harmless because CLI consolidate |
| #4824 | Escalate 5 CI/release facts from local memory into docs | close not planned | A process artefact made of pre-Convergence facts (Blacksmith, integration-tests-*). Its own body says several are stale. The live CI is documented in CLAUDE.md and the workflows. | review uphold: Stale pre-Convergence facts; low value. |
| #4902 | Windows 11: RC4 still cannot install on a real desktop | close not planned | No command or output was ever captured. The only Windows evidence (comment) shows rc4 installs fine, and the diagnosed failure (#4923) is closed completed. The install route has since moved to the release index. | review uphold: Same-day comment: rc4 installs fine on Windows 11; diagnosed failure #4923 closed completed. Say "reopen with output". |
| #4937 | move-task gate refusals exit 0 | close completed after one repro (both refusals exit 1) | A false success to every harness that branches on `$?`, in the operator-betrayal class. Not re-run on main; the generic `_output_error` path does not exit by itself. Needs a repro on main before any escalation. | review reject: Both refusal paths are `RefuseExit1` guards (`_guard_*` in tasks_transition_core.py) and the shell raises `typer.Exit(1)` (tasks_move_task.py:227 |
| #5041 | Decision: canonical home for shared Rich console seam | close completed | The decision was made: the Architect ruled (b), a kernel-owned output adapter (21 Dec, Op `01MAD6SJ`, comment on this issue). Implementation is #2634. | review uphold: Architect ruling (b), 21 Dec; implementation is #2634 (open). |
| #5052 | Perf-budget: doctor-ops sweep exceeds 2.0s | close completed (no longer reproduces; no root cause found) | Test still asserts 2.0s (test_doctor_ops.py:565). The weekly performance job passed on the 2026-12-13, 15 and 20 nightlies. Escalations #5049 and #7914 were auto-closed on green. | review amend: Weekly perf job 2026-12-20 (job 156055867758): 124 passed, 1 skipped, including this `@pytest.mark.performance` test, still at budget 2.0 s (test_ |
| #5053 | 3-way merge-resolution attribution is unattributable under t | close completed (acceptance met: the documented permanent REFUSE) | Strict xfail test_squash_three_way_merge_resolution_is_unattributable says 'soundly unfixable'; #7626 narrowed it to hand resolutions committed onto the target. Fail-closed accepted residual. | review amend: The acceptance asks for a recorded direction "or a documented permanent REFUSE". The strict xfail reason (test_reconciliation.py:2271ff) now recor |
| #5064 | Dev env: one sync command yields every tool | close completed | ruff and mypy are in the `dev` group (#7415). The gates skip with a `uv sync` hint (#8336). `uv sync --frozen --all-extras` is the documented route and includes `test` (#7760, CLAUDE.md). radon is not referenced in Core  | review uphold: ruff/mypy in dev group (#7415); skip hints (#8336); radon is Mission Type step text. |
| #5075 | Mutation plugins must prove they took effect; restore lane | split: close the CI-lane half not planned (ADR 2026-04-20-1); new Task to delete the two dead _3115 mutation plugins | ADR 2026-04-20-1 (Accepted) keeps mutation testing local-only. A mutation score is a proxy (DIRECTIVE_056). Two of the four scripts/mutants plugins target sync tests that have been retired; deleting them is campsite work | review amend: The 26 Sep triage explicitly asked for an Operator decision. The ADR covers the lane half. The two plugins whose targets are gone (`test_saas_clie |
| #5084 | Class-level fail-open audit: lint for permissive defaults | close not planned | It proposes a new lint class. Its parent meta-tracker #5059 is closed. M12 says no new enforcement by default, and fail-open instances are filed and fixed one by one where found. | review uphold: New lint class; parent closed; M12 no enforcement by default. |
| #5093 | Mission tracers: auto-seed at create, warn at accept | move (home:open-packs) | Mission tracer files are this repository's charter practice, not Core behaviour. Seeding them at create bakes doctrine into Core (ADR-0007). They belong as a definition-supplied artefact or step. The procedure half is al | review uphold: Tracer seeding is doctrine-shaped (ADR-0007). Flagged needs-operator already. |
| #5101 | Asset-preservation tidy-ups: byte-identity + dirty seam | close not planned | Both subjects are gone. `runtime/migrate.py` (`classify_asset`/`filecmp`) is not on main. The cross-package caller `doctrine/sources/git_source.py` left with `src/doctrine` (#8393). No `_dirty_entries` importer remains. | review uphold: Subjects absent on main (not re-verified beyond squad). |
| #5122 | Epic: External-content intake & import lifecycle | close not planned | Children #706, #436, #695 closed. The `--from-ticket` half is tracker, retired (ADR 2026-12-17-1). Only #1638 remains, and it stands alone. | review uphold: #1638 open; tracker half retired; 21 Dec note proposed exactly this. |
| #5162 | Audit: strip WP/T-id labels from pre-existing tests | close not planned | An unbounded, suite-wide mechanical sweep, which DIRECTIVE_056 rules out ("no unrelated historical cleanup"). Tests are cleaned when touched, under the campsite rule. | review uphold: Unbounded sweep; campsite rule. |
| #5193 | Pack skills: share agent commands through charter packs | move (home:open-packs) | ADR 2026-09-27-1 retired from Core. `RETIRED.md:68` names the owner as Open Packs (ADR-0007). The Core implementation (`src/charter/offering/pack_skills`) was deleted with Saving Grace. Serving goes through Charter (char | review uphold: RETIRED.md:68 names Open Packs as owner (verified). The first pass's close-not-planned is equally valid; Core has nothing left. |
| #5211 | Generate step prompts from action / mission type / repo sha… | supersede by #8565 (now) | S1 WP06: prompts are "the generic authored prompt plus the declared moves". Prompt content is authored upstream (Open Packs/Charter, #8393). The parent #3896 is closed. | review uphold: #8565 merged and on main; prompts are authored upstream. |
| #5225 | upgrade/agent config sync fails in a worktree (Owner effect  | close completed | Repro on 0544370f: `agent config sync` in a linked worktree exits 0 with no conflict. `upgrade` refuses on purpose with `UPGRADE_IN_WORKTREE` and a remedy (`upgrade/checkout_guard.py:43`). Related fix #7783. | review uphold: Squad repro on 0544370f; `UPGRADE_IN_WORKTREE` refusal with a remedy is deliberate. |
| #5351 | Decide whether to enable ruff PT018 (composite assertions) | close not planned — Operator decision (PT018 left off) | The quality rules (PT011/012/017/030/031) are enabled. PT018 is a readability rule, and the note of 21 Dec says a baseline is not the outcome. Leaving it off is the decision. | review amend: The issue was narrowed (23 Dec) to "decide on PT018". The squad supplies the decision; nobody has made it. Present it as a recommendation for the  |
| #5553 | CI Aggregate: verify skip-if-green re-point live | close completed (CI Aggregate runs 52013166488, 51956596877) | A one-off post-merge observation task from Oct (#5510). A fault would surface as a failed or fallback aggregate run. No report was made in nearly 3 months. Low confidence: there is no positive record of the check. | review amend: Positive evidence found: CI Aggregate runs 52013166488 (#8596, head 67de429c) and 51956596877 (#8585, head fd94daea) re-pointed `SOURCE_RUN_ID` fr |
| #5797 | [epic] src/runtime/next/ advance-mode wedge cluster — query↔ | close completed | Meta-tracker: #5669, #5310, #5670 closed; only #4898 open and already a sub-issue of #2017; lifecycle rule says close. | review uphold: Children #5669, #5310, #5670 closed; #4898 open under #2017. |
| #5841 | runtime_bridge io/composition import cycle | close completed (cycle gone on main) | Live on main. The `next` runtime bridge is rewritten by #8538 S3, and the Operator paired this with #5842 as one Mission. Supersede once #8538 lands. | review reject: `runtime_bridge_composition` no longer exists in src/runtime/next/ (only docstring mentions in runtime_bridge_cores.py and decision_mapping.py).  |
| #6166 | CI routing: pack content and lifecycle.py skip modules | close completed | Children #6172, #6173, #6175, #6183 and #6221 are closed completed; #6189 and #6214 are closed not planned. The remaining decision named in the body (#6175) is closed. Reparent #8135 and #8204 to #4437. | review uphold: All recorded children closed incl. decision #6175; two open children must move first. |
| #6411 | Adopt spec-kitty-events 11.0.0 (umbrella): pin bump, LOCAL_… | close completed | #6425 shipped the pin and removed `LOCAL_ONLY_EVENT_TYPES`. Children #6447/8/9 and #6414 are closed. The pin is now `>=12,<13`. The only child left, #6412, is superseded by #8581. | review uphold: #6425 pin; children closed. |
| #6446 | Persist the decision timeout event as DecisionTimeoutExpire… | close not planned | No trigger detects a timeout, and `emit_decision_timeout_expired` is never called. Under services-only writes, a 4-key Core producer is not the route. The dead emitter path is M12 deletion material. | review uphold: No production trigger; Operator blocked it 27 Oct; services-only writes. Track the dead emitter path under M12. |
| #6835 | docs/api/cli-commands.md stale for 22 commands | close completed | Regenerating with `build_cli_reference` at 0544370f changes one line wrap (L1797) inside the generated envelope. The reference has since been regenerated (09fba177, 8ba0186a, 5a1ef6b5). A parity test guards it. | review uphold: Parity test exists (tests/architectural/test_docs_cli_reference_parity.py); squad regeneration shows a one-line diff. |
| #7113 | Sonar: new-code reliability rating E on main | close completed | #7139 (merged) removed the two BLOCKERs at source. SonarCloud main now reports new_reliability_rating=1 (A), which is the issue's own done-bar. | review uphold: SonarCloud `spec-kitty_spec-kitty` new_reliability_rating = 1.0 (A), queried 27 Dec. Overall reliability_rating is 4.0 (D), which is outside this |
| #7185 | deploy-pages 600s timeout self-cancels, next deploy 400 | close not planned (no recurrence on open-kitty) | Docs publication only; recoverable by a rerun. | review reject: Not recurring on open-kitty: the first pass counted 36/40 successes and 0 failures. Reopen on recurrence. |
| #7256 | Aggregate source fetch aborts after HTTP/2 stream cancel | close not planned (single external transient) | A single external transient (5 Nov). No recurrence is recorded. | review reject: Single external transient (5 Nov, old org), no recurrence, no Core fix. |
| #7496 | Widen upgrade-convergence fixtures to legacy states | close not planned (targets below the 3.2.7 floor) | Verification widening (98 of 140 migrations pass vacuously). The "test can fail" outcome is M8's Done-when. Legacy states below the 3.2.7 floor (#5472, #5934) may now be moot: re-scope. | review reject: The four target states are below the 3.2.7 floor (upgrade/floor.py); #5470/#5934 closed by #8393. The squad's own note says "may now be moot". Re |
| #7731 | [doctor] Flag managed files left at old user-global root | close completed | Delivered as #7723 by PR #7763 (20 Nov). `runtime/doctor.py::find_old_root_leftovers` lists proven Spec Kitty files under the home mirror of any moved agent root, read-only. | review uphold: `runtime/doctor.py:198 find_old_root_leftovers` present; #7723 closed completed. |
| #7821 | No transition to withdraw a WP from review | move (home:open-packs) | S1 (#8565, merged) runs the work-package edges a recorded lifecycle declares. A "withdraw" edge belongs in the authored lifecycle (Open Packs software-dev), not in Core's fixed machine (Crossroads: do not extend it). | review uphold: Withdraw edge is authored-lifecycle content; S1 executes declared edges. |
| #7858 | Codex home exclusion: newline in path splits rule | close not planned | Counterflow ruling (9 Dec): "DEFER … Accept this proportionate limitation unless a real report appears." That reads as accepted limitation. No real report since. | review uphold: Counterflow 9 Dec "Accept this proportionate limitation" is an explicit acceptance. Low reach. |
| #7884 | spec-commit refuses adversarial-squad records under squads/ | supersede by #8282 | Same class as #8282 (unclassified Mission files). | review reject: The 21 Dec triage on #8282 says "Same cause as #7884 … One fix closes both". That is a supersession, not a sibling. |
| #7912 | implement re-claim refused as "already claimed for review" a | close not planned (unreproduced transient) | `triage:repro-needed`; transient. | review reject: Seen once, retry works, never reproduced. A repro-needed transient with no reproduction does not need to stay open. |
| #7935 | Late-window proof judges only the status event log per windo | close not planned (record-only; residual documented in code) | A #7300 residual, documented in the `unproven_coord_window_base` docstring on main. | review reject: The body says "keep this open only as a record"; the residual is already recorded in the `unproven_coord_window_base` docstring on main. A record |
| #7958 | Acceptance matrix has no NFR or SC rows | supersede by #4232 | #4243 was already closed as a duplicate of #4232 for the same report. Rows now follow declared `gated` kinds (#8389, closed). What is left (`reported` SC kinds have no verdict) is carried into the narrowed #4232. | review uphold: #4232 open and narrowed. |
| #8060 | Retire or justify advisory consolidate git-spawn budget job | close completed | Retired in the #8497 landing (merged 24 Dec) under the operator ruling of 24 Dec. `ADVISORY_JOB_NAMES = frozenset()` at router_gate.py:62; the record is in tests/architectural/data/removed_tests.json. | review uphold: `ADVISORY_JOB_NAMES = frozenset()` at router_gate.py:62 (verified). |
| #8087 | Point AGENTS.md at DIRECTIVE_056 once core pins open-packs | close not planned | Core pins no pack (Saving Grace, ADR-0007). `packs/built-in.source.yaml` is absent on main. AGENTS.md:40 already names DIRECTIVE_056 and keeps the text as a copy by design. | review uphold: Core pins no pack. |
| #8179 | Reconcile ADR 2026-08-02-1 and kernel wheel manifest | close completed | The ADR is retired to Git history (`docs/adr/RETIRED.md` row, #8579). `src/kernel/pyproject.toml` is gone (#8195). `src/charter` and `src/doctrine` are absent. The packaging-safety test no longer checks doctrine paths. | review uphold: `src/kernel/pyproject.toml` absent (verified). |
| #8200 | .pre-migration.bak files have no reader/cleanup | close completed | The issue's own option 1 is delivered: `docs/migrations/upgrade-floor.md:155-164` (#8172) names the files and says they may be deleted. No affected project is known. | review uphold: Option 1 delivered in docs (not re-verified). |
| #8379 | Execute the work-package lifecycle a Mission Type's definit… | supersede by #8538 (now) | #8538 is the commissioned undertaking for exactly this, and S1 (#8565) already executes recorded lifecycles. The reopen condition (R-1, D8) is met. | review uphold: #8538 is the commissioned undertaking; S1 landed. |
| #8402 | Docs site: decide what historical content to prune or archiv | close completed | Decided 21 Dec (option a). Deletion executed by #8579 (reports/archive/convergence/closed plans and 62 ADRs retired). Placement belongs to #7676, ADR hygiene to #8407. | review uphold: #8579 executed the ruling. |
| #8512 | tasks prompts still say a `docs/`-only WP qualifies as `pla… | move home:open-packs | The text is in the software-dev tasks prompt, now an Open Packs definition. Core's shells (`src/specify_cli/assets`) carry none of it. | review uphold: Core ships no step prompt. Could not read open-packs from this session. The first pass says open-packs@17607db is already fixed; Core's own test  |
| #8575 | Clarify font licensing in the debrief styleguide (Falling S… | close completed | 375ca9f9 (PR #8585, 26 Dec) removed Falling Sky and Swansea. The styleguide now takes DINish and JetBrains Mono (OFL) from Open Kitty Design (`debrief-styleguide.md:119-123`). | review uphold: debrief-styleguide.md:123 names DINish and JetBrains Mono; no Falling Sky/Swansea left (verified). The first pass's keep read older text. |
| #8589 | spec-kitty next issues an implement step without recording… | close completed | #8537 (#8525, 24 Dec): the next implement prompt opens with "BEFORE YOU START: claim the work package" (`prompt_builder.py:348`). Reported on rc9, which predates it. | review uphold: #8525 closed completed. |
| #8591 | Implement prompt and dispatch capsule carry doctrine unrela… | close completed | rc10 (#8393): dispatch loads no governance (`dispatch.py:59`), and prompts carry only the Charter provider's answer. Relevance of Charter's answer is charter#768's. | review uphold: On main, dispatch loads no governance and Core no longer reads charter.md, so the reported 30 inlined directives cannot come from Core. charter#7 |
| #8592 | dispatch writes untracked .kittify/events/ in projects whos… | close completed | `src/glossary` is deleted (#8393). No src code on main writes `.kittify/events/`; only a stale `state/contract.py:422` entry remains (M12 residue). Reported on rc9. | review uphold: No writer of `.kittify/events/` on main; only a reader (`_events_tail_logs.py:115`, comment cites the deleted `src/glossary/events.py`) and `stat |

## Stay open: supersede once a #8538 slice lands (cloud-kitty)

| # | Title | Disposition |
|---|---|---|
| #957 | Mission Status Read API: mission detail (WP content, status… | supersede once #8538 S5 lands (stays open) |
| #2535 | Epic: doctrine-controlled transition gates — declarative st… | supersede once #8538 S1b lands |
| #2539 | Epic: Pack trust, verifiability & verified distribution | supersede once #8538 S1b lands |
| #2540 | Enabler: executable gate-asset trust baseline (refuse-uncon… | supersede once #8538 S1b lands |
| #2744 | research mission type reuses software-dev spec template and… | keep; supersede once #8538 S4 lands |
| #2819 | Event-log replay primitive — rebuild WP/runtime state from… | supersede once #8538 S2b/S5 lands (stays open) |
| #2889 | RFC: First-class mission cancellation | keep; supersede once #8538 S4 lands |
| #3416 | [ADR-6] Minimal kernel ERROR_SEVERITY ladder for gate outco… | supersede once #8538 S1b lands |
| #3417 | [ADR-6] Operator error-handling strategy (block_above) mapp… | supersede once #8538 S1b lands |
| #3419 | [ADR-2] Generic declarative-gate dispatcher: execute the re… | supersede once #8538 S1b lands |
| #3421 | [ADR-3] Add execute_dir placement-seam verb + doctrine-owne… | supersede once #8538 S1b lands |
| #3532 | Mission events record no agent or model, so artifacts canno… | supersede once #8538 S5 lands |
| #5528 | Epic: Mission Status Read API (overview and mission detail) | supersede once #8538 S5 lands |
| #6117 | Epic: Mission Write API | supersede once #8538 S5 lands |
| #6195 | Mission Write API (5/9): lane-transition cut-over to the wr… | supersede once #8538 S5 lands |
| #6412 | Decisions: write canonical spec-kitty-events Event envelope… | supersede once #8581 (S1b) lands |
| #6608 | Epic: Event-native core — one canonical event writer (ADR 2… | supersede once #8538 S5 lands |
| #7482 | status: repair-log CLI verb and evidence-flag mapping for t… | supersede once #8538 S5 lands |
| #7968 | Decisions emit overloads step_id with slot_key; repair expe… | supersede once #8581 (S1b) lands |
| #8177 | Decide who holds lane-transition legality: Core and Events… | supersede once #8538 S1b lands |
| #8447 | Residual Mission Type keyings after #8446: research spec ga… | keep; supersede once #8538 S1b lands |

## All 662 open issues

`=` means unchanged. Type, priority and milestone are shown as current→proposed. The "Batch" column names the squad slice; its report in Appendix A holds the full notes.

| # | Title | Class | Type | Priority | Milestone | Disposition | Evidence / roadmap reason | Flags | Batch |
|---|---|---|---|---|---|---|---|---|---|
| #135 | Put specs into orphan branch | deferred capability | Task= | P1= | M3= | close not planned — Operator decision (cite placement seam, ADR 2026-11-06-3) | Orphan specs branch never built; Mission topic branch (ADR 2026-11-06-3) and coord branch already keep lifecycle churn off target; reporter silent since Jul; no roadmap objective. | needs-operator | A |
| #425 | Define canonical JSON schemas for structured planning artifa | redundant | Task= | P1→P3 | M11= | supersede by #1676 | Parent PRD #424 closed. #1676 (its native parent) holds the remaining need. Under D8, artefact schemas come from the recorded Mission Type definition. Clean-out Op 01MAD180 already proposed folding it. | cluster:structured-authoring | H |
| #637 | Make specify checklist state CLI-owned structured data | deferred capability | Task= | P1→P2 | M11= | keep | Checklist is still prompt-authored markdown. Checklist templates now come from definitions (Open Packs), so the CLI-owned state may be absorbed by the #8538 rebuild. Keep as a #1676 child. | cluster:structured-authoring, needs-operator | H |
| #644 | Encoding mixups: stop assuming UTF-8 by default | deferred capability | Bug→Feature | P1→P2 | M10= | keep | Asks for an encoding contract (detect, record, re-check), not one defect. No reproduction. The concrete CRLF and O_BINARY defects are tracked separately (#4182, #7831, #4280). | cluster:encoding, needs-operator | D |
| #648 | Host the project docsite on doc-kitty (History, Vision, Road | already delivered | Feature= | P1→— | M11= | close completed | The docsite is on doc-kitty (#6938 cutover, #6943 DocFX retired, #8596 doc-kitty 0.9.1). Visions and product-line framing were retired by #8579. The roadmap lives in Wayfinder. Glossary is tracked in #6940. | cluster:docsite | H |
| #752 | Design spike: Codex app and Claude Desktop strategy | unresolved responsibility question | Feature= | P3= | M9= | narrow | Narrow to Codex desktop app/cloud. Claude Desktop half lives in #4122. Native Kitty D2/D3 already rule that pointers and harness adaptation are legitimate, so the remaining question is a harness-adaptation decision. | cluster:desktop-hosts, home:wayfinder | G |
| #890 | Add partial IBM Bob host support | deferred capability | Feature= | P2= | M9= | keep | Operator ruling 27 Sep: deferred, kept. No `bob` on main (`core/config.py`). Nothing has changed since. | cluster:bob | G |
| #891 | Research: classify IBM Bob IDE and Shell surfaces | deferred capability | Feature= | P3= | M9= | keep | Child of #890, deferred by the same ruling. | cluster:bob | G |
| #892 | Bob slash-command renderer for .bob/commands | deferred capability | Feature= | P2= | M9= | keep | Child of #890, deferred. | cluster:bob | G |
| #893 | Bob IDE skill renderer for .bob/skills | deferred capability | Feature= | P2= | M9= | keep | Child of #890, deferred. | cluster:bob | G |
| #894 | Document Bob support in supported agents/parity | deferred capability | Feature= | P2= | M9= | keep | Child of #890, deferred. Docs follow the implementation. | cluster:bob | G |
| #895 | Bob Shell and IDE smoke-test checklist | deferred capability | Feature= | P2= | M9= | keep | Child of #890, deferred (P1→P2 on 27 Sep). | cluster:bob | G |
| #896 | Design optional Bob MCP and custom-mode bridge | deferred capability | Feature= | P3= | M9= | keep | Child of #890, `status:deferred`. | cluster:bob | G |
| #899 | Promote IBM Bob from partial to full support | deferred capability | Feature= | P3= | M9= | keep | `blocked_by` #890 per the 27 Sep ruling. | cluster:bob | G |
| #901 | Spec Kitty 4.0 central /spec-kitty governed front door | superseded | Feature= | P3= | M11= | close not planned | Its premise is retired: Core loads no doctrine, `dispatch` loads no governance by design (FR-015, dispatch.py:59), and Team Kitty moments are retired. All 5 children are closed. A routing skill would belong in Open Packs. | needs-operator, home:open-packs | H |
| #957 | Mission Status Read API: mission detail (WP content, status… | superseded | Feature= | P1= (cloud-kitty: left as is) | M7= | supersede once #8538 S5 lands (stays open) | Java route moved to events#158 (31 Oct). The remaining core half is the Python oracle, which the Operator ruled retired (24 Dec, S5), and Core reads only via the read-service client (25 Dec ruling 1). | cloud-kitty, needs-operator | E |
| #1059 | Legacy cleanup: compatibility inventory and sunset policy | superseded | Feature→Task | P3= | M12= | close not planned | The proposal is new machinery: a registry, a CI guard and doctor output. Saving Grace (#8393) and #8576 deleted the legacy surfaces wholesale. M12 says add no replacement enforcement by default, and delete before cataloguing. | needs-operator | I |
| #1149 | UX: mission accept cascade — implicit ordering, 4-6 round-tr | live defect | Bug= | P1→P2 | M11= | narrow | `accept --diagnose` plus `skipped_checks`/`blocked_checks` are on main (acceptance/__init__.py:593). Remaining: no CLI verb writes acceptance-matrix.json, and `--diagnose` names the wrong blocker. Acceptance may be reworked in #8538 S4. | cluster:one-pass-refusals | H |
| #1185 | Claude Code statusline for active Mission/WP/step | deferred capability | Feature= | P2→P3 | M9= | keep | Not in the code (`statusline` absent from `src/`). A useful native affordance (Native Kitty D2), but it does not serve M9's Done-when. Operator utility comes before extras, hence P3. | — | G |
| #1238 | Plan Gemini CLI deprecation / Antigravity migration | live defect (deprecation marking) | Feature= | P1= | M9= | narrow | Narrow to "mark Gemini CLI legacy/enterprise-only in init, help and docs". Antigravity half delivered (`core/config.py`). Gemini is still labelled plain "Gemini CLI" at `config.py:20`, while `q` is marked legacy at :30. M9 requires deprecated harnesses to be m | — | G |
| #1619 | Unify mission execution context across coord/main/lane topol | live defect | Task= | P1= | M3= | keep | Epic; context resolution still per-boundary (twin checkout_identity, #3586); children live. | cluster:context-authority | A |
| #1638 | 3.3.x: Add non-destructive Spec Kit import tool | deferred capability | Feature= | P2→P3 | M11= | keep | Not built (no importer in cli/). Onboarding on-ramp. Needs a 4.x ruling, because Mission Types are now supplied, not bundled. Drop "3.3.x" from the title. Becomes standalone if #5122 closes. | — | H |
| #1646 | Spike: Antigravity plugin/skills/MCP/hook targets | deferred capability | Feature= | P2→P3 | M9= | narrow | Command surface is settled: #6470 closed, Antigravity now uses `.agents/skills`. Narrow to plugin/MCP/hook targets, which need a live binary (2 Aug comment). | — | G |
| #1676 | Deterministic structured authoring for planning artifacts | deferred capability | Feature= | P1= | M11= | keep | Epic with 6 open children. Op 01MAD180: rescope to definition-supplied artefacts (D8, S-series). Per the addendum, rescope once the #8538 slices land, not now. | cloud-kitty, cluster:structured-authoring | H |
| #1694 | Add Factory Droid as a supported harness | deferred capability | Feature= | P3= | M9= | keep | New-host onboarding with no user commitment. | cluster:new-hosts | G |
| #1707 | implement-review: fall back from Task subagents | live defect | Bug= | P1→P2 | M9= | keep | `assets/skills/spec-kitty-implement-review/SKILL.md` still offers Task dispatch with no permission probe. The documented Tier-1 `claude -p` route (:60, :330) is a workaround. Loud, recoverable guidance defect, so P2. | — | G |
| #1711 | Stale/frozen lane rewind reported as generic force override | deferred capability | Bug→Feature | P2→P3 | M4= | keep | Asks for a new diagnostic category on forced rewinds (a capability, not a defect). Lane checkouts no longer carry status files, so the "frozen worktree" source has shrunk. It polishes hard-coded lifecycle machinery. | cluster:force-accounting | C |
| #1739 | MC SI-02: closes_issues/related_issues fields in meta.json | deferred capability | Feature= | P2= | M11= | keep | Not built: `closes_issues` and `patch_closes_issues` are absent from src. Core half after the 12 Nov split. Prompt half is in open-packs#223. | cluster:mission-clarity | H |
| #1746 | Mission Clarity Layer — deterministic mission overview… | unresolved responsibility question | Feature= | P1→P2 | M11= | keep | Children #1740–#1744 were folded in as duplicates. No mission-card on main. A machine mission overview overlaps the Mission Status Read API (spec-kitty-events) and the #8538 Events facts. Who owns the "card"? | needs-operator, cluster:mission-clarity | H |
| #1795 | Parallel-lane git mechanics & event-log merge semantics | live defect | Task= | P1= | M3= | keep | Sub-epic of #1619; lane/merge-driver children (#4955, #5292, #5500, #5871) live. | cluster:context-authority | A |
| #1801 | CLI user experience | deferred capability | Feature= | P1→P2 | M11= | narrow | Epic, 4 open children (#1185, #1149, #3955, #5070). Drop the evidence-capture/SaaS strand and the Team Kitty/Zeitgeist "not in scope" text (retired 25 Dec, #6164). Keep statusline and ergonomics. | cluster:one-pass-refusals | H |
| #1808 | Agent harness support (epic) | redundant? no, umbrella | Feature= | P2= | M9= | keep | Functional epic: 36 children, 20 closed. Children #3048 and #7731 proposed for closure here. | — | G |
| #1838 | Pre-commit hook: drop timestamp-only file changes | deferred capability | Feature= | P2→P3 | M5= | narrow | Compare-before-write was delivered (PR #1857, `upgrade/metadata.py`). Narrow to the pre-commit volatile-field guard. The 21 Dec assessment called its urgency LOW. | — | D |
| #1868 | Canonical seams exist in name only (epic) | unresolved responsibility question | Task= | P1→P2 | M12= | keep | Umbrella with 14 open children (45 of 59 done). Binding seams through enforcement is exactly what M12 asks to challenge, and it blocks no release. Lower the priority; each child is judged on its own merits. | cluster:seams | I |
| #1878 | Complete the coordination placement/identity strangler (post | live defect | Task= | P1= | M3= | keep | Sub-epic of #1619; residue children #2802 (strict xfail), #3071, #5751 live. | cluster:context-authority | A |
| #1928 | Code smells — reduce ruff / mypy --strict / Sonar debt | redundant | Task= | P1→P2 | M12= | supersede by #1932 | 3 of 46 children are open (#4304, #5084, #5917). #5917 is now the single home for strict-mypy debt (23 Dec). The epic's goal ("trend to zero") is a metric target, which M12 rules out. Re-parent the children to #1932 (#4304 to M8). | needs-operator | I |
| #1932 | Codebase cleanup & DevEx improvements (epic) | deferred capability | Task= | P2= | M12= | keep | The parent umbrella for M12 cleanup children (12 open). Keep it as the grouping signal. |  | I |
| #1979 | WP changes a shared contract pinned by a test outside owned_ | deferred capability | Feature= | P3= | M4= | keep | Still a gap: pre-review scoping uses owned/changed files only. Low urgency. |  | C |
| #2017 | Workflow guards that block legitimate actions (epic) | unresolved responsibility | Task= | P1→P2 | M4= | keep | Functional epic: 96 native children, 25 open. A standing defect class. P1 is too high for an umbrella; its children carry their own urgency. | cluster:guards | C |
| #2093 | WP-metadata authority split: static design-intent stays fron | deferred capability | Feature= | P1= | M3→M7 | close completed (05 Jul ruling; #2684/#2816 delivered; residue #2849) | Dynamic half shipped (#2817 InnerStateChanged); remaining WP-metadata authority split is the authored-lifecycle/write-transport rebuild (#8538 S5). Supersede once #8538 lands. | cloud-kitty, needs-operator | A |
| #2112 | Spec-kitty (cli) doesn't see its own config file? | live defect | Bug= | P1→P2 | M3→M5 | keep | init never runs git init (init.py:892/1558); specify then reports config.yaml 'Missing' though it exists: misleading uninitialised-state message. init now prints 'Required: run git init'. | cluster:context-authority | A |
| #2229 | Diff-compliance gate over-blocks bulk doc-path edits | live defect | Task→Bug | P2= | M4= | keep | `bulk_edit/diff_check.py` is still present on main. The classification is unchanged (not re-run). | cluster:guards | C |
| #2230 | Add adaptation for codebuddy | deferred capability | Feature= | P3= | M9= | keep | New-host onboarding, no evidence of demand. | cluster:new-hosts | G |
| #2273 | feat(coordination): add first-class 'rebase mission onto mov | deferred capability | Feature= | P2= | M3= | keep | No rebase-onto-base command on main; auto-rebase/--incorporate cover lane staleness only, not a moved planning base. |  | A |
| #2315 | Global skill install leaks into non-kittified projects | live defect | Bug= | P1= | M9= | narrow | Narrow to Harm 1. Repro: `init` writes 34 skills into `~/.claude/skills`, which every Claude session reads. #8045 stopped startup first-installs only. Harm 2 shrank: 34 Core skills, governance gone from dispatch. Directly contradicts M9 "no writes outside the  | — | G |
| #2344 | Session presence: Pattern-E harnesses beyond stubs | deferred capability | Feature= | P3= | M9= | keep | Research surface. Needs a matrix refresh with upstream citations (2 Aug). | — | G |
| #2400 | Metadata & profile authority — enforce single canonical sour | redundant | Feature= | P1= | M3= | close completed (profile half retired with governance; metadata half delivered by #2684/#2816) | 12-21 note: profile-loading half gone with governance (SG); remaining metadata-authority half is #2093's scope. | dup-of-#2093, cloud-kitty | A |
| #2451 | Landing follow-ups from #2429: dedup + latent hygiene | live defect | Task= | P2= | M12= | narrow | Verified live: `_repo_identity` vs `safe_repo_identifier`, and `_lane_wp_ids_all_terminal` vs `check_orphan_workspaces`. Narrow to item 4 (unbounded prompt-tmp accumulation, an operational cost) and item 2. Drop the cosmetic and migration-risk items 1, 3 and 5 |  | I |
| #2463 | Cleanup: drop pre-3.2.x legacy mission support | deferred capability | Task= | P1→P2 | M5= | keep | `resolve_transaction_mid8` (tasks_move_task.py:2752) and `_transaction_topology_available` (status_transition.py:211) remain. Pure cleanup with no operator journey broken; overlaps #8538 S4 (legacy Missions). | — | D |
| #2482 | Stray primary matrix residue can clobber a fresher coord-sid | live defect | Bug= | P2= | M3= | keep | _stage_artifacts_in_coord_worktree still on main (accept path); compare/skip not implemented. | cluster:coord-residue | A |
| #2493 | Implement-review loop frictions (analysis re-stale, schema,  | live defect | Bug= | P2= | M4= | keep | Already `triage:needs-revision`. Three bundled frictions; item 3 overlaps #3046. Split when it is revised. | cluster:pre-review-gate | C |
| #2535 | Epic: doctrine-controlled transition gates — declarative st… | superseded | Feature= | P1→(leave) | M7= | supersede once #8538 S1b lands | Definition-declared guards and legality landed in #8565 (S1). Asset guards run in S1b (Operator 25 Dec). The parent #2466 is closed. The epic's pack-ecosystem framing is obsolete (ADR-0007). | cloud-kitty | E |
| #2539 | Epic: Pack trust, verifiability & verified distribution | superseded | Feature= | P2→(leave) | M7= | supersede once #8538 S1b lands | Distribution half moved to Charter. The execution-trust half is now S1b's "trusted packs" trust declaration, an Operator decision. | cloud-kitty, needs-operator | E |
| #2540 | Enabler: executable gate-asset trust baseline (refuse-uncon… | superseded | Feature= | P1→(leave) | M7= | supersede once #8538 S1b lands | Its src/charter and pack-trust premises are deleted (#8393). S1b runs asset guards from trusted packs with a timeout, fail closed: this baseline in new form. | cloud-kitty | E |
| #2541 | Encapsulation / deeper sandbox for executable gate assets (… | deferred capability | Feature= | P3= | M7= | keep (deferred) | Beyond S1b's timeout and fail-closed baseline. Revisit after S1b settles which pack code Core runs at all. | cloud-kitty, cluster:gate-assets | E |
| #2617 | build-aware `upgrade --project`: newer builds, same version | already delivered | Feature= | P1= | M5= | close completed | Ledger-diff selection retired the version window (`upgrade/registry.py:87`, ADR 2026-10-17-1). A same-version run still passes (upgrade.py:2885) and ends in surface repair. | needs-operator | D |
| #2624 | Root & worktree-path detection — resolution mechanism, lane | live defect | Task= | P1= | M3= | keep | Epic; children #2112, #2840, #5246 live; root resolution still multi-owner. | cluster:context-authority | A |
| #2626 | Lane-transition auto-commit fails/crashes when lane worktree | live defect | Bug= | P1→P2 | M3= | keep | 3.2.5 report; PR #2641 closed unmerged. Lane-checkout recreate path changed (open_lane_checkout); needs rc9 repro. | needs-repro | A |
| #2634 | Extend CLI-console seam to non-CLI packages | deferred capability | Feature→Task | P2→P3 | M12= | keep | This implements the Architect's ruling on #5041 (a kernel-owned output adapter). Sites still on main: `core/context_validation.py`, `template/manager.py`, `core/git_ops.py`, `upgrade/runner.py`, `agent_tasks_ports.py`. The --json corruption is already fixed (# |  | I |
| #2644 | Refinalizing a task graph leaves stale WPCreated/TasksComple | live defect | Bug= | P1= | M3= | keep | No task-definition supersession event on main; refinalize leaves stale WPCreated/TasksCompleted. |  | A |
| #2685 | Required-on-close structured Op debrief — optional field + e | deferred capability | Feature= | P2→P3 | M3= | keep | Op debrief not implemented; required-on-close adds enforcement (DIRECTIVE_056 'no enforcement merely because an expectation exists'). | needs-operator | A |
| #2690 | Command/skill version drift has no compatibility diagnostic | deferred capability | Feature= | P2→P3 | M9= | keep | Already narrowed 21 Dec. Doctor checks the version marker (`runtime/doctor.py`). Only an invocation-time decision remains, and the 21 Dec assessment rated it urgency LOW. | — | G |
| #2703 | Implement-review lint recipe not portable to zsh | live defect | Bug= | P1= | M10= | keep | Unquoted `$CHANGED_SRC` is still at `assets/skills/spec-kitty-implement-review/SKILL.md:291-293`. It breaks every changed-file lint under zsh, the macOS default shell. | label-need | D |
| #2720 | Mission-state discovery & diagnostic-command output fidelity | live defect (epic) | Task= | P2= | M11= | narrow | Epic, 9 open children (#3483, #4664, #5157, #6300, …). Narrow the body to the unshipped `--json` fidelity and `--mission` resolution residue, as Op 01MAD0GK recorded. | cluster:json-fidelity | H |
| #2730 | Track 2: Sense-C "repository root checkout" symbol rename | redundant | Task= | P3= | M12= | close not planned | The parent #2653 and Track 1 (#2729) closed completed, so the glossary disambiguation is done. What remains is an internal rename of about 490 occurrences (`primary_feature_dir_for_mission` and others in `mission_runtime/resolution.py`) with no operator-visibl | needs-operator | I |
| #2742 | tasks-phase authoring/validation over-rigid: whole-doc FR re | live defect | Bug= | P2= | M3→M11 | keep | Authoring/validation rigidity of finalize-tasks/map-requirements; fits authoring milestone better than landing. |  | A |
| #2743 | Negative-invariant semantics: unknown method; grep_absence l | live defect | Bug= | P1= | M4= | keep (narrow) | A path-scope option for `grep_absence` now exists (`acceptance/matrix.py:325`). No validation of unknown `verification_method` found on main. Narrow to: unknown method loops pending, and the whole command is used as the pattern. | cluster:acceptance-matrix | C |
| #2744 | research mission type reuses software-dev spec template and… | live defect (repro-needed) | Bug= | P2= | M7= | keep; supersede once #8538 S4 lands | S1 refuses research-inquiry (`LIFECYCLE_NOT_RECORDABLE`). S4 owns acceptance. Re-test with a research definition on rc10. | cloud-kitty | E |
| #2746 | Harness/skill/hook surfaces hardcode assumptions | live defect | Bug= | P2= | M9= | narrow | `capability_matrix.py` and `HarnessCapabilityRecord` are gone from main (grep empty), so the opencode half is gone. Still present: `spec-kitty-mission-review/SKILL.md:143,232,265,279` hardcode `-- src/`, and `session_presence/hooks/claude_code_hook.py` PostToo | — | G |
| #2762 | Pre-review gate leaks orphan daemons (setsid grandchildren) | live defect | Bug= | P3= | M4→M8 | keep | The dashboard daemon is gone (#5530). `session_presence/upgrade_check.py:156` and `git/commit_signing.py:134` still spawn `start_new_session=True`. This is gate hygiene, so it fits M8 better than M4. | cluster:pre-review-gate | C |
| #2771 | Build Identity contract (CLI `--version --json` build object | deferred capability | Feature= | P1→P2 | M6= | keep | Already narrowed to the CLI half. No `commit_sha`/`build_date` build object on main. Useful for support (QA reports keep saying "the SHA identifies the build"), but it is not a defect. Its split half went to the closing spec-kitty org's open-packs repo. | label-need | C |
| #2788 | E2: `lanes write-scope --json` external read-model projecti… | redundant | Feature= | P2→— | M7→— | close not planned | No named consumer remains: the dashboard is deleted (#5530), the orchestrator-api withdrawn (#8578), Team Kitty retired. Its "#956/MissionRegistry" anchor is closed. Reopen with a consumer (DIRECTIVE_056). | needs-operator | E |
| #2789 | E3: schema-versioned `--since <cursor>` read-contract on th… | unresolved responsibility | Feature= | P3= | M7= | move home:events | A journal-read cursor belongs to the Events read service: Core reads only via its client (25 Dec ruling 1). #7627 depends on it. | home:events | E |
| #2802 | Legacy (flattened) topology: finalize-tasks status bootstrap | live defect | Bug= | P2= | M3= | keep | Strict xfail still at tests/specify_cli/cli/commands/agent/test_sc6_planning_placement_e2e.py. | cluster:coord-residue | A |
| #2819 | Event-log replay primitive — rebuild WP/runtime state from… | superseded | Feature= | P2= (cloud-kitty: left as is) | M7= | supersede once #8538 S2b/S5 lands (stays open) | Under services-only reads, state rebuild and verification sit behind the Events read service. Core keeps no in-process snapshot to verify parity against. | cloud-kitty | E |
| #2839 | On-demand Mission health check (merge validators anytime) | deferred capability | Feature= | P2→P3 | M4→M11 | keep (narrow) | `consolidate --dry-run` now forecasts claim refusals (CLAUDE.md, #6771), which covers part of the ask. Narrow to what the forecast misses (review-artifact consistency, hollow-review warnings). |  | C |
| #2840 | [Feature] spec-kitty agent mission where — resolve which bra | deferred capability | Feature= | P2→P3 | M3→M11 | keep | No `mission where` command on main; operator diagnostic. | cluster:context-authority | A |
| #2849 | runtime-state cutover — post-landing follow-ups (#2848) | live defect | Task= | P2= (cloud-kitty: left as is) | M12= | narrow | Still on main: the inert `WPMetadata` fields (`shell_pid`, `tracker_refs`, …) and `_persist_review_artifact_override`. Narrow to item 1 (seed-id ordering precondition) and item 2. Item 2 sits on the WP-metadata machinery that #8538 rebuilds. | cloud-kitty | I |
| #2872 | Fork packaging: complete package-identity SSOT | live defect (narrow) | Feature= | P2→P3 | M6= | narrow | The `src/charter/synthesizer/*` sites were deleted (4.0.0). `_PACKAGE_NAME = "spec-kitty-cli"` remains in `compat/_detect/install_method.py:62`, `uv_receipt.py:88`, `compat/remediation.py:39` and `tool_surface/bundles/_builder.py:33`. Narrow to those sites. Lo |  | C |
| #2883 | Dossier parity reconciler — squad follow-ups | live defect | Task= | P2→P3 | M12= | narrow | Items 1 and 2 were delivered (#2898; `tests/dossier/test_canonical_hash.py`). Narrow to item 3 onward (the `dossier/indexer.py` raw-byte fallback). These are hardening nits. |  | I |
| #2889 | RFC: First-class mission cancellation | deferred capability | Feature= | P3= | M7= | keep; supersede once #8538 S4 lands | #8538's 25 Dec reconciliation assigns "cancelling a whole undertaking" to S4 and WP cancel to S1b (FR-014). | cloud-kitty | E |
| #2904 | Honor XDG Base Directory for user-global state | deferred capability | Feature= | P2= | M5= | keep | The POSIX branch still returns `Path.home()/".kittify"` (`runtime/home.py:38`). It is also the root cause of #3652 and of #8255's case 4. Smaller scope now that sync, tracker and auth are retired. | cluster:home-identity | D |
| #2907 | Unify conflict_resolver file-kind taxonomy | superseded | Task= | P3= | M12= | narrow | `consolidation/conflict_resolver.py`: `classify_conflict` and `resolve_owned_conflicts` have no caller in src or tests outside the module and its `__init__` re-export (checked at 0544370f). Narrow to deleting the module rather than unifying it (M12: delete bef | cluster:seams | I |
| #2929 | Baseline capture reports missing JUnit artifact as a failed  | live defect | Bug= | P1= | M4→M8 | keep | The `<gate-coverage-junit>` sentinel is gone from src. The class recurred on 2026-11-05 (2836 "failed" tests, none ran). A tooling failure recorded as test failures is a gate that lies, so M8 fits. | cluster:pre-review-gate | C |
| #2956 | Drop the pytest<9.1 cap by raising the pytest-xdist floor | deferred capability | Task= | P3= | M8= | keep | Cap still at pyproject.toml:95 (pytest 9.0.3, xdist 3.8.0 locked). The issue was blocked upstream, but pytest-xdist 3.9.0 is now on PyPI, so it is re-checkable. | cluster:test-tooling | F |
| #2961 | Post-merge review: retired retrospective path; baseline anch | superseded | Bug= | P1= | M4= | supersede by #3996 | B1 delivered: the skills now cite `kitty-specs/<slug>/retrospective.yaml`, and there is no `.kittify/missions/...` path in `assets/skills`. B2 (the baseline is the target tip, `phase_advance.py:481`) is #3996's defect. | dup-of-#3996 | C |
| #2964 | Migrate feature* identifiers to mission* | live defect | Task= | P2→P3 | M12= | keep | The Terminology Canon is a charter rule. About 3,800 `feature_` references remain in src. Keep it, but sliced and opportunistic (campsite rule), not a bulk sweep. | cluster:feature-terminology | I |
| #2973 | [enhancement] Persist workflow/command faults as a structur… | unresolved responsibility | Feature= | P2→P3 | M7= | keep (deferred) | Wayfinder open-decisions: the representation of a refusal is "Still open" (25 Dec). Cited surfaces (merge/preflight.py) moved. Wait for that decision. | needs-operator | E |
| #3020 | Forbidden legacy key `mission_key` remains live in the CLI… | live tech-debt | Task= | P2→P3 | M7→M12 | narrow | 20 `mission_key` hits still in `_internal_runtime` (engine/planner/schema). Routed to private spec-kitty-planning#2658 (wind-down), so drop that dependency. Events 13 removes the strict profile. Re-check premise after #8581. |  | E |
| #3024 | Migrate docs/context glossary entries into internal pack | already delivered / superseded | Feature= | P2→— | M11= | close completed | Narrowed scope is settled. docs/context stays the Contextive source, gated in CI (#8307; Makefile:37, ci-router.yml:1179). The internal pack is no longer loaded (17 Dec). src/specify_cli/glossary is absent. #8579 trimmed docs/context. | cluster:glossary | H |
| #3041 | Post-merge mission-review mode (epic) | unresolved responsibility | Task= | P1→P2 | M4= | keep | Functional epic, 4 of 11 children open (#2961, #3440, #3996, #8367). |  | C |
| #3042 | Runtime context vocabulary carries feature_slug / feature_bi | live defect | Task= | P1→P2 | M12= | keep | `runtime/next/_internal_runtime/schema.py:120` still registers `feature_binding`. The surface is author-facing, so it is a canon violation, but no operator is harmed today. The P1 is inflated. The `domain:charter` label is stale. | cluster:feature-terminology, label-need | I |
| #3044 | Review-artifact & verdict integrity (epic) | unresolved responsibility | Task= | P1= | M4= | keep | Functional epic, 45 of 51 children closed. Its remaining children carry the P0s. |  | C |
| #3046 | Advisory pre-review gate blocks on its own timeout; 300s bud | live defect | Bug= | P1= | M4= | keep | Re-observed on 2026-10-08 (a repair branch was offered). `pre_review_gate.py` still has the TIMED_OUT path. This is a gate that blocks while saying it does not. | cluster:pre-review-gate | C |
| #3047 | Automatic weekly release-candidate cuts | deferred capability | Feature= | P1→— | M6= | close not planned (update checker delivered in channel.py; weekly cadence not planned) | It is built on PyPI publication (retired; release index ADR 2026-12-15-1). An unattended cadence conflicts with Operator-cut tags and with "we ship when it works" (22 Dec). | needs-operator | C |
| #3048 | Home-dir fan-out installs all agent command dirs | already delivered | Feature= | P2= | M9= | close completed | PR #8045 (de1f619a, 10 Dec): startup only refreshes configured agents' existing files and never first-installs. Repro on 0544370f: zero agent-home writes for `--help`, `doctor --help` and `agent tasks status`. | — | G |
| #3056 | Progressive disclosure: instruct agents to fetch linked arte | superseded (ownership moved) | Feature= | P2= | M9= | move (home:charter) | ADR 2026-07-28-1 retired from Core. `docs/adr/RETIRED.md:62` names the owner as Charter (`open-kitty/spec-kitty-charter`) under ADR-0007. Doctrine delivery is not Core's after Saving Grace. Native Kitty D4 states the principle. | home:charter | G |
| #3065 | Read-side seam: gated primary_read_dir consolidation + priv… | deferred tech-debt | Task= | P3= | M7→M12 | keep (deferred) | Option A ruled 26 Sep. `_compose_primary_feature_dir` is still in 8 src files, and no public `primary_read_dir` accessor exists. This is structural, not D8. |  | E |
| #3071 | FR-007 follow-up: route #2663 implement-partition + #2966 st | superseded | Task= | P2= | M3= | close not planned | Premise reversed: #2160 closed completed; implement arm already partitions (09-14 comment). Residual 'route via write seam' guarantees nothing new; status writes move to Events transport (#8538). |  | A |
| #3074 | _make_merge_env derives venv bin from sys.executable — wrong | live defect | Bug= | P2= | M3= | keep | make_merge_env still prepends Path(sys.executable).parent (lanes/consolidation.py ~856); fix attempt #7422 reverted. | cluster:merge-drivers | A |
| #3088 | E2 CONSOLIDATED write: wrong-local-branch residue + FR-006 r | live defect | Bug= | P2= | M3= | keep | write_seam FR-006 hint only on CONSOLIDATED_CONTENT_ABSENT path (12-21 assessment). | cluster:coord-residue | A |
| #3100 | Relocate/archive completed mission planning artifacts (kitty | live defect | Task= | P2= | M12= | keep | It has grown since filing: `kitty-specs/` now holds 871 dirs and 27,088 files (it was 331 dirs). Every agent scan and gate pays for it. It is the Alexandria-style retirement of history that never got done. |  | I |
| #3123 | CLI env-skew warning is not self-repairing | live defect | Bug= | P3= | M11= | keep | MISSION_REVIEW_ENV_SKEW (`_test_env_check.py`) still compares versions only and remediates with `uv sync`. Gives no read-only verification. Related #3074 (open). | — | H |
| #3132 | Add a project-level PR-required delivery policy to prevent d | deferred capability | Feature= | P1→P2 | M3= | keep | No pull_request_required policy on main; default Mission topic branch + local-only consolidate reduce exposure. Evidence repo is private SaaS; ask is generic. |  | A |
| #3133 | record-analysis writes verdict: unknown for a ready report | live defect (narrow) | Bug= | P1→P3 | M4→M11 | keep (narrow) | The harm (the implement gate rejecting it) is gone: no implement-side reader of the analysis verdict exists on main (only `retrospective/generator.py:1012`). `unknown` for a report without the carrier is by design. Narrow to the JSON response's null `report_pa | cluster:analysis-verdict | C |
| #3154 | Migrate CLI compat identifiers to Team Kitty vocabulary | superseded | Task= | P1→— | M12= | close not planned | Team Kitty was retired (25 Dec). #8576 removed the hosted and TeamSpace residue. Only one docstring hit is left (`migration/mission_state.py:2039`). The issue depends on the private Priivacy-ai/spec-kitty-saas#704 (wind-down). |  | I |
| #3158 | Review-artifact writer: naming, seam privacy, dead writer | live defect | Task= | P3= | M12= | keep | `create_rejected_review_cycle` is still at `review/cycle.py:1523` and now writes both verdicts. A low-value rename. Review-cycle machinery is in the #8538 scope, so do not schedule it ahead of that. |  | I |
| #3260 | Regression & pre-review gate reliability (epic) | unresolved responsibility | Task= | P1= | M4→M8 | keep | Functional epic, 7 of 31 children open. It is about gates going red for non-regressions, which is M8's "Done when". | cluster:pre-review-gate | C |
| #3347 | Epic: upgrade/migration atomicity & recoverability | deferred capability | Task= | P1= | M5= | keep | Functional epic. Several children are still open (#5471, #7449, #7782). | — | D |
| #3416 | [ADR-6] Minimal kernel ERROR_SEVERITY ladder for gate outco… | superseded | Task= | P2→(leave) | M7= | supersede once #8538 S1b lands | Guard outcomes now follow the Charter guard contract's `on_indeterminate` (block default, #8565). S1b asset guards fail closed. The ladder's consumers (#3417/#3419) are absorbed. | cloud-kitty, cluster:gate-assets | E |
| #3417 | [ADR-6] Operator error-handling strategy (block_above) mapp… | superseded | Feature= | P2→(leave) | M7= | supersede once #8538 S1b lands | Same as #3416: guard/1 `on_indeterminate` and S1b fail-closed take the place of a Core-local `block_above` strategy. | cloud-kitty, cluster:gate-assets | E |
| #3419 | [ADR-2] Generic declarative-gate dispatcher: execute the re… | superseded | Feature= | P2→(leave) | M7= | supersede once #8538 S1b lands | Built-in guard evaluation landed in `status/guards/` (#8565). Asset execution is S1b. The `GATE_REGISTRY` interim constant is removed with the incumbent lifecycle. | cloud-kitty, cluster:gate-assets | E |
| #3420 | [ADR-1/2] Re-home gate binding onto the unified MissionStep… | superseded | Feature= | P2→— | M7= | supersede by #8538 (now) | `MissionStepContract`/GateBinding deleted by #8393. `review/gate_bindings.py` is now an interim constant, "removed by the lifecycle transfer". Definition-declared guards landed in #8565. | cloud-kitty | E |
| #3421 | [ADR-3] Add execute_dir placement-seam verb + doctrine-owne… | superseded | Feature= | P2→(leave) | M7= | supersede once #8538 S1b lands | `executionTarget` is an asset-gate execution-context design that predates D8. Where asset guards run is S1b's design. `execute_dir` is absent from main. | cloud-kitty, cluster:gate-assets | E |
| #3438 | Windows: contract/arch hard-gates fail (POSIX hazards) | live defect | Bug= | P1= | M10= | keep | Partly fixed: `/dev/null` is gone from test_machine_facing_canonical_fields and the sync test is deleted. Separator and inventory items remain. | — | D |
| #3440 | Post-merge dead-code scan misses same-module/attribute refs | live defect | Bug= | P1→P2 | M4= | keep (narrow) | `_dead_code.py::_unreferenced_symbols` excludes `defined_in` and test-only paths and uses substring matching, so attribute access now counts. Narrow to same-module and test-only references. Gives `pass_with_notes` noise, not a false pass. |  | C |
| #3443 | Ergonomic flag-free-ish mission-create from a linked worktre | deferred capability | Feature= | P2= | M3= | keep | mission_create.py:363 still START_BRANCH_FAILED, no OWNED-classified followable refusal. |  | A |
| #3445 | Configurable-strictness reviewer independence | superseded | Feature= | P3→— | M4= | supersede by #8358 | The 13 Dec proportionate-review ruling makes independence relational. The Operator ruled on 21 Dec (on #8387) that the rule change belongs in #8358. A configurable identity-strictness knob would extend the rule being reassessed. | cluster:independence | C |
| #3446 | Contract registry: payload-contract kind + handoff-packet-v1 | deferred capability | Task= | P3= | M12= | close not planned | It extends the registry schema, loader and doctor gate. That is new enforcement machinery, which M12 says not to add by default. `handoff-packet-v1` is already governed by its ADR and `docs/contracts/handoff-packet-v1.md`. | needs-operator | I |
| #3448 | Self-documenting repo: migrate agent-memory gap-fillers… | deferred capability | Task= | P2= | M11= | keep | Bare-system goal still valid. The agent-memory migration manifest was kept by #8579 (docs/archive/development). WP-frontmatter schema discoverability is still a gap. Re-parent from #6100 (docsite migration) to #3891. | — | H |
| #3451 | move-task double-increments the review-cycle counter | already delivered | Bug= | P2→— | M4= | close completed (cite #7571) | `tests/integration/test_review_cycle_rejection_only.py` pins exactly +1 per `move-task --to planned` rejection, and `test_review_cycle_counter.py` pins the counter as a no-op on implement. It was repro-needed for 4 months. |  | C |
| #3468 | Scope-guard false positives: symlink targets, create_intent | live defect | Bug= | P2= | M3→M4 | keep | Scope-guard false positives = guard refusing legitimate edits (M4 unforced route). |  | A |
| #3483 | Requirement-extraction advisory invisible in `next --json` | live defect | Bug= | P2= | M11= | keep | Still `logger.warning` only (runtime/next/runtime_bridge_guards.py:178-190), which JSON-mode logging suppresses. | cluster:json-fidelity | H |
| #3508 | Wire or prune operator-config public-API symbols | live defect | Task= | P2→P3 | M12= | keep | It exists only because of the dead-symbol gate (`dead_symbol_allowlist.yaml:71`). The three symbols are legitimately raised or returned. Contributor PR #8343 is open. The outcome depends on the #5497 decision. | depends-#5497 | I |
| #3532 | Mission events record no agent or model, so artifacts canno… | superseded | Feature= | P2= | M7= | supersede once #8538 S5 lands | Events 402 disposition B2: rows record "attribution and applicable definition provenance". Core writes via the write-service client (S5). The contract half is in events#261 (unverified). | cloud-kitty | E |
| #3535 | Release-pipeline reliability (epic) | unresolved responsibility | Task= | P1→P2 | M6= | keep (narrow) | Both motivating items are closed (#3724, #5043). Open children: #3047, #6989, #7468, #8326. The body's "Why" is stale and needs refreshing. |  | C |
| #3555 | Consolidate triplicated NFR-002 fail-loud wrapper | live defect | Task= | P3= | M12= | keep | `find_bare_prose_requirement_ids` still has three wrapper call sites (`runtime_bridge_guards.py`, `mission_finalize_validation.py`, `tasks_map_requirements.py`). This is an SSOT hoist where messages drift. |  | I |
| #3583 | Landing follow-ups (#3567): strengthen must-not-flip anchor | live defect | Task= | P3= | M3→M8 | keep | test_must_not_flip_anchors still present; under-pinned test = test that cannot fail (M8). |  | A |
| #3586 | Architecture debt from #3567 post-rebase squad: twin checkou | live defect | Task= | P2= | M3→M12 | keep | Twin checkout_identity modules still on main (mission_runtime/ and specify_cli/core/). | cluster:context-authority | A |
| #3652 | `$HOME` self-qualifies as a project (.kittify marker) | superseded | Bug= | P1= | M5= | supersede by #8255 | The destructive upgrade from `$HOME` now refuses: an unknown version has no ledger evidence (`upgrade/floor.py:119-155`, PR #8252). Telling the states apart is #8255 case 4. | cluster:home-identity | D |
| #3674 | Windows: finalize revert test false-dirty meta.json | live defect | Bug= | P3= | M10= | keep | The test file still exists. The oracle problem (racy index) is Windows-only and test-side. | — | D |
| #3864 | Epic: Windows / cross-platform portability | deferred capability | Task= | P1= | M10= | keep | Umbrella for the M10 Windows children (#3438, #4727, #5415, ...). | — | D |
| #3874 | bug: finalize-tasks overwrites reviewed branch topology non- | live defect | Bug= | P1= | M3= | keep | mission_finalize_bootstrap.py:156-164 still recomputes planning_base_branch/branch_strategy; silent revert + success. Borderline false-success. | p0-check | A |
| #3887 | doctor god-module residue | deferred capability | Task= | P3= | M12= | keep | On main, `doctor.py` is 1,203 LOC and `_coordination_doctor.py` is 2,596 LOC (it has grown). Investigate only when the module is next touched; no size target. |  | I |
| #3891 | Epic: Docs content refresh and editorial pass | deferred capability (epic) | Task= | P2= | M11= | keep | 7 open children (#7523–#7528, #6835). #8579 retired a large share of the docs tree, so the children's measured page counts need a re-baseline before work starts. | cluster:docs-refresh | H |
| #3893 | Epic: Local event-log integrity — one canonical store, hones | live defect | Task= | P1= | M3→M7 | narrow | Body cites private zeitgeist/saas repos (remove). One canonical store = roadmap objective 3 (Events clients, #8538 S2b/S5); supersede once #8538 lands. | cloud-kitty, needs-operator | A |
| #3894 | Epic: Shared integration-view builder for accept and merge | deferred capability | Feature= | P1= | M3= | keep | No shared integration-view builder on main; acceptance/consolidation rebuild is #8538 S4: supersede once S4 lands if it covers it. | cloud-kitty, cluster:integration-view | A |
| #3895 | Epic: Complete the artifact lifecycle registry — cleanup pol | deferred capability | Feature= | P1→P2 | M3= | keep | state/contract.py AuthorityClass exists; cleanup-policy/report not added. Overlaps #3970. | cluster:cleanup-report | A |
| #3897 | Epic: Mission-lifecycle robustness — preflight + abandon/cle | deferred capability | Feature= | P1→P2 | M3= | keep | Epic; children #3969, #3970 open (#5670 closed). | cluster:cleanup-report | A |
| #3925 | Repeat reviews should narrow to the delta | deferred capability | Feature= | P3= | M9= | keep | Review-step guidance comes from the Mission Type (open-packs). The implement-review skill is Core's. A cheap delta-range hint is possible on the #7403 review range. Larger review-contract change belongs in the #8538 rebuild. | home:open-packs (prompt half) | G |
| #3926 | merge: coord-triple teardown deletes the branch before remov | already delivered | Bug= | P1= | M3= | close completed, after addressing the 1 Oct recurrence and three residuals | PR #4378 (f194d10956) orders worktree->branch->flatten, raises CoordinationTeardownError; tests/consolidation/test_coord_teardown_order_3926.py; cleanup now resumable (cleanup_started, consolidate.py:638). | needs-operator | A |
| #3932 | next reports not_started/discovery although spec.md and plan | live defect | Bug= | P2= | M3= | keep | next run-state still disconnected from committed spec/plan before tasks; runtime step selection is #8538 S3. | cloud-kitty | A |
| #3936 | Dependency-lane auto-merge conflict has no guided resolution | live defect | Feature= | P2→P3 | M3= | narrow | Guided resolution shipped (DEPENDENCY_LANE_MERGE_CONFLICT self-heal, pre-resolution base #8392); narrow to finalize-time parallel-lane overlap warning. |  | A |
| #3943 | Run fast tier and architectural gates on the merged mission | redundant | Feature= | P1= | M3= | supersede by #3966 | Running the Mission's verification on the merged tree is #3966's 'mission-declared contracts against the true merge candidate'; Core-suite specifics are this repo's own gates. | dup-of-#3966, cluster:integration-view | A |
| #3944 | Documented way to add a subtask to a WP after finalize-tasks | deferred capability | Feature= | P2→P3 | M11= | keep | No `add-subtask` on main. Extends the hard-coded WP/subtask machinery, so it is a candidate to defer into the #8538 rebuild. The friction is real, but rare (once). | — | H |
| #3945 | Offer implement --include-approved to base a claim on approv | deferred capability | Feature= | P2→P3 | M3= | narrow | `implement --incorporate <lane>` (workflow.py:1719) covers the stale-lane route; narrow to claim-time warning/option for approved siblings. |  | A |
| #3947 | Auto-generated retrospective is tautological | live defect | Feature= | P2→P3 | M11= | keep | Seam landed (#6385 closed). The generator still emits "WPs completed without rejection cycles" as helped (retrospective/generator.py:1149-1175) and no payloads. | — | H |
| #3955 | Route move-task dependent-lane hints to the orchestrator | live defect | Feature= | P3= | M11= | keep | move-task still prints per-dependent lane commands to the mover's stdout (tasks_dependency_graph.py:279-296). Hints now say merge/implement, not rebase. The routing ask stands. | — | H |
| #3956 | decision open --flow rejects tasks/implement; post-plan dec… | live gap | Bug→Feature | P2→P3 | M7= | keep | `_OPENABLE_FLOWS = (SPECIFY, PLAN)` at `cli/commands/decision.py:453`. It is a fixed step-name list, so fold into S1b's generic steps rather than extend it. |  | E |
| #3959 | Share the pytest test-venv across lane worktrees | superseded | Task= | P2→P3 | M8= | close not planned | Sharing a source-carrying test venv across checkouts contradicts the operator ruling of 2026-12-23 (#7760): every checkout is tested with its own environment. | needs-operator | F |
| #3965 | Build a single detached integration view from the approved l | deferred capability | Feature= | P1= | M3= | keep | Child of #3894; no builder on main. | cloud-kitty, cluster:integration-view | A |
| #3966 | `accept` evaluates the shared integration view, not a pre-co | deferred capability | Feature= | P2= | M3= | keep | Child of #3894; absorbs #3943. | cloud-kitty, cluster:integration-view | A |
| #3967 | `merge` consumes the same integration view, or proves byte-i | deferred capability | Feature= | P2= | M3= | keep | Child of #3894. | cloud-kitty, cluster:integration-view | A |
| #3968 | Init/transition preflight: echo topology, env, next mutation | deferred capability | Feature= | P2→P3 | M11= | keep | Not built. Child of #3897 (open). Useful disclosure, no defect. | — | H |
| #3969 | Explicit `abandon` / `resume` / `clean-partial` semantics; p | deferred capability | Feature= | P2= | M3= | keep | No abandon/clean-partial command; burned-ID debris now refuses retry (#4069 evidence). | cluster:cleanup-report | A |
| #3970 | Machine-readable cleanup postcondition report (expected/reta | deferred capability | Feature= | P2= | M3= | keep | consolidate prints Removed/Kept/Retained per lane but no machine-readable postcondition report; overlaps #3895 scope item 3. | cluster:cleanup-report | A |
| #3975 | Decision-log wrap fails open silently: a failed DecisionGitL | live defect | Bug= | P1= | M3= | keep | runtime_bridge_decision_log.py:205 docstring/behaviour still fail-open to unwrapped emitter. Silent loss, rare trigger. | p0-check, cloud-kitty | A |
| #3987 | Fresh-project onboarding: governance doesn't land; `init --h | live defect (residual) | Bug= | P1→P3 | M11= | narrow | Interview/generate bugs went with src/charter (D9). Errors citing charter.md are gone (only incumbent_notice lists it). Still live: `init --here` in `__init__.py:19` docstring and `verify_enhanced.py:371` hint. No `--here` flag exists. | — | H |
| #3996 | Finalization can overwrite review baseline with post-impl me | live defect | Bug= | P1= | M4= | keep | `phase_advance.py:481` still captures the target tip as baseline. `mission_base_sha` (recorded at create) is available for the fix. Absorbs #2961 B2. |  | C |
| #4015 | Budget-guard sweep residual: mixed timing+functional tests | deferred capability | Task= | P3= | M8= | narrow | Several listed tests (charter/, glossary/) were deleted by Saving Grace. Re-census the survivors. The 24 Dec ruling "retire ratchet gates rather than accommodate them" favours deletion over vocabulary work. | cluster:timing-budgets | F |
| #4017 | e2e harness trips ensure_runtime 'Global asset input changed | live defect | Bug= | P2= | M8= | keep | Refusals test still `skip` at tests/e2e/test_worktree_owned_root_concurrency.py:603-614. The error is still raised at src/specify_cli/runtime/asset_preparation.py:1203. Not yet known whether the product or the test is at fault. | cluster:test-isolation | F |
| #4044 | [PR#4029] squad MINORs: dry-run skipped bucket mislabels | already delivered (part) | Bug→Task | P3= | M8= | narrow | Item 1 was fixed by #7421. Only the non-discriminating test is left (test_backfill_runtime_state_cli.py:191). |  | F |
| #4069 | Follow-ups from the 3.2.6.1 squad: same-slug concurrent roll | live defect | Bug= | P2= | M3= | keep | _plan_orphan_scaffold_removal (mission_creation_rollback.py:167) still pattern-matched; meta-less debris now turns into refused retry (09-30 evidence). |  | A |
| #4085 | upgrade --agent-check returns a downgrade command on action  | live defect | Bug= | P2= | M6= | keep | `cli/commands/upgrade.py:320` still sets `upgrade_command` on the `action: none` payload. |  | C |
| #4089 | accept --no-commit writes matrix and status views | live defect | Bug= | P2= | M4= | keep | Help text still reads "without writing metadata or status changes" (`accept.py:1804`). Whether files are written was not re-run. | cluster:acceptance-matrix | C |
| #4110 | Annotation rows have no audit shape family | live defect | Bug= | P2= | M5= | keep | `status_event_row_artifact_type` (`audit/shape_registry.py:301`) still has no annotation branch. The audit report is still 67% noise. | — | D |
| #4122 | Spec Kitty does not work properly in Claude Desktop | unresolved responsibility question | Feature= | P1→P2 | M9= | keep | No reproducible failing Desktop operation recorded (25 Sep groom). Blocked on `spec-kitty-planning#2660`, which this session cannot read (403) and is likely wind-down-era. Re-route the integration-shape decision to Wayfinder (Native Kitty D3). | cluster:desktop-hosts, home:wayfinder, needs-operator | G |
| #4169 | `mission close --discard` cannot commit its own flatten when | live defect | Bug= | P1→P2 | M3= | narrow | Kept-target variant fixed by #8149 (closed); deleted-target shape now refuses earlier with PLANNING_CHECKOUT_MISSING; narrow to a followable remedy. |  | A |
| #4182 | Windows: os.open write sites lack O_BINARY | live defect | Bug= | P3= | M10= | narrow | The cited sites are mostly gone (charter_yaml_io, zeitgeist, pre_review_gate). Re-audit the current ones: `asset_preservation/backup.py:35`, `invocation/writer.py:346`, `services/launcher.py:262`, `intake/brief_writer.py:99`. | label-need, cluster:encoding | D |
| #4221 | Research templates/event authoring vs next guards (core half | deferred capability | Bug→Feature | P2= | M1→M7 | narrow | #8496 deleted the name-keyed research guards (comment of 23 Dec). What remains is declarable count/gate-event guards and a real `publication_approved` writer, which is definition-driven work (#8538 S1b/S3). Supersede once that slice lands. | cloud-kitty | C |
| #4227 | Cross-mission validation gaps: owned_files overlap and stale | deferred capability | Bug→Feature | P1→P2 | M3→M11 | keep | Capability request (cross-mission ownership/blocker validation), not a defect in an existing check. |  | A |
| #4230 | Acceptance records anchor SHAs that rebases orphan | live defect | Bug= | P2→P3 | M4= | keep | A process/evidence durability concern. No consolidation fix found. Bounded and loud on audit. | cluster:acceptance-matrix | C |
| #4232 | acceptance-matrix: functional ids only; later-added FRs | live defect (narrow) | Feature= | P2= | M4= | keep (narrow) | Rows now follow the declared `gated` kinds (`mission_finalize_lanes.py:558`, `gated_spec_requirement_ids`; #8389). NFR/C rows exist when the type declares them gated. Narrow to ids added after finalize, and to `reported` kinds (SC) that have no verdict slot. | cluster:acceptance-matrix | C |
| #4277 | Auto-discover the PR merge commit for --merge-commit recordi | live defect | Feature= | P3→P2 | M3= | narrow | Drop forge/tracker discovery (tracker retired ADR 2026-12-17-1). 12-25 specimen: accept cannot record a rebase-merged landing (open-packs#507): real journey. |  | A |
| #4279 | [squad] MINOR findings from PR #4278 | live defect | Task= | P3= | M4→M11 | keep | The "before the PR merges" wording is still at `review/_mode.py:35` and `ERROR_CODES.md:20,258`. It is a remedy text that cannot work as written. |  | C |
| #4280 | review-cycle: CRLF retained artifact never verifies durable | live defect | Bug= | P3= | M10= | keep | Semantics decision (exact bytes against normalised) still open. Edge case on Windows autocrlf. | cluster:encoding | D |
| #4304 | tech-debt(sonar): adjudicate src/ security findings | deferred capability | Task= | P1→P2 | M8= | narrow | Sonar main now has new_security_rating=1 (A, live API). zeitgeist_client/operability.py is gone. Re-count after Saving Grace; keep the clause to escalate any real injectable S6350. |  | F |
| #4316 | decision: mission reopen after --discard must clear discarde | live defect | Bug= | P2= | M3= | keep | Operator ruled 21 Dec: discarded Mission terminal; reopen/next must refuse. Not implemented (no discarded_at check in reopen). |  | A |
| #4363 | 10 of 27 occurrence_map.yaml fail their own schema | redundant | Bug= | P3= | M12= | close not planned | `src/charter` is gone. The schema now lives at `specify_cli/assets/schemas/` and has a canonical template (`assets/templates/occurrence-map-template.yaml`). Landed maps are immutable history, and a corpus validator would be new machinery. The "copy an old map" | label-need | I |
| #4414 | Epic: one guided, resumable project setup (local + Team Kitt | deferred capability | Feature= | P1→P2 | M11= | narrow | Team Kitty/Zeitgeist half retired (#6164; Team Kitty retired 25 Dec). Keep the local guided `setup` only and retitle. 11 of 12 children closed; #4680 remains. | — | H |
| #4419 | PR #4415 squad MINORs: op-closures spine excluded from v2 mi | live defect | Bug= | P2= | M3= | narrow | Item 1 moot (v2 migration absent on main); invocations_cmd.py:234 still per-file status; keep spine-aware list + truthful close route for pre-existing Ops. |  | A |
| #4437 | Epic: CI pipeline honesty | live defect (epic) | Task= | P1= | M8= | keep | Open children are #4732, #5076, #5511, #6166, #6816, #7185, #7195, #6959, #7488, #7811, #7819, #7820 and #3260. It is the owner of "never-run tests read as passing" by ruling. |  | F |
| #4466 | Squad MINOR findings on PR #4458 (init clone repair) | live defect (minor) | Task= | P3= | M9= | keep | PR #4458 merged 15 Sep. Item 1 still present: `init.py:176` `data.get("agents", {}).get("available")` raises on a scalar `agents`. Each item still needs a re-check before it is picked up. | — | G |
| #4494 | Command to purge an abandoned mission's spec artifacts | deferred capability | Feature= | P2→P3 | M11= | keep | Not built. `mission close --discard` and the runtime_abandoned record exist (mission_type.py:336, 615-620). Fix the stale dashboard reference in the body. | — | H |
| #4514 | EPIC: Systemic CLI runtime performance | deferred capability | Task= | P1= | M13= | keep | Functional epic for M13. The dashboard finding was already removed (#5530). | — | D |
| #4516 | [Perf 1] Doctrine/config assets re-parsed every lookup | live defect | Feature= | P1= | M13= | narrow | The glossary store and the org-pack resolver are gone with `src/glossary` and `src/charter` (#8393). Keep only the `ensure_global_agent_commands` render and reassess (`agent_commands.py:829-838`). | — | D |
| #4517 | [Perf 2] Every invocation imports events lib + init graph | live defect | Feature= | P1= | M13= | narrow | Item 1 is delivered: `events/adapter.py` now uses `find_spec`. Item 2 remains: `_build_app` registers `init` on every non-hook invocation (`__init__.py:194-205`). | — | D |
| #4518 | [Perf 3] next re-reads/re-reduces the event log | live defect | Feature= | P1= | M13= | keep | `materialize_snapshot` still reads the file twice (reducer.py:405-406). The board is now carried (#7539). The `next` decision path is rebuilt by #8538 S3. | cloud-kitty | D |
| #4519 | [Perf 4] Retrospective summary is quadratic | live defect | Feature= | P1= | M13= | keep | `build_summary` (retrospective/summary.py:386) and `FsMissionResolver(repo_root)` per call (mission_resolver.py:1061) remain. This is M13's linear-scaling item. | — | D |
| #4522 | [Perf 7] Git subprocess fan-out per file | live defect | Task= | P2= | M13= | keep | `_stage_requested_files` (commit_helpers.py:784) and `_paths_uncommitted_in_primary` remain. `planning_recency` moved to `consolidation/`, so the body's paths need updating. | — | D |
| #4525 | [Perf 10] next's status import pulls charter/doctrine tree | live defect | Task= | P3= | M13= | narrow | The charter and doctrine graph is gone (#8393). What remains is that `specify_cli/status/__init__.py` eagerly imports about 40 submodules on the `next` path (decision.py:33-35). Re-measure. | — | D |
| #4527 | Squad MINORs from #4497 (retrospective summary wording) | live defect | Task= | P3= | M12→M11 | keep | `retrospective/generator.py:1050/1066` still reuses the "not machine-readable" summary when only the verdict is missing. That is operator-facing message accuracy, so M11. |  | I |
| #4563 | Third copy of vibe skill_paths check | live defect | Task= | P2→P3 | M12= | keep | `tool_surface/providers/native_config.py:365` `_vibe_skill_path_present` duplicates `skills/vibe_config.py:180`. An import-cycle layering call; no user impact. |  | I |
| #4625 | safe-commit refuses main while specify targets it: two branc | superseded | Bug= | P2= | M3= | close completed | Create now mints a Mission topic branch on every target (ADR 2026-11-06-3); --commit-to-target is the explicit per-Mission opt-in; charter-commit flow gone with governance (4.0.0). #4632 folded. | needs-operator | A |
| #4664 | CLI JSON contract: converge deferred error envelopes | live defect | Task= | P2= | M11= | keep | `status_commits_not_undone` second document still emitted (finalize_status_surface.py:136). The candidate list includes retired surfaces (tracker, merge): re-inventory before work. | cluster:json-fidelity | H |
| #4666 | Pytest prompt reaper deletes live CLI handoff prompts | live defect | Bug= | P2= | M8= | keep | tests/conftest.py:1668-1771 still delta-sweeps the shared prompt_tmp_dir namespace, which is keyed only on the checkout. The race with a concurrent CLI run in the same checkout is still present. | cluster:test-isolation | F |
| #4680 | specify buries its deferred-questions notice in last line | live defect | Task= | P2→P3 | M11= | keep | Still a trailing dim line (missions/plan/specify_interview.py:109, plan_interview.py:109). Small, ready. | — | H |
| #4727 | Route windows_paths `_current_platform()` via seam | deferred capability | Task= | P3= | M10= | keep | Gate-tracked, fail-closed completeness follow-up, not a live defect. | — | D |
| #4732 | CI: execute deferred out-of-matrix promotions (#4374) | live defect | Task= | P2= | M8= | narrow | Drop the charter/tracker/dashboard trees (deleted or retired). Add the non-corpus tests/contract modules that lost their home in #8578. A real red merged unseen through an out-of-matrix tree (#4813). |  | F |
| #4740 | plugin build warns 'Config file not found: /.kittify/…' | live defect | Bug= | P3= | M9= | keep | Reproduced on 0544370f. `plugin.py:62,67` builds projectors without a project root. `agent_config.py:79` warns. Cosmetic, false alarm only. | cluster:plugin-bundles | G |
| #4745 | Fold agent-layer mission resolution onto selection seam | live defect | Task= | P3= | M12= | narrow | `mission_feature_resolution.py:345` `_list_mission_spec_candidates` is still a second scanner. Narrow to items 1 and 2 (no behaviour change), as the 21 Dec note says. |  | I |
| #4748 | Dependency & security-hygiene (epic) | unresolved responsibility | Task= | P3= | M6= | keep | Functional epic, 3 of 3 children closed. Kept as the standing home for advisories. The Operator may close it until a new advisory arrives. |  | C |
| #4781 | Windows: repo unclonable without core.longpaths | live defect | Task= | P3= | M10= | keep | Contributor onboarding doc gap. Cheap. | — | D |
| #4793 | Epic: complete TeamSpace→Team Kitty rename | superseded | Task= | P1→— | M12= | close not planned | The target term was retired (Team Kitty retired 25 Dec, hosted removed in #6164). #8576 deleted the TeamSpace residue and renamed `teamspace-blocker` to `blocker` with no alias. #7389 removed the dry-run flag. One docstring hit remains. |  | I |
| #4802 | Evidence gate made non-blocking; orchestrator merge path ung | superseded | Bug= | P2→— | M4= | close not planned | #8578 withdrew `orchestrator-api` (merged 26 Dec, ADR 2026-12-25-1). No `orchestrator_api` remains in src. CLI `consolidate` runs `_assert_mission_terminal_ready` (`phase_claim.py:152`) before any mutation, so the docstring claim now holds. |  | C |
| #4807 | Epic: tool-surface projection honesty | umbrella | Feature= | P2= | M9= | keep | 22 children, 18 closed. Open: #5225 (proposed close), #7761, #7787, #7992. Add #5677 as a child. | cluster:tool-surface-honesty | G |
| #4815 | Lift live legacy missions to snapshot schema v2 | deferred capability | Task= | P3= | M5= | keep | `_target_schema_version` (reducer.py:351) still re-emits the on-disk schema. Low impact: accept derives attribution live. | — | D |
| #4818 | move-task planned-boundary guard is over-broad on terminal t | live defect | Bug= | P2= | M3→M4 | keep | _mt_guard_planned_boundary_lanes refuses any exit from planned without lanes.json, incl. canceled. Fixed lane machine is #8538 S5 territory. | cloud-kitty | A |
| #4824 | Escalate 5 CI/release facts from local memory into docs | redundant | Task= | P3= | M8= | close not planned | A process artefact made of pre-Convergence facts (Blacksmith, integration-tests-*). Its own body says several are stale. The live CI is documented in CLAUDE.md and the workflows. |  | F |
| #4851 | Decide whether the prose-only CI down-route earns its keep | unresolved responsibility question | Task= | P3= | M8→M12 | keep | This is a keep-or-retire decision on a mechanism (prose_only.py plus its tests), which is how M12 reads. No live instance since #4849. | needs-operator | F |
| #4883 | Epic: reclaim deferred squad MINOR findings | deferred capability | Task= | P2→P3 | M12= | keep | 9 of 60 children are open. A process umbrella; P3 under "operational utility first". |  | I |
| #4885 | Evaluate removing/simplifying the runtime asset-reassess gat | deferred capability | Task= | P2= | M3→M12 | keep | 'Global asset input changed' gate still at asset_preparation.py:1203; challenge-the-mechanism question = M12. |  | A |
| #4898 | [bug] next --result failed/blocked sets an unclearable block | live defect | Bug= | P1= | M3= | narrow | Software-dev board-dispatched WP steps mitigated (runtime_bridge FR-016 #4898-adjacent); engine.py:683 still sets unclearable blocked_reason for other families. next is #8538 S3. | cloud-kitty | A |
| #4902 | Windows 11: RC4 still cannot install on a real desktop | redundant | Bug= | P1= | M10= | close not planned | No command or output was ever captured. The only Windows evidence (comment) shows rc4 installs fine, and the diagnosed failure (#4923) is closed completed. The install route has since moved to the release index. | needs-operator | D |
| #4915 | Epic: user-data & customization preservation | deferred capability | Task= | P1= | M5= | narrow | Drop the charter-interview children (interview loss is gone with #8393). Keep init, upgrade and skills preservation (#8461, #7787). | — | D |
| #4937 | move-task gate refusals exit 0 | live defect | Bug= | P2= (raise rejected) | M4= | close completed after one repro (both refusals exit 1) | A false success to every harness that branches on `$?`, in the operator-betrayal class. Not re-run on main; the generic `_output_error` path does not exit by itself. Needs a repro on main before any escalation. | p0-check | C |
| #4946 | User-content-preservation follow-ups (epic #4915) | live defect | Task= | P2= | M12= | keep | `backup_before_overwrite` is adopted only by the hook installers. `text_sanitization.py` is still a separate path. The config-desync-on-preserved-remove item can lose user data, so keep P2. |  | I |
| #4955 | [bug] status.json and append-only mission logs fail closed ( | live defect | Bug= | P2= | M3= | keep | status.json / append-only logs without driver still fail closed on divergence; safe direction. | cluster:merge-drivers | A |
| #4963 | backfill-runtime-state flips done WPs to claimed (exit 0) | live defect | Bug= | P1= | M5= | keep | The standalone `migrate backfill-runtime-state` and `normalize-lifecycle` (migrate_cmd.py:1111) still exist with no ordering guard. Legacy pre-2.0 only. Operator lowered it P0→P1 (30 Sep). | — | D |
| #5001 | Epic: Merge/coord integrity — a terminus command must never | live defect | Task= | P1= | M3= | keep | Epic; terminus children (#5371, #5372, #5784, #5933) live. | cluster:terminus | A |
| #5004 | overwrite_internal classifies by path geography | live defect | Task= | P3= | M12= | keep | Still at `runtime/asset_preparation.py:490` (`path.name.endswith(".lock")`), plus two more `.lock` rules at :1501 and :1507. A low-cost SSOT fix when the code is next touched. |  | I |
| #5011 | finalize-tasks scaffolds issue matrix from spec.md only | live defect | Bug= | P2= | M4= | keep | Reference sets of finalizer and approval guard differ; compounds #7745. | cluster:issue-matrix | C |
| #5014 | Hoist single mission-state audit-root constant | live defect | Task= | P3= | M12= | keep | `.kittify/mission-state-audit` appears as 10 literals in src on main. Cheap, and it prevents silent drift. |  | I |
| #5025 | accept ignores a hand-written matrix under coord; no pointer | live defect | Bug= | P2= | M4→M11 | keep | It is about the remedy and next action (accept does not name `acceptance-verdict`), which is M11. Relates to #7347. | cluster:acceptance-matrix | C |
| #5041 | Decision: canonical home for shared Rich console seam | already delivered | Task= | P2→— | M12= | close completed | The decision was made: the Architect ruled (b), a kernel-owned output adapter (21 Dec, Op `01MAD6SJ`, comment on this issue). Implementation is #2634. |  | I |
| #5048 | Terminus reconciliation — architecture residuals (post-#5040 | live defect | Task= | P3= | M3= | narrow | (b) delivered (tests/consolidation/test_authored_walk_read_error.py, #5048(b)); keep (a) Window-B and (c) LaneAuthorship SSOT. | cluster:terminus | A |
| #5052 | Perf-budget: doctor-ops sweep exceeds 2.0s | already delivered | Bug= | P2= | M13= | close completed (no longer reproduces; no root cause found) | Test still asserts 2.0s (test_doctor_ops.py:565). The weekly performance job passed on the 2026-12-13, 15 and 20 nightlies. Escalations #5049 and #7914 were auto-closed on green. | — | D |
| #5053 | 3-way merge-resolution attribution is unattributable under t | unresolved responsibility question | Bug= | P2= | M3= | close completed (acceptance met: the documented permanent REFUSE) | Strict xfail test_squash_three_way_merge_resolution_is_unattributable says 'soundly unfixable'; #7626 narrowed it to hand resolutions committed onto the target. Fail-closed accepted residual. | needs-operator | A |
| #5064 | Dev env: one sync command yields every tool | already delivered | Task= | P3= | M12= | close completed | ruff and mypy are in the `dev` group (#7415). The gates skip with a `uv sync` hint (#8336). `uv sync --frozen --all-extras` is the documented route and includes `test` (#7760, CLAUDE.md). radon is not referenced in Core src; it is called from Mission Type step | home:open-packs (radon remainder) | I |
| #5065 | Requirement lifecycle status (descoped/retired FR) | deferred capability | Feature= | P2= | M11= | keep | Not built. Child of #1676. Requirement rows may become definition-supplied. Still hit in 5 Missions. | cluster:structured-authoring | H |
| #5069 | safe-commit: refuse (or require --force) implementation comm | deferred capability | Bug→Feature | P2= | M3= | narrow | Never-claimed WP commits now REFUSE at the consolidate closed world (test_canceled_content_residuals former residual 4); existing protection. Narrow to the ACTIVE_WP_* warning noise. | needs-operator | A |
| #5070 | Infer --mission from lane/coord worktree or branch | deferred capability | Feature= | P3= | M11= | keep | Not built. Related to #8388 (open, branch-only mission refusal). | — | H |
| #5072 | WpsManifest: optional mission-level/per-WP `notes` | deferred capability | Feature= | P3= | M11= | keep | Not built: no `notes` field in core/wps_manifest.py. Core half after the 12 Nov split. | cluster:structured-authoring | H |
| #5074 | branch-context: expose the real fork-point / stacked-PR base | deferred capability | Feature= | P3= | M3→M11 | keep | No fork-point field; primary_branch not validated. Diagnostics -> M11. |  | A |
| #5075 | Mutation plugins must prove they took effect; restore lane | redundant | Task= | P3= | M8= | split: close the CI-lane half not planned (ADR 2026-04-20-1); new Task to delete the two dead _3115 mutation plugins | ADR 2026-04-20-1 (Accepted) keeps mutation testing local-only. A mutation score is a proxy (DIRECTIVE_056). Two of the four scripts/mutants plugins target sync tests that have been retired; deleting them is campsite work. | needs-operator | F |
| #5076 | Wire charter's zero-mypy / commitlint / security-audit gates | live defect (part) | Bug→Task | P1→P2 | M8= | narrow | bandit and pip-audit landed (ci-nightly.yml:2257, ci-router pip-audit #8022). The commit-message and markdownlint steps are now honestly `continue-on-error`. Left: no workflow runs mypy (Makefile:102 only). |  | F |
| #5084 | Class-level fail-open audit: lint for permissive defaults | deferred capability | Task= | P3= | M12= | close not planned | It proposes a new lint class. Its parent meta-tracker #5059 is closed. M12 says no new enforcement by default, and fail-open instances are filed and fixed one by one where found. | needs-operator | I |
| #5087 | Mutating verbs print outcome before slow tail work | unresolved responsibility question | Bug= | P3= | M13= | keep | `triage:repro-needed`. Only one post-#3680 witness, with no duration recorded. Keep until reproduced; close if no witness appears. | — | D |
| #5093 | Mission tracers: auto-seed at create, warn at accept | misfiled concern | Feature= | P3= | M11= | move (home:open-packs) | Mission tracer files are this repository's charter practice, not Core behaviour. Seeding them at create bakes doctrine into Core (ADR-0007). They belong as a definition-supplied artefact or step. The procedure half is already open-packs#232. | home:open-packs, needs-operator | H |
| #5095 | analyze: report-only citation-resolver helper | deferred capability | Task= | P2→P3 | M11= | keep | Not built. Report-only helper, a nice-to-have. Prompt step would land in open-packs. | — | H |
| #5098 | make ci-parity --run: run CI-selected shards locally | deferred capability | Feature= | P2→P3 | M8= | keep | A contributor convenience for shortening feedback. It does not stop broken code from shipping. |  | F |
| #5099 | One writer per checkout: concurrent implementers/reviewers g | live defect | Task→Feature | P1→P2 | M3= | narrow | concurrent-mission-writers-01M4BT23 shipped atomic single_branch claim + shared-workspace warning (FR-008/009); remaining: per-actor worktree for concurrent reviewers. |  | A |
| #5101 | Asset-preservation tidy-ups: byte-identity + dirty seam | superseded | Task= | P3= | M12= | close not planned | Both subjects are gone. `runtime/migrate.py` (`classify_asset`/`filecmp`) is not on main. The cross-package caller `doctrine/sources/git_source.py` left with `src/doctrine` (#8393). No `_dirty_entries` importer remains. |  | I |
| #5103 | EPIC: Test suite friction — CI topology & lanes | deferred capability (epic) | Task= | P3= | M8= | keep | Live children: #3959, #4851, #5075, #2956, #5064, #5098, #5250, #5496, #5553, #5556, #7256, #7259, #7411, #7937. |  | F |
| #5105 | EPIC: Test suite friction — test isolation & concurrency | deferred capability (epic) | Task= | P3= | M8= | keep | Open children: #2451, #4017, #4666, #5706. | cluster:test-isolation | F |
| #5106 | EPIC: Test suite friction — red-on-main & stale tests | live defect (epic) | Task= | P2= | M8= | keep | Holds the open nightly reds #8488, #8572, #8573 and #8582. The nightly has been red 5 of 5 runs (22 to 26 Dec). |  | F |
| #5109 | EPIC: Test suite friction — test & tooling performance | deferred capability (epic) | Task= | P2→P3 | M8= | keep | The open children (#4015, #5753, #7805, #7812) are timing-budget and economy chores. | cluster:timing-budgets | F |
| #5122 | Epic: External-content intake & import lifecycle | redundant | Feature= | P2→— | M11= | close not planned | Children #706, #436, #695 closed. The `--from-ticket` half is tracker, retired (ADR 2026-12-17-1). Only #1638 remains, and it stands alone. | — | H |
| #5125 | report-only transaction: relocate out of git/ | live defect | Task= | P2→P3 | M12= | keep | `git/report_transaction.py` is still in `git/`. The Operator ruled the placement on 27 Sep. A structural move; keep the "actionable fail-closed messages" item. |  | I |
| #5134 | Runtime startup serialization: bound the wait | live defect | Task= | P2= | M12= | keep | `asset_preparation.py:1299/1302/1553` still call `machine_file_lock(..., blocking=True)` with no timeout. A hung peer wedges every later startup, which an operator hits as a hang. |  | I |
| #5142 | Scanner non-vacuity part 2: read/decode swallows | live defect (part) | Task= | P3= | M8= | narrow | Fix the specific swallow sites that let a gate pass over files it never read. Drop the extension of the meta-gate to scripts/: that is new enforcement machinery (DIRECTIVE_056). Child of #8399. | cluster:ratchet-retirement | F |
| #5143 | Gitignore "must be ignored" predicate exists four times | live defect | Task= | P3= | M12= | keep | `state/doctor.py` and `tests/specify_cli/test_gitignore_contract.py` are both on main. A cheap SSOT fix. |  | I |
| #5145 | Adopt _content_identity in six descriptor matchers | deferred capability | Task= | P2→P3 | M12= | narrow | It asks to strengthen ratchets. #5198's 23 Dec narrowing says to correct or retire before strengthening. Narrow to: for each gate, state its actual strength, or retire it if it protects nothing. | cluster:ratchets | I |
| #5147 | Consolidate two duplicated parity test files | redundant | Task= | P3= | M12= | narrow | Item 2's file is gone. `tests/cross_branch/test_parity.py` remains. Narrow to item 1 (retire it after naming the surviving reducer test). | cluster:ratchets | I |
| #5149 | Extend CLI reference parity to option level | deferred capability | Task= | P3= | M12= | narrow | The 72 s tombstone `test_retired_check_residual_option_is_absent` is still at :159. Narrow to retiring the tombstone, since retiring a ratchet is a valid M12 outcome. Option-level parity is optional. | cluster:ratchets | I |
| #5150 | No sanctioned way to flatten a live mission minted with an u | deferred capability | Feature= | P2→P3 | M3= | keep | No flatten/re-topology command; size-default settlement (ADR 2026-11-06-3) removes the main cause. |  | A |
| #5154 | lanes.json rebuild can recompose a never-created branch | live defect | Bug= | P2= | M5= | keep | `_rebuild_lanes_if_wedged` (migration/mission_state.py:1016, 1440) is unchanged. | — | D |
| #5157 | doctor coordination --fix --json prints text before JSON | live defect | Bug= | P2= | M11= | keep | Unconditional `console.print` fix lines remain (_coordination_doctor.py:1810, 1819, 1831, 2430). | cluster:json-fidelity | H |
| #5159 | auto_commit:false leaves review artifacts uncommitted; guard | live defect | Bug= | P2= | M4= | keep (narrow) | Item 2 (cycle overwrite) was fixed under #5194 (closed). Narrow to items 1, 3 and 4. |  | C |
| #5162 | Audit: strip WP/T-id labels from pre-existing tests | deferred capability | Task= | P3= | M12= | close not planned | An unbounded, suite-wide mechanical sweep, which DIRECTIVE_056 rules out ("no unrelated historical cleanup"). Tests are cleaned when touched, under the campsite rule. |  | I |
| #5193 | Pack skills: share agent commands through charter packs | superseded (ownership moved) | Feature= | P1→P3 | M9= | move (home:open-packs) | ADR 2026-09-27-1 retired from Core. `RETIRED.md:68` names the owner as Open Packs (ADR-0007). The Core implementation (`src/charter/offering/pack_skills`) was deleted with Saving Grace. Serving goes through Charter (charter#107). | home:open-packs, needs-operator | G |
| #5198 | Correct three gate helpers that overstate enforcement | live defect | Task= | P3= | M12= | keep | Already narrowed (23 Dec). `_MIN_DISCOVERED_ROWS` is still only in the docstring (`test_single_mission_surface_resolver.py:72`). These are honest-verification corrections. | cluster:ratchets | I |
| #5200 | Ratchet-remediation carry-overs | redundant | Task= | P3= | M12= | narrow | `test_ratchet_baselines.py` is gone. Narrow to the test-helper promotion (`tests/runtime/_next_mission_scaffold.py` imports privates from an integration test). The dead-symbol prose item follows #5497. | cluster:ratchets | I |
| #5211 | Generate step prompts from action / mission type / repo sha… | superseded | Feature= | P2→— | M7= | supersede by #8565 (now) | S1 WP06: prompts are "the generic authored prompt plus the declared moves". Prompt content is authored upstream (Open Packs/Charter, #8393). The parent #3896 is closed. |  | E |
| #5213 | State-surface registry: proposal/scaffold/ephemeral classes | deferred capability | Feature= | P2→P3 | M12= | keep | `AuthorityClass` still lacks the three classes (`state/contract.py:40`). No consumer acts on them yet, so this is a challenge-necessity case under the open parent #3895. |  | I |
| #5225 | upgrade/agent config sync fails in a worktree (Owner effect  | already delivered | Bug= | P2= | M9= | close completed | Repro on 0544370f: `agent config sync` in a linked worktree exits 0 with no conflict. `upgrade` refuses on purpose with `UPGRADE_IN_WORKTREE` and a remedy (`upgrade/checkout_guard.py:43`). Related fix #7783. | cluster:tool-surface-honesty | G |
| #5227 | Acceptance-matrix integrity & authoring (sub-epic) | unresolved responsibility | Task= | P2= | M4= | keep | Functional sub-epic of #3044, 8 of 17 children open, including P0 #5464. | cluster:acceptance-matrix | C |
| #5246 | bug: implement fix mode misses a prior rejection when the pr | live defect | Bug= | P2= | M3= | keep | _review_cycle_wp_dir / has_prior_rejection still without missing-dir degrade. | cluster:context-authority | A |
| #5250 | ci: advisory Python 3.14 canary + declared-vs-tested guard | deferred capability | Task= | P2= | M8= | keep | No 3.14 job at main, and requires-python is unbounded, so 3.14 installs are untested. #3189 was closed on the understanding that this issue delivers its done-bar. |  | F |
| #5251 | Audit resolve-then-contain for 3.13 symlink loops | live defect | Task= | P1→P2 | M12= | keep | The commit path is fixed: `kernel/resolution.py:101` `resolve_commit_path`, used by `safe_commit_cmd.py`. The remaining audit is about 88 functions with no confirmed divergence. Not a known defect, so P2. |  | I |
| #5260 | Conflict-marker guard misses 8-char markers; 3 READMEs | live defect | Bug= | P2→P3 | M8= | keep | Verified on main: `<<<<<<<<` markers at line 26 of three archived tasks/README.md files. The guard regex `^(<<<<<<<\/>>>>>>>) ` is at test_archive_root_byte_identical.py:942. Archival content, so lower impact. |  | F |
| #5264 | Recovery hints still point at the wrong command after #4905 | live defect | Bug= | P1= | M3= | narrow | review/_mode.py:41 and ERROR_CODES.md:22 still say backfill-identity records the baseline; items 1-2 recheck. |  | A |
| #5282 | `consolidate --strategy rebase` fails the reconciliation gat | live defect | Bug= | P2= | M3= | keep | lanes/consolidation.py:1728 plain `git rebase` remains; strategy unusable multi-lane. Fix or retire the strategy. | needs-operator | A |
| #5291 | consolidate: "stash, then reset" guidance (root checkout cas | live defect | Feature= | P3= | M11= | keep | Already narrowed (8 Nov) to the repository root checkout. CLAUDE.md lists this residual. `lag_with_edit_guidance` covers non-root checkouts only. | cluster:consolidate-recovery | H |
| #5292 | Align the .gitattributes meta.json merge-driver glob with th | live defect | Bug= | P2= | M3= | keep | .gitattributes still `kitty-specs/**/meta.json merge=spec-kitty-meta` (any depth). | cluster:merge-drivers | A |
| #5319 | safe-commit refusal text and spec-commit help recommend SPEC | live defect | Bug= | P1= | M3= | narrow | #7420 fixed the refusal text; spec_commit_cmd.py:507 help still recommends SPEC_KITTY_ALLOW_PROTECTED_BRANCH_COMMITS (ruling 13 Dec). |  | A |
| #5327 | [bug] recover primary planning status history split from act | live defect | Bug= | P1= | M3→M5 | keep | Salvage of split primary/coord status history for an in-flight Mission = M5 salvage route; `agent mission repair` still ff-only. |  | A |
| #5330 | Mixed-lane canceled-content check: close the five pinned res | live defect | Bug= | P1= | M3= | narrow | Residuals 1, 3, 4 fixed/refused (#6309, closed world); strict xfails remain for 2 and 5 (test_canceled_content_residuals.py:383,624,749). | cluster:terminus | A |
| #5331 | for_review gate accepts a WP with no own commits in a shared | live defect | Bug= | P2→P3 | M4= | keep | The owned-file evidence axis (#6715, `IMPLEMENTATION_MISSING`) protects approval. The early gate is a convenience, so the harm is bounded. #8537 added tier-2 window refusal at submission. | cluster:for-review-gate | C |
| #5333 | merge strategy false-FAILs a mixed lane after a post-approva | live defect | Bug= | P3= | M3= | keep | False FAIL, synthetic side-branch only; safe direction. | cluster:terminus | A |
| #5334 | consolidate crashes mid-run when the lanes change spec-kitty | live defect | Bug= | P1→P2 | M3= | narrow | Part 3 delivered by PR #8101 (resume finishes a landing; test_moved_by_this_run_5334.py). Remaining: self-hosting import snapshot (parts 1-2), dogfooding only. | cluster:terminus | A |
| #5337 | Unify the two lane-spine walkers in the reconciliation gate | live defect | Task= | P2= | M3→M12 | keep | _final_authored_walk and _canceled_content_walk both still on main. | cluster:terminus | A |
| #5339 | Mixed-lane attribution resolver cost is linear in commits × | live defect | Task= | P2= | M3→M12 | keep | Per-commit subprocess resolver unchanged; pair with #5337. | cluster:terminus | A |
| #5343 | finalize-tasks: replace write-then-restore atomicity with a | deferred capability | Task= | P2= | M3→M12 | keep | Write-then-restore (_restore_mission_write_scope) still the mechanism; structural redesign. | cluster:finalize | A |
| #5344 | Guard tests that stay green on a broken product | live defect | Task= | P1= | M8= | keep | Narrowed on 23 Dec to four live vacuous oracles, including consolidate-divergent e2e: an early exit there passes. This is the purpose of M8, and M3 relies on these tests. |  | F |
| #5347 | Fixtures use fabricated mission_id/mid8/SHA; lint gate | deferred capability | Task= | P2→P3 | M8= | narrow | Fix the fixtures whose derived branch or directory names depend on the id shape. Drop the lint-time gate (DIRECTIVE_056: no enforcement just because an expectation exists). |  | F |
| #5348 | Coverage tests on private helpers pin how code is split | deferred capability | Task= | P2→P3 | M8→M12 | keep | Deleting or converting structure-pinning tests serves M12 (verification without obstructing evolution). The remaining file list is from 21 Dec. | cluster:ratchet-retirement | F |
| #5351 | Decide whether to enable ruff PT018 (composite assertions) | redundant | Task= | P2→P3 | M8= | close not planned — Operator decision (PT018 left off) | The quality rules (PT011/012/017/030/031) are enabled. PT018 is a readability rule, and the note of 21 Dec says a baseline is not the outcome. Leaving it off is the decision. | needs-operator | F |
| #5370 | Arbiter override read path may diverge under coord (hypothes | unresolved responsibility | Task= | P2→P3 | M4= | keep | A hypothesis that was never observed. A repro attempt is the first step. |  | C |
| #5371 | consolidate --resume short-circuit can exit 0 with a null mi | live defect | Bug= | P2= | M3= | keep | No fix evidence; residual of PR #5305; exit 0 with null mission_number after operator damage. | cluster:terminus | A |
| #5372 | consolidate: a zero-progress record left by a hard kill (SIG | live defect | Bug= | P2= | M3= | keep | phase_claim.py:515 docstring: hard kill still leaves a resumable zero-progress record; #8101 fixed the lock, not flag re-resolution. | cluster:terminus | A |
| #5379 | [bug] certify planning/coordination snapshots before lane im | live defect | Feature= | P1= | M3= | narrow | #5151 closed as superseded; narrow to folded handoff-guard residual (mission-events.jsonl, coord-born WP .md). |  | A |
| #5380 | [bug] record-analysis still deadlocks on its own phase event | live defect | Bug= | P2= | M3= | narrow | 'External mutable global template authority' refusal gone with local doctrine resolution (string absent from src); remaining: record-analysis DIRTY_WORKTREE on own lifecycle/mission-events rows. |  | A |
| #5415 | Symlink guards never skip on Windows; marker inert | live defect | Task= | P3= | M10= | keep | The `hasattr(os,"symlink")` idiom is in 6 test files (e.g. tests/kernel/test_resolution.py). `requires_symlinks` is still consumed by nothing. | — | D |
| #5456 | next blocks in-flight missions after template change | live defect | Bug= | P1= | M5= | narrow | With no bundled Mission Types, a CLI upgrade no longer changes the template. `_check_template_drift` (planner.py:70-81) still blocks after an edit of the recorded definition, with no migration. Run engine is in #8538 S1/S4 scope. | cloud-kitty | D |
| #5458 | Owned-checkout `--to in_review` skips OWNED_IMPLEMENTATION_M | live defect | Bug= | P0= | M4= | keep | The p0_repro is still marked (`tests/integration/test_p0_repro_5458_owned_in_review_hollow_wp.py:78`). Operator ruled on 22 Dec to defer it to Undertaking II. It blocks M2's "no open P0 Bug". | p0-check, needs-operator | C |
| #5464 | accept never re-checks a negative invariant that has a resul | live defect | Bug= | P0= | M4= | keep | The p0_repro is still marked (`test_p0_repro_5464_accept_frozen_invariant.py:248`). Same Operator deferral and M2 consequence as #5458. | p0-check, needs-operator, cluster:acceptance-matrix | C |
| #5471 | doctor mission-state --fix gives unmerged mission a number | live defect | Bug= | P1= | M5= | keep | Still copies `feature_number` into `mission_number` (mission_state.py:1609-1614). `_terminal_completion_evidence` reads it as consolidated (lifecycle_phase.py:244). Exit 0. | p0-check | D |
| #5475 | Route remaining hand-built git runners through kernel.git | live defect | Task= | P1→P2 | M12= | keep | 29 src files still call `subprocess.run(["git",...])` and 15 parse `worktree list`. A real error-typing and timeout liability, but no user-facing failure is cited. Umbrella for #7218 and #7717. | cluster:git-runner | I |
| #5484 | Persisted absolute paths break on copy/move | live defect | Bug= | P2= | M5= | keep | Family epic. `template_path` absolute in run state.json still feeds the drift check (runtime_bridge_query.py:650). | — | D |
| #5496 | Three quarantined tests run in no CI lane | live defect | Task= | P2= | M8= | keep | Verified: the quarantine marker is still in test_trio_transitions.py, test_verdict_save_performance.py and test_accept_gate_read_surface.py. scripts/ci/quality_gate_decision.py is still present. A test that never runs verifies nothing. |  | F |
| #5497 | Decide: keep or retire the dead-symbol gate | unresolved responsibility question | Task= | P3= | M12= | keep | Narrowed to one decision (23 Dec). The sibling module gate was retired (#2913). #3508 and #5200 depend on the answer. | needs-operator | I |
| #5500 | consolidation traces driver duplicates single-heading tracer | live defect | Bug= | P2= | M3= | keep | union_trace_texts dedups whole identical blocks only; single-heading appends still duplicate. | cluster:merge-drivers | A |
| #5511 | CI Modules/Packs/Aggregate cancel main pushes per ref | live defect | Bug= | P2= | M8= | keep | ci-modules.yml:88-90 still uses `group: ci-modules-${{ github.ref }}` with cancel-in-progress, so a cancelled main tip stays unproven until the nightly. |  | F |
| #5515 | agent tracer-append: internal safe_commit fails in the coord | live defect | Bug= | P2= | M3= | keep | No fix evidence; needs lanes_with_coord repro. | needs-repro | A |
| #5528 | Epic: Mission Status Read API (overview and mission detail) | superseded | Feature= | P1→(leave) | M7= | supersede once #8538 S5 lands | Service and contract moved to events#157. Core consumers (`agent tasks status --json`) read via the read-service client in S5. The orchestrator-api is withdrawn (#8578). | cloud-kitty | E |
| #5539 | agent action implement fails LANE_AUTO_REBASE_FAILED for the | live defect | Bug= | P2= | M3= | keep | lifecycle_sync.py:136-160 opens the lane checkout with create_branch_from=None, so a never-allocated lane branch still fails. |  | A |
| #5542 | Acceptance matrix generated as TODO template; one call per r | deferred capability | Feature= | P2= | M4→M11 | keep | `populate_criteria_from_review_evidence` auto-derives only `code_review` rows. The rest is authoring friction. | cluster:acceptance-matrix | C |
| #5543 | Review artifacts leave PRIMARY-checkout duplicates that bloc | live defect | Bug= | P2= | M3= | keep | No fix evidence; PRIMARY residue of review artifacts blocks implement/accept. | cluster:coord-residue | A |
| #5553 | CI Aggregate: verify skip-if-green re-point live | redundant | Task= | P2→P3 | M8= | close completed (CI Aggregate runs 52013166488, 51956596877) | A one-off post-merge observation task from Oct (#5510). A fault would surface as a failed or fallback aggregate run. No report was made in nearly 3 months. Low confidence: there is no positive record of the check. | needs-operator | F |
| #5556 | ci-quality.yml: apply skip-if-green on ready_for_review | deferred capability | Feature→Task | P3= | M8= | keep | Only an optimisation of runner minutes. ci-quality.yml has no green_match step. |  | F |
| #5602 | test_protection_config_honoring: 2 tests fail locally | live defect | Bug= | P3= | M8= | keep | Reproduced on 20 Oct. The test depends on host git config. | cluster:test-isolation | F |
| #5623 | CI: Mission Status reality check skips its own-file PRs | live defect | Task= | P3→P2 | M8= | keep | A routing hole of exactly the kind M8 names ("routing has no holes"). | cluster:corpus | F |
| #5629 | Investigate & refactor tasks_move_task.py god-module | superseded | Task= | P3= | M12= | keep | 2,899 LOC on main. This is the fixed WP-lifecycle machinery that #8538 S5 (authored states) rebuilds. Supersede once #8538 lands; do not degod it before then. | cloud-kitty | I |
| #5630 | Shrink runtime/mission_runtime → specify_cli allowlists | live defect | Task= | P2= | M12= | keep | The ledgers report adherence while the imports grow (Lab measurement, 13 Dec). CLAUDE.md tracks the failing gates under #8399. This is architectural direction, not metric chasing. | cluster:seams | I |
| #5643 | consolidate --resume: a pure lag after a second-lane interru | live defect | Bug= | P2= | M3= | keep | lag_with_edit_guidance / is_pure_behind_head_lag unchanged; safe direction, wrong advice. | cluster:terminus | A |
| #5675 | single_branch for_review gate counts bookkeeping commits | live defect (narrow) | Bug= | P2→P3 | M4= | keep (narrow) | `for_review_gate.py:152-164` now excludes `acceptance-matrix.json`, `analysis-report.md` and `mission-events.jsonl` (#8554). The remaining case: another Mission's scaffold commit. Approval is protected by #6715. | cluster:for-review-gate | C |
| #5677 | doctor tool-surfaces --fix overwrites user-edited skills, ex | live defect | Bug= | P1= (P0 checked: no) | M9= | narrow | Agent-profile half gone (no `agent_profiles` provider on main). Command-skill overwrite reproduces, but the operator directed it for DERIVED/IGNORED projections (#6113, FR-001). Real residual: `doctor --fix` does not name the regenerated path, though `upgrade` | p0-check, needs-operator, cluster:tool-surface-honesty | G |
| #5692 | finalize-tasks restore: uncommitted foreign event-log writes | live defect | Bug= | P2→P1 | M3= | keep | _restore_mission_write_scope still outside the status lock; item 1 is silent loss of an uncommitted event (reachability by a production writer not established). | p0-check, cluster:finalize | A |
| #5701 | finalize-tasks: canceled WPs are projected from retired fron | live defect | Bug= | P2= | M3= | keep | _project_lane_inputs still reads retired frontmatter lane. | cluster:finalize | A |
| #5702 | One authority for "execution has begun": planning-pin and do | live defect | Task= | P2= | M3→M12 | keep | _execution_has_begun and _execution_has_begun_in_snapshot both on main; single-authority consolidation. | cluster:finalize | A |
| #5703 | doctor mission-state --fix rebuilds lanes.json with position | live defect | Bug= | P2= | M3= | keep | No fix evidence; doctor rebuild has no frozen-membership input. | cluster:finalize | A |
| #5706 | Flaky: test_mission_creation_fire_once fan-out sees 0 | live defect | Bug= | P2→P3 | M8= | keep | Order-dependent leak between files on one xdist worker. The file is present. Seen once (Oct). | cluster:test-isolation | F |
| #5712 | Mission-state migrations miss coord/lane branches | unresolved responsibility question | Task= | P2= | M5= | keep | A design decision for future mission-state migrations. Latent. | needs-operator | D |
| #5719 | Tooling friction from frozen-started-lanes (#5573) | live defect | Task= | P3= | M11= | narrow | Item 1 delivered (mission_creation_scaffold.py). The tasks-prompt mention of analyze goes to open-packs. Core keeps the spec-commit directory argument, the staleness message naming the changed artefact, and the item-4 matrix-refusal routing. | home:open-packs (split) | H |
| #5721 | Residuals of the approval-stamp bound | live defect | Task= | P2= | M4= | keep (narrow) | Windows (#7403) and `RESOLUTION_MERGE_UNREVIEWED` (#5604) closed parts of it. Narrow to the residuals CLAUDE.md lists as open: commit during review, forced-approval routes (a)/(b), planning lanes. Parent #7358. |  | C |
| #5731 | consolidate: report every refusal in one run, across phases | deferred capability | Feature= | P1→P2 | M11= | keep | Claim-phase compounding delivered (PR #5724). Cross-phase remains. A real ergonomic cost, but loud and recoverable. | cluster:one-pass-refusals | H |
| #5733 | `implement` lands the planning-artifact commit before its la | live defect | Bug= | P2= | M3= | keep | Phase order unchanged per issue; pairs with #5905. | cluster:implement-planning-commit | A |
| #5735 | ADR: one implement application service | superseded | Task= | P2= | M12= | keep | The orchestrator_api leg is gone (#8578). The remaining two callers implement step-id-keyed `implement` behaviour, which #8538 S3 (steps by definition) replaces. Supersede once #8538 lands. | cloud-kitty | I |
| #5737 | Finish implement test remediation | superseded | Task= | P2= | M12= | keep | Test couplings to the implement CLI internals that the #8538 rebuild replaces. Supersede once #8538 lands, with #5735. | cloud-kitty | I |
| #5745 | Decision: upgrade exit when only kept local edits | live defect | Task= | P1→P2 | M5= | keep | Operator ruled (b) on 21 Dec. Not implemented: `SUCCESS_KINDS` still excludes `DRIFT_UNRESOLVED` (upgrade/outcome.py:71). Retitle to the ruling's implementation. | — | D |
| #5748 | consolidate --resume cannot complete after an interruption i | live defect | Bug= | P2= | M3= | narrow | Refusal now points at --abort (preflight.py interrupted_alias_fold_guidance, shipped); remaining: heal fold deletions and 'did not reach done' cause. | cluster:terminus | A |
| #5750 | consolidate: three refusals are unrendered or lose their cau | live defect | Bug= | P2= | M3= | narrow | orchestrator-api consolidate-mission removed (#8578); items 3-4 shipped; remaining item 2 (pending mission id ValueError). | cluster:terminus | A |
| #5751 | Bare-slug coordination Mission: remaining single-name anchor | live defect | Task= | P2= | M3= | keep | _planning_prefix dead leg still on main; single-name anchors listed. | cluster:coord-residue | A |
| #5753 | Performance suite: benchmark without threshold; cold-start | live defect | Task= | P2= | M8→M13 | narrow | Drop item 3 (gone with Saving Grace). The remaining items (a threshold-less next cold-start benchmark, the standing import cost of --help) are exactly the "Done when" of M13. |  | F |
| #5755 | [bug] consolidate in a git-submodule project lands the squas | live defect | Bug= | P1= | M3= | keep | Lands then wedges in submodule layout; no fix evidence (#5756 sibling closed). Loud and layout-specific. | p0-check, cluster:git-layout | A |
| #5763 | Mark implement-claim status events explicitly so the --no-au | live defect | Task= | P1→P2 | M3= | keep | Exemption over-broad but carries state, loses nothing. | cluster:implement-planning-commit | A |
| #5784 | consolidate --abort: no tool-mediated way to undo a kill-lef | deferred capability | Feature= | P1= | M3= | keep | No attested undo; needs Operator decision per body. | needs-operator, cluster:terminus | A |
| #5786 | Epic: Non-standard git-layout robustness — .git-as-file, cor | live defect | Task= | P2= | M3= | keep | Epic; #5756 closed, #5755 open. | cluster:git-layout | A |
| #5791 | consolidate: a fresh run after --abort --release-branch keep | live defect | Bug= | P2= | M3= | keep | Open design question; workaround plain --abort. | cluster:terminus | A |
| #5794 | [bug] agent tasks move-task --to in_review on a planned WP c | live defect | Bug= | P2= | M3= | keep | Multi-hop move-task commits partial hops then fails; fixed lane machine (#8538 S5) will replace. | cloud-kitty | A |
| #5797 | [epic] src/runtime/next/ advance-mode wedge cluster — query↔ | redundant | Task= | P2= | M3= | close completed | Meta-tracker: #5669, #5310, #5670 closed; only #4898 open and already a sub-issue of #2017; lifecycle rule says close. |  | A |
| #5815 | Opaque `--review-ref` rejection makes implement refuse | live defect (narrow) | Bug= | P2= | M4= | narrow | The orchestrator-api leg was removed by #8578. `agent status emit --review-ref` (`agent/status.py:387`) can still record an unbacked ref, and `workflow_executor.py:828` refuses it. Narrow to that host path (comment of 26 Dec). | cluster:review-ownership | C |
| #5830 | Fold remaining `spec-kitty-*` skill layer into `spk-*` | deferred capability | Task= | P2= | M9= | keep | 6 `spec-kitty-*` skills remain under `src/specify_cli/assets/skills/` on main (git-workflow, implement-review, mission-review, program-orchestrate, runtime-review, setup-doctor). Already narrowed 21 Dec. | — | G |
| #5838 | corpus-blocking: reality fixture grows past job budget | live defect | Task= | P2= | M8= | keep | The interim cap is 20 min (ci-router.yml:1630). Every Mission landed adds to the cost. The structural fix is still open. | cluster:corpus | F |
| #5841 | runtime_bridge io/composition import cycle | superseded | Task= | P3= | M12= | close completed (cycle gone on main) | Live on main. The `next` runtime bridge is rewritten by #8538 S3, and the Operator paired this with #5842 as one Mission. Supersede once #8538 lands. | cloud-kitty | I |
| #5842 | runtime_bridge: wp_board seam for WP-board selector | superseded | Task= | P3= | M12= | keep | The WP-board action selector is step- and lane-keyed selection, which #8538 S3 and S5 replace. Supersede once #8538 lands. | cloud-kitty | I |
| #5847 | [bug] consolidate squash refuses deterministically when the | live defect | Bug= | P1= | M3= | keep | No fix evidence; workaround --strategy merge. | cluster:terminus | A |
| #5850 | [bug] A Mission that lands on main without accept stays exem | live defect | Bug= | P3= | M3→M8 | keep | pre_accept_exemption (status/cutover_eligibility.py) unchanged; latent CI-gate hole. |  | A |
| #5857 | review lane fast-forward re-probes ancestry in CLI | live defect | Task= | P3= | M12= | keep | `workflow.py:2350-2354` `_lane_diverged_outcome` calls `resolve_origin_check_mode(None)` a second time. The policy lives in two places. | cluster:git-runner | I |
| #5858 | [bug] consolidate --push runs git push with no timeout, no p | live defect | Bug= | P3= | M3= | keep | phase_finalize.py:50 still `git push origin` with no prompt guard/timeout; kernel/git/remote.py:3 says push tracked here. |  | A |
| #5859 | Two rules for which remote | live defect | Task= | P3= | M12= | keep | `git/remote_probes.py:84` `_configured_remotes` vs `kernel.git.remote.resolve_remote`. The divergence is undocumented. | cluster:git-runner | I |
| #5860 | origin freshness contact can pop credential dialog | live defect | Bug= | P3= | M10= | narrow | `GIT_ASKPASS` and `SSH_ASKPASS` are popped (#7420). Narrow to `credential.helper`, `core.askPass` and the Windows post-timeout hang. | — | D |
| #5871 | [bug] consolidate's merge-driver self-heal still overwrites | live defect | Bug= | P2= | M3= | keep | _ensure_merge_driver_git_config (lanes/consolidation.py:684) still writes unconditionally; decision needed. | needs-operator, cluster:merge-drivers | A |
| #5904 | commit-scope gate: cover commit-tree/update-ref plumbing com | live defect | Task= | P3= | M3→M12 | keep | Commit-scope ratchet blind to plumbing; assess under M12 before extending the gate. |  | A |
| #5905 | [bug] implement's planning-artifacts auto-commit records the | live defect | Bug= | P1= | M3= | keep | implement planning-artifacts commit still stages every dirty Mission file; exit 0. | p0-check, cluster:implement-planning-commit | A |
| #5917 | Strict mypy baseline red (single home for mypy debt) | live defect | Task= | P3= | M12= | keep | Re-measured 23 Dec: 72 errors in 36 files. This is now the single home (it absorbed #3913, #2675, #2844). The count is evidence, not a target. The `domain:charter` label is stale. | label-need | I |
| #5933 | [bug] consolidate --resume after COORD_MOVED_AFTER_LANDING ( | live defect | Bug= | P1= | M3= | keep | No fix evidence; target reads done while reviewer reopen sits on coord branch; every route refuses. | p0-check, cluster:terminus | A |
| #5970 | runtime_bridge replays buffered decision events after the ru | live defect | Bug= | P2= | M3= | keep | Flush after run-cursor lock release; runtime_bridge is #8538 S3 territory. | cloud-kitty | A |
| #5985 | Pre-review gate: pytest not importable; no-uv fallback | unresolved responsibility | Task= | P2= | M4→M8 | keep | A policy decision about whether a gate that ran nothing refuses. That is M8's "runs what it claims". | needs-operator, cluster:pre-review-gate | C |
| #5993 | Reconcile init and upgrade to one skill-install decision | live defect | Bug= | P2= | M9= | keep | Delegated ruling 10 Oct holds: a selected-skill failure must not yield an unconditional ready receipt. No delivering PR found. | — | G |
| #5995 | add-history notes embed redundant timestamp/agent prefix | live defect | Task= | P2→P3 | M12= | narrow | The orchestrator-api writer is gone (#8578). Only `agent/tasks.py:1287` still builds the prefix. Narrow to that one writer, with lossless reading of the old form (10 Oct ruling). |  | I |
| #5999 | --help startup: full eager-import shave | live defect | Task= | P2= | M12→M13 | keep | Exactly M13's Done-when ("startup imports only what the invoked command needs"). Its epic #4514 is in M13. |  | I |
| #6001 | Resolve the owned-checkout lock root at the _primary_meta se | deferred capability | Task= | P2= | M3→M12 | keep | birth= key path still in status/mission_write.py; structural simplification. |  | A |
| #6032 | remove_tool_owned_tree: tighten ownership proof when tool_ro | live defect | Task= | P2= | M3→M5 | keep | `_prove_owned` still walks ancestors only (`kernel/tree_removal.py:52`); `init.py:505`, `runtime_bridge_io.py` pass `tool_root=path`. A data-preservation guard: parent #4915 is M5. | cluster:destructive-guard | B |
| #6100 | Epic: Migrate the spec-kitty docsite to doc-kitty | already delivered (residual children) | Feature= | P2= | M11= | narrow | Migration done: #6938 cutover, #6943 DocFX retired, #8596 on 0.9.1, ADR 2026-10-31-1. Keep as parent only for doc-kitty-gap children (#6940–#6942, #7489). Re-parent #3448, #7675, #7676 to #3891. | cluster:docsite | H |
| #6101 | Epic: QA shared ownership of acceptance/BDD | unresolved responsibility question | Feature= | P2→P3 | M8= | keep | Depends on spec-kitty-qa. Its public status after the wind-down is unverified (the proxy refused). If it is private, narrow to slimming the tests/e2e and tests/integration trees. | needs-operator | F |
| #6117 | Epic: Mission Write API | superseded | Feature= | P1→(leave) | M7= | supersede once #8538 S5 lands | The core half (client, launcher, pins, cut-overs) is S5, "authored states and the write transport", using the Events client wheels (24 Dec amendment). | cloud-kitty | E |
| #6143 | Owned-aware plan widen interview: record Decision Moments in | live defect | Bug= | P2= | M3= | keep | Residual of owned-checkout placement; #6114 mitigation (skip interview) still in place per Oct triage; no fixing PR in timeline. | cluster:owned-checkout | B |
| #6152 | Route remaining command-entry repo_root/branch consumers dec | deferred capability | Task= | P2= | M3= | keep | `get_feature_target_branch` still used in `agent/issue_verdict.py:622`, `mission_accept_merge.py:341`, `tasks.py`. Parent design #3129 closed. `triage:needs-revision` looks stale. | label-need | B |
| #6166 | CI routing: pack content and lifecycle.py skip modules | already delivered | Bug→Task | P1= | M8= | close completed | Children #6172, #6173, #6175, #6183 and #6221 are closed completed; #6189 and #6214 are closed not planned. The remaining decision named in the body (#6175) is closed. Reparent #8135 and #8204 to #4437. | needs-operator | F |
| #6176 | Runtime bootstrap crashes when $HOME has '..' or is relative | live defect | Bug= | P3= | M11= | keep | Reproduced at 0544370f (both forms, slash_commands asset). The error says "re-run the command", a dead-end remedy. #7418 fixed only the anchor. | — | H |
| #6195 | Mission Write API (5/9): lane-transition cut-over to the wr… | superseded | Task= | P2→(leave) | M7= | supersede once #8538 S5 lands | The lane-transition cut-over is S5's write transport. "Services only" (25 Dec ruling 4). | cloud-kitty | E |
| #6298 | agent decision verbs: raw traceback on lock timeout / unwrit | live defect (residual) | Bug= | P2= | M11= | narrow | Lock-timeout leg delivered (#7272: `lock_timeout_error` gives DecisionError, rendered in decision.py). API leg removed (#8578). Remains: PermissionError/OSError on an unwritable mission dir. | — | H |
| #6299 | orchestrator-api … report mission_type "" on a coord Mission | live defect | Bug= | P2= | M3= | narrow | #8578 (merged, ADR 2026-12-25-1) removed the `orchestrator-api` verbs. Host leg `agent tasks status --json` still reports `mission_type: ""` (maintainer comment 26 Dec). Narrow title and body to the host leg. | — | B |
| #6300 | decision verify "clean" on diverged index/log; doctor exits  | live defect | Bug= | P2= | M11= | keep | verify.py checks markers only (DEFERRED_WITHOUT_MARKER, MARKER_WITHOUT_DECISION, STALE_MARKER). No index/log comparison. False-clean diagnostic, but the workaround is `doctor decisions --json` `clean:false`. Verification semantics need agreement before work. | p0-check, cluster:json-fidelity | H |
| #6400 | Status events record the actor two ways; profile null | live defect | Bug= | P2= | M4= | keep | Partly addressed (#8066 one actor classifier; `_refuse_unparseable_agent` cites #6400). Profile loss on the `for_review` hop was re-observed on 29 Nov. It feeds #8387. | cluster:independence | C |
| #6411 | Adopt spec-kitty-events 11.0.0 (umbrella): pin bump, LOCAL_… | already delivered | Feature= | P2→— | M7= | close completed | #6425 shipped the pin and removed `LOCAL_ONLY_EVENT_TYPES`. Children #6447/8/9 and #6414 are closed. The pin is now `>=12,<13`. The only child left, #6412, is superseded by #8581. |  | E |
| #6412 | Decisions: write canonical spec-kitty-events Event envelope… | superseded | Feature= | P2→(leave) | M7= | supersede once #8581 (S1b) lands | #8581 WP15 moves every DecisionPoint writer to #402's Mission-level route (`.v2` rows with `definition`). | cloud-kitty | E |
| #6446 | Persist the decision timeout event as DecisionTimeoutExpire… | redundant | Feature= | P2→— | M7= | close not planned | No trigger detects a timeout, and `emit_decision_timeout_expired` is never called. Under services-only writes, a 4-key Core producer is not the route. The dead emitter path is M12 deletion material. | needs-operator | E |
| #6469 | skills.sh credits skills to priivacy-ai; listing 404 | unresolved responsibility question | Task= | P1→P3 | M9= | narrow (in-repo scope of 19 Oct ruling), P3 | The in-repo scope points at `src/charter/offering/skills/`, which is deleted. Skill content now lives in open-packs and `assets/skills`. Outreach lives on a (likely private) plugin tracker, a wind-down concern. Not part of the Mission loop. | needs-operator, home:open-packs | G |
| #6471 | Retire slash-command files; skills only command surface | unresolved responsibility question | Feature= | P1= | M9= | keep | Operator ruling 19 Oct: ADR first. Native Kitty D3 (harness adaptation) is the frame. Partial work agreed with zohar 27 Oct; nothing retired on main yet (Windsurf still listed). | cluster:surface-ownership | G |
| #6472 | Plugin mode: per-harness surface ownership | deferred capability | Feature= | P1= | M9= | keep | Prerequisite #3048 delivered by #8045. Body cites `__init__.py:140-155` fan-out, which is now stale. Refresh the body and drop references to the private plugin tracker (wind-down). | cluster:surface-ownership, cluster:plugin-bundles | G |
| #6479 | plugin build bundles fail directory requirements | live defect (remaining decision) | Bug= | P1→P2 | M9= | narrow | Manifest half landed in #7386 (merged 8 Nov). Logo ships (`tool_surface/bundles/assets/logo.png`). Remaining: whether to drop the Claude top-level `bin/` wrapper and `claude_wrapper.py`. That is one decision. | cluster:plugin-bundles | G |
| #6608 | Epic: Event-native core — one canonical event writer (ADR 2… | superseded | Feature= | P1→(leave) | M7= | supersede once #8538 S5 lands | "Services only" rulings (25 Dec): Core writes only through the write-service client, which is the one canonical writer realised by S2b/S5. | cloud-kitty | E |
| #6709 | Decide approval-feedback edge semantics (#6696) | unresolved responsibility | Task= | P3= | M4= | keep | An open maintainer decision. Low urgency. |  | C |
| #6721 | Status actor phase 2: write profile_source and WP-frontmatte | deferred capability | Task= | P2= | M3→M4 | keep | Unblocked: events #263 is closed and PR #267 is merged. Core floor `spec-kitty-events>=12`. `status/models.py:209` says no writer emits `profile_source` yet. Records who acted, so M4. Sibling #6400 is M4. | — | B |
| #6806 | Arbiter override drops `--review-feedback-file` path | unresolved responsibility | Task= | P3= | M4= | keep | A contract decision (`ReviewOverride` has four fixed fields). M4 asks that the review actually performed is recorded, so it stays. |  | C |
| #6816 | router gate fails closed '=incomplete' on duplicate job | live defect | Bug= | P2= | M8= | keep | A false red with no owner for the investigation. |  | F |
| #6835 | docs/api/cli-commands.md stale for 22 commands | already delivered | Task= | P2→— | M11= | close completed | Regenerating with `build_cli_reference` at 0544370f changes one line wrap (L1797) inside the generated envelope. The reference has since been regenerated (09fba177, 8ba0186a, 5a1ef6b5). A parity test guards it. | cluster:docs-refresh | H |
| #6836 | Busy tracked runtime lock refuses with misleading preconditi | live defect | Bug= | P3= | M11= | keep | `RUNTIME_LOCK_PRECONDITION_REFUSED` path unchanged (decision.py:996-1028). Small message fix. | — | H |
| #6851 | Pre-review gate never inspects work that landed on target | live defect | Bug= | P2= | M4→M8 | keep | The reason was made honest (#6792), but the gate still scopes nothing for planning-lane and single_branch shapes. A gate that does not run what it claims. | cluster:pre-review-gate | C |
| #6899 | Ownership cycle comment names a validator that doesn't exist | live defect | Bug→Task | P2→P3 | M12= | keep | `ownership/validation.py:156` still says "validated elsewhere". `core/dependency_graph.detect_cycles` now refuses cycles at finalize (#4890 closed), so the claim is half-true. Either name the actual guard or refuse at load. |  | I |
| #6940 | Glossary on doc-kitty (after #3024) | deferred capability | Task= | P3= | M11= | narrow | Its source `.kittify/glossaries/spec_kitty_core.yaml` was retired by #8579 ("no reader"), and #3024 closes. Re-point to the Contextive output from docs/context, or close: #8579 also retired the glossary pages. | needs-operator, cluster:glossary | H |
| #6941 | Mission and glossary pages as card-grid hubs | deferred capability | Task= | P3= | M11= | keep | Waits on doc-kitty hubs and mission-page export. Upstream refs point at the closing spec-kitty org (#8585): repoint them to open-kitty/doc-kitty. | cluster:docsite | H |
| #6942 | ADR index from doc-kitty | deferred capability | Task= | P2→P3 | M11= | keep | freshen_adr_inventory.py still present. The bot regenerates the era tables (#8586). Waits on doc-kitty gap (a). | cluster:docsite | H |
| #6959 | PR runs cancelled while queued under agent PR load | deferred capability | Task= | P2→P3 | M8= | keep | Runner-queue behaviour during mass agent batches. The cause is operational. |  | F |
| #6989 | Towncrier for changelog fragments; merge queue on main | deferred capability | Task= | P1→P3 | M6= | keep | No `[tool.towncrier]` on main. This is release administration (Operator: operational utility first). P1 is inflated. |  | C |
| #7015 | Docs writers still emit pre-doc-kitty audience/related shape | live defect (residual) | Bug→Task | P2→P3 | M11= | narrow | Writer 1 `frontmatter_backfill.py::derive_related` still emits paths. ADR D-6 "for the migration, then drop", and #8579 retired the one-shot migration: retire the script. Drop the "pin bump": Core pins no pack. | — | H |
| #7113 | Sonar: new-code reliability rating E on main | already delivered | Task= | P2= | M8= | close completed | #7139 (merged) removed the two BLOCKERs at source. SonarCloud main now reports new_reliability_rating=1 (A), which is the issue's own done-bar. |  | F |
| #7120 | WP implemented on target/topic branch cannot reach for_revie | live defect | Bug= | P2= | M3= | narrow | Option 1 landed (#7146). Option 2 may be superseded for default Missions by size-settled `single_branch` (ADR 2026-11-06-3) and #7894 (#7860, planning window). Narrow to explicit `lanes` Missions no lane served, or close. | needs-operator, cluster:evidence-window | B |
| #7121 | consolidate first run with no coord anchor deletes late coor | live defect | Bug= | P2= | M3= | keep | Still present by code read. `phase_teardown.py:587-598` returns when there is no base, and its comment cites #7121. Not P0: needs an unresolvable coordination placement plus a commit in a narrow race window. Fix option needs a ruling. | needs-operator, p0-check, cluster:late-window | B |
| #7152 | Corpus fallback parity loss across live remote observations | live defect | Bug= | P2= | M8= | keep | Operator ruling of 21 Dec: parked until a red run's receipts arrive. Preferred repair: a shared remote-heads snapshot inside the test only. | cluster:corpus | F |
| #7155 | Smells and Tidy-up: code-shape survey (2026-11-03) | deferred capability | Task= | P2= | M12= | narrow | Owned by the Custodian Lab (13 Dec). Narrow to the unresolved HIGH items, per the 21 Dec note. |  | I |
| #7162 | Align WP-scoped subtask advice in help contracts | live defect | Task= | P2= | M11= | keep | Operator-narrowed 21 Dec. mark-status examples at tasks.py:1047-1062 are still unscoped. Also fix the `001-my-feature` example slug (terminology). | — | H |
| #7166 | Clarify tracked-identity reads under a successful explicit G | unresolved responsibility question | Task= | P3= | M3= | keep | Architect ruling (a) of 21 Dec: an explicit Git context is honoured. Remaining work is documenting and pinning that contract at the ownership seam. | — | B |
| #7185 | deploy-pages 600s timeout self-cancels, next deploy 400 | live defect | Bug= | P2→P3 | M8= | close not planned (no recurrence on open-kitty) | Docs publication only; recoverable by a rerun. |  | F |
| #7187 | review-cycle merge driver conflict-marker envelope collides  | live defect | Bug= | P2= | M3→M4 | keep | Ruling (a) of 21 Dec is not implemented: `consolidation/drivers.py:833,1784` still writes `<<<<<<< ours` envelopes. It is the review-cycle artefact (parent #3044, M4). | — | B |
| #7192 | test_concurrent_creates_no_collision: CoordWorktreeUnmat | live defect | Bug= | P2= | M8= | keep | Unattributed concurrent-create failure (tests/core/test_mission_creation_identity.py:131). It may be a product race on the status read path. | cluster:test-isolation | F |
| #7195 | Decide contract-tools routing scope | unresolved responsibility question (ruled) | Task= | P2= | M8→M12 | keep | Operator ruling of 21 Dec: (c) retire the special cone after showing the fallback selects these tests. A deletion is an M12 outcome. |  | F |
| #7197 | move-task unchecked-subtasks refusal drops --owned-checkout  | live defect | Bug= | P3= | M3→M11 | keep | `tasks_transition_core.py::_guard_subtasks` (~l.975) builds `mark_status_recipe` without the owned checkout. This is remedy-text fidelity. | cluster:owned-checkout, label-need | B |
| #7204 | --owned-checkout misses a relocated or renamed lane worktree | live defect | Bug= | P3= | M3= | keep | Pre-existing gap noted at #7143; no later fix in timeline. | cluster:owned-checkout | B |
| #7205 | Narrow reserved lane-worktree directory name at owned-checko | live defect | Task= | P3= | M3= | keep | Over-broad `parse_lane_worktree_dir` match refuses ordinary names; no fix in timeline. | cluster:owned-checkout | B |
| #7213 | doctor workspaces walks ignored dirs before landed check | live defect | Task= | P3= | M13= | keep | `_holds_repository` still runs first (landed_worktrees.py:617, 688). | — | D |
| #7215 | upgrade --json lacks per-worktree outcome | deferred capability | Feature= | P3= | M5= | keep | Machine contract extension. Valid, low urgency. | — | D |
| #7216 | doctor workspaces --prune removes nothing on macOS/Windows | live defect | Feature= | P3→P2 | M10= | keep | The `/proc`-only probe (`process_probe.py`) also makes consolidate's own lane cleanup keep every lane on macOS (comment of 15 Dec). The printed remedy is this command, which also does nothing there. | — | D |
| #7218 | Route worktree list --porcelain parsers through worktree_lis | live defect | Task= | P3= | M12= | keep | Still hand-parsed at `consolidation/workspace.py:407`, `lanes/recovery.py:206` and `migration/mission_state.py:2619`. A child of #5475's worktree half; link it as a sub-issue. | cluster:git-runner | I |
| #7219 | migrate backfill-wp-status from linked worktree repairs root | live defect | Bug= | P3→P2 | M3→M5 | keep | False success: exits 0 `"success"` and leaves the branch's Missions unrepaired. It writes untracked files into another checkout. Bounded and recoverable, so not P0. It is a repair route, so M5 (parent #3347). | p0-check | B |
| #7229 | consolidate --skip-lanes: Mission-side merge fast-forwarded  | live defect | Bug= | P3= | M3= | keep | Follow-up of #7238 (#7209); a tree-diff window still cannot tell the two cases apart. | cluster:evidence-window | B |
| #7241 | doctor workspaces --prune: other users' processes in a workt | live defect | Bug= | P2= | M3= | keep | Ruling (a) of 21 Dec (keep an unproven-idle worktree) is not implemented. `_landed_worktree_doctor.py:181-182` still says "they were skipped". | cluster:prune | B |
| #7256 | Aggregate source fetch aborts after HTTP/2 stream cancel | live defect | Bug= | P2→P3 | M8= | close not planned (single external transient) | A single external transient (5 Nov). No recurrence is recorded. |  | F |
| #7258 | Fixtures pass #6715 gates without modelling a real Mission | deferred capability | Task= | P3= | M8= | keep | Test realism. No product break is shown. |  | F |
| #7259 | SonarCloud informational report fails PR metadata lookup | live defect | Bug= | P2→P3 | M8= | keep | The job is informational (continue-on-error), and the fault is on the external service. | cluster:sonar | F |
| #7269 | Loop-form root walks ignore GIT_CEILING_DIRECTORIES | live defect | Bug= | P3= | M12= | keep | `review/baseline.py:844` (`range(20)`), `core/context_validation.py` and `migration/backfill_ownership.py` still loop. `mission.py` and `install_method.py` no longer match the shape (not confirmed migrated). | cluster:git-runner | I |
| #7276 | Epic: Lane and worktree model hardening | epic | Feature= | P2= | M3= | keep | Slices S1–S11 closed. Open children: #7302, #7329, #7333, #7336, #7838, #8289. | cluster:prune | B |
| #7290 | accept: unreadable status needs a consistent diagnostic cont | live defect | Bug= | P2= | M4→M11 | keep | #7247 merged; the absent-manifest read path remains per the body. It concerns diagnostic output fidelity. |  | C |
| #7301 | consolidate: teardown refusals ending in traceback; union wr | live defect | Bug= | P3= | M3= | keep | Residuals named after #7274. #7688 and #7696 touched retarget, not these rows. | cluster:late-window | B |
| #7302 | destructive_guard: gaps to close before epic #7276 routes ca | live defect | Bug= | P1→P2 | M3= | narrow | Item 3 fixed by #8084. Item 2, the operator's 4.0.0 leg, fixed by #8102 and #8127. Open: item 1 (O1 checks only in the prune) and items 4–8, none a loss. Narrow to those. | cluster:prune | B |
| #7310 | Status read single-door gate + remaining legacy read sites | live defect | Task= | P2→P3 | M12= | narrow | FR-006 was delivered: `tests/architectural/test_status_read_single_door.py` exists. 30 `LEGACY_READ_ALLOWLIST` rows remain. Narrow to the drain. #8538 objective 3 (reads through the Events clients) will reshape these readers. |  | I |
| #7329 | Reworking an approved WP after refresh conflict needs --forc | live defect | Bug= | P2= | M4= | keep | No unforced route, which is M4's "Done when". The #7880/#7927 remedies cover part of it. Re-check against the current stale-lane route. | cluster:review-ownership | C |
| #7333 | context cleanup clears every orphaned context; recovery mess | live defect | Bug= | P3= | M3= | keep | No fix in timeline; child of #7276. | cluster:prune | B |
| #7336 | lane_checkout_containing fails open on a git failure | live defect | Bug= | P2= | M3= | keep | `lanes/lane_checkout.py:410,427` `_inside_git_repository` is still the guard; no fix PR. | — | B |
| #7337 | Decide whether a deferred criterion may yield a clean pass | unresolved responsibility | Feature→Task | P2= | M4= | keep | A decision issue; it says that "fail" and "pending" still dominate. | needs-operator, cluster:acceptance-matrix | C |
| #7344 | consolidate has no --owned-checkout for single_branch on own | deferred capability | Feature= | P2= | M3= | keep | `consolidate.py` has no owned-checkout option at `origin/main`. Fits M3: land with spec-kitty commands alone. | cluster:owned-checkout | B |
| #7345 | agent action review refuses --owned-checkout | deferred capability | Feature= | P2= | M3= | keep | No fix in timeline (#7596 is unrelated review-prompt work). | cluster:owned-checkout | B |
| #7347 | Acceptance matrix accepts hand-written content without warni | live defect | Feature= | P2= | M4= | keep | No provenance marker on rows. Relates to #5025 and #5464. | cluster:acceptance-matrix | C |
| #7353 | Mission closeout after files reach main only lands via archi | live defect | Bug= | P2= | M3= | keep | Ruling (a) of 21 Dec (refuse early landing with a pre-merge check) is not yet built. | — | B |
| #7355 | After mission branch deleted, SINGLE_BRANCH_EVIDENCE_UNREADA | live defect | Bug= | P3= | M3→M11 | keep | Wrong remedy text for finished work: a message fidelity problem. | cluster:evidence-window | B |
| #7357 | consolidate does not stop on non-terminal in-mission issue-m | live defect | Bug= | P2= | M3= | keep | Cause not yet traced (`triage:needs-investigation`); still valid. | — | B |
| #7358 | Sub-epic: Reconciliation gate soundness | epic | Task= | P1= | M3= | keep | Many open children (#5048, #5053, #5282, #7766, #7856, #7889, #7996 and others). | — | B |
| #7359 | Sub-epic: Interrupted-run recovery | epic | Task= | P1= | M3= | keep | Open children include #5371, #5372, #5643, #5748, #5784, #5933, #7800, #7880, #7944. | — | B |
| #7360 | Sub-epic: Landing finalization and outcome honesty | epic | Task= | P1= | M3= | keep | Open children include #3926, #5731, #5750, #5751, #7121, #7301, #7928, #8265. | — | B |
| #7361 | Sub-epic: Entry-point and environment parity | epic | Task= | P1= | M3= | narrow | API leg removed by #8578 (orchestrator-api withdrawn). Open children are only #3074 (merge-driver venv) and #5334 (self-hosting import). Narrow the title and scope. Consider P1→P2. | — | B |
| #7362 | Sub-epic: Forecast/dry-run parity | epic | Task= | P2= | M3= | narrow | All six children are closed. A new rc9 instance (23 Dec): the forecast does not run the stale-lane auto-rebase. File it as a child, or narrow the epic to it. Related #8480. | — | B |
| #7391 | Epic: a capability model for the host/agent surface | umbrella | Feature= | P2= | M9= | keep | M12-flavoured structural epic. M9 is the more specific fit. 4 children, 1 closed. | cluster:capability-model | G |
| #7406 | [S3] Capability descriptor ADR + init reads it | deferred capability | Task= | P2= | M9= | narrow | The starting point `tool_surface/profiles/capability_matrix.py::HarnessCapabilityRecord` is absent on main (Saving Grace). Re-base the ADR on `core/config.py` tables and `tool_surface/bundles`, as the 21 Dec note says. | cluster:capability-model | G |
| #7411 | [S7] Generate ci-router path filters from module registry | deferred capability | Task= | P2→P3 | M8= | keep | The consistency guard already detects drift. Generation removes hand-kept duplication but closes no hole. | cluster:routing | F |
| #7444 | ruamel deviations; document restricted WP-frontmatter profil | deferred capability | Task= | P3= | M12= | keep | `frontmatter.py:43` `FrontmatterManager` is unchanged. A documentation and design spike; the timestamp-overflow case makes frontmatter unreadable, though that needs crafted input. |  | I |
| #7449 | merged_at backfill: re-run path after settled | live defect | Bug= | P2= | M5= | keep | There is still no `migrate backfill-merged-at`. The `surface_resolver` remedy points at a no-op upgrade. Its parent S5 #7408 is closed duplicate, so it needs re-parenting (to #3347). | — | D |
| #7468 | Cross-repository checks pipeline vs pinned inputs | deferred capability | Task= | P2→P3 | M8= | narrow | packs/*.source.yaml and the tracker are gone, and release.yml verifies the service pins. Left: read-service conformance against its pin. Charter coverage belongs to #8410. |  | F |
| #7482 | status: repair-log CLI verb and evidence-flag mapping for t… | superseded | Feature= | P2→(leave) | M7= | supersede once #8538 S5 lands | Events owns persistence and its file layout, and a partial last line is "not yet written" (25 Dec). Repair ownership is Events'. Core's verb, if any, is S5's. | cloud-kitty | E |
| #7488 | nightly: security-scans outage vs real finding | live defect | Task= | P2= | M8= | keep | An outage opens a P0 escalation and so cries wolf. That devalues the red-main signal. |  | F |
| #7489 | Docsite: burn down broken-link allowlist (history bodies) | live defect | Task= | P3= | M11= | keep | site/link-debt.json still has 106 entries. #8579's ruling (links into retired material are pinned at e1ff192f) gives a cheap way to burn down. | cluster:docsite | H |
| #7496 | Widen upgrade-convergence fixtures to legacy states | deferred capability | Task= | P2→P3 | M5→M8 | close not planned (targets below the 3.2.7 floor) | Verification widening (98 of 140 migrations pass vacuously). The "test can fail" outcome is M8's Done-when. Legacy states below the 3.2.7 floor (#5472, #5934) may now be moot: re-scope. | — | D |
| #7523 | Docs refresh: guides/ | live defect | Task= | P2= | M11= | keep | Most reader-facing section. "Spec Kitty 3.2" and `feature` wording remain. Re-baseline the page counts after #8579. | cluster:docs-refresh | H |
| #7524 | Docs refresh: architecture/ | live defect | Task= | P2→P3 | M11= | keep | #8579 retired landscape/context/container pages and visions. The rest is still needed, mainly a maintainer audience. Re-baseline. | cluster:docs-refresh | H |
| #7525 | Docs refresh: development/ | live defect | Task= | P2→P3 | M11= | keep | Lightest section per the 16 Nov squad. `make sync-packs` mentions remain (#8579 deferred cloud-environment-setup.md). | cluster:docs-refresh | H |
| #7526 | Docs refresh: api/ (reference) | live defect | Task= | P2= | M11= | keep | Orchestrator-api item dropped (#8578). The hand-written reference is still 3.2-labelled (environment-variables.md names tracker). | cluster:docs-refresh | H |
| #7527 | Docs refresh: migrations/ | live defect | Task= | P2→P3 | M11= | keep | Historical runbooks. A banner, not a rewrite, is the likely route. Low user exposure. | cluster:docs-refresh | H |
| #7528 | Docs refresh: operations/, configuration/, small sections | live defect | Task= | P2→P3 | M11= | keep | retrospective-learning-loop.md already gone (#8579). The remaining items stand. | cluster:docs-refresh | H |
| #7532 | Close remaining Sonar coverage gaps | deferred capability | Task= | P2→P3 | M8= | narrow | Drop the packs/policy items (per 21 Dec). A Sonar percentage is a proxy; keep only what makes the required diff-cover gate measure truthfully (subprocess CLI coverage). | cluster:sonar | F |
| #7543 | Epic: Core workflow friction from closeout and benchmark run | epic | Task= | P1= | M3= | narrow | 8 of 10 children closed. Open: #7545 (M3) and #7821 (M4). Narrow to a pointer epic, or close and lift #7545 under #5001. | needs-operator | B |
| #7545 | Sub-epic B: The CLI commits its own writes | epic | Task= | P1= | M3= | keep | #7562 and #7567 landed slices 1–5. Open members: #7736, #7750, #7827, #7833, #7863, #7884, #7916, #8282, #8395. | cluster:commits-own-writes | B |
| #7563 | next: WP-advance guard reduces log per WP | live defect | Task= | P3= | M13= | keep | `committed_authority.wp_ending` per WP (committed_authority.py:137) remains. The guard is in the `next` code rebuilt by #8538 S3. | cloud-kitty | D |
| #7587 | [bug] MissionRunCompleted and the retrospective gate are un… | live defect | Bug= | P2= | M7= | keep | Live in current code. S1b (§3.3, the board does not set the position) and S4 (recording outcomes) will replace it. A bug users hit today stays. | cloud-kitty | E |
| #7627 | Mission Status Read API: a batch export verb for static con… | unresolved responsibility | Feature= | P3= | M7= | keep | Real consumer (doc-kitty#345). Under services-only reads it is unclear whether this is a Core verb over the read client or an Events read-service export. | needs-operator | E |
| #7628 | Op records: structured mission_id and wp_id on every mission | deferred capability | Feature= | P2= | M3= | keep | The executor accepts `mission_id`/`wp_id` (`invocation/executor.py:265`). No PR closes it; the 18 Nov ruling says P2, ready. M3 names Op-record placement. | — | B |
| #7629 | Mission metadata: declared not-for-publication field | deferred capability | Feature= | P3= | M11= | keep | Not built. The overview half changes the `mission-status` contract, which is owned by spec-kitty-events (ruling 18 Nov). Split that half there. | home:events (split) | H |
| #7650 | Removed coordination worktree: seam builds PRIMARY writes on | live defect | Bug= | P2= | M3= | keep | #7670 explicitly did not fold item 1. Operator hold until B3/B5 has elapsed. `status:ready`. | cluster:closed-phase | B |
| #7675 | Docsite version stance: track 4.x, working 4.x install | live defect (residual) | Bug= | P1→P2 | M11= | narrow | S1 install route delivered (#7678 closed, PR #8531, #8341). Remains #7679 (114 living-page lines still say "Spec Kitty 3.2", docs/README.md:2) and #7680. Keep as a parent only. | cluster:docsite-version | H |
| #7676 | Docsite IA: separate user and maintainer material; ADR statu | deferred capability | Feature= | P2= | M11= | keep | S1 #7681 and S3 #7683 closed. S2 #7682 and S4 #7684 open. Now also carries the #8402 archive placement (21 Dec ruling). | cluster:docsite | H |
| #7679 | Docsite 4.x stance S2: one version token + off-cycle gate | live defect | Task= | P1→P2 | M11= | keep | 114 non-ADR/non-changelog lines name "Spec Kitty 3.2" on main. Misleading, but the install route now works. Apply M12: keep the gate minimal. | cluster:docsite-version | H |
| #7680 | Docsite 4.x stance S3: pre-release banner with 3.2.x pointer | deferred capability | Feature= | P2= | M11= | keep | Waits on a doc-kitty banner (#372 in the closing spec-kitty org; repoint). | cluster:docsite-version | H |
| #7682 | Docsite IA S2: ordered tutorial learning path | deferred capability | Task= | P2= | M11= | keep | Not done. Directly serves the first-run path. | cluster:docsite | H |
| #7684 | Docsite IA S4: "Use" vs "Build" areas, search weighting | deferred capability | Feature= | P2→P3 | M11= | keep | Needs doc-kitty upstream support first. #8579 already cut much history, which lowers the urgency. | cluster:docsite | H |
| #7686 | mission create: MissionCreated failure under coord leaves ma | live defect | Bug= | P3= | M3= | keep | Deferred by operator; contract pinned by #7674. | cluster:create-rollback | B |
| #7687 | [test] Pin the "keep" side of the coord hook-abort create ro | live defect (verification gap) | Task= | P3= | M3= | keep | Pins a real guarantee: pre-existing user files survive a rollback. Not a coverage-only test (DIRECTIVE_056). | cluster:create-rollback | B |
| #7698 | Support reftable repositories in the run-scoped git read cac | deferred capability | Task= | P3= | M3→M13 | keep | Correctness holds today: the reftable bypass is correct, just uncached. This is a performance cache, so M13. | — | B |
| #7699 | One owner for "what is origin's default branch?" | live defect | Task= | P3= | M3→M12 | keep | Two answers on main: `git/protection_policy.py:435` and `core/stale_detection.py:91`. A single-authority liability (M12). | — | B |
| #7717 | Route consolidation raw git calls through kernel.git | live defect | Task= | P3= | M12= | keep | `consolidation/meta_write.py:116/217/266/272` still call `subprocess.run`. The skip-worktree decoders are still duplicated (`preflight_skip_worktree.py:48`, `landed_worktrees.py:586`). | cluster:git-runner | I |
| #7728 | rc8_stamp_globalize_commands writes tracked ledger | live defect | Bug= | P2= | M5= | keep | `m_4_0_0rc8_stamp_globalize_commands.py` still declares no `clone_local_effect`, so pulled clones still auto-commit a ledger row. | cluster:clone-local | D |
| #7730 | Status writes on minted single_branch: fetch missing Mission | deferred capability | Feature= | P3= | M3= | keep | Clone arrangements are part of M3's "Done when"; `status:ready`. | — | B |
| #7731 | [doctor] Flag managed files left at old user-global root | already delivered | Task= | P3= | M9= | close completed | Delivered as #7723 by PR #7763 (20 Nov). `runtime/doctor.py::find_old_root_leftovers` lists proven Spec Kitty files under the home mirror of any moved agent root, read-only. | dup-of-#7723 | G |
| #7732 | Derive implementer identities in reducer order | live defect | Task= | P3= | M4= | keep | Latent, only with clock skew. | cluster:independence | C |
| #7735 | mission close --discard --force stops at first lane with uni | live defect | Bug= | P2= | M3= | keep | Loud partial teardown; no fix in timeline. | cluster:discard, label-need | B |
| #7736 | mission close --discard leaves untracked retrospective/statu | live defect | Bug= | P2= | M3= | keep | Child of #7545; no fix in timeline. | cluster:discard, cluster:commits-own-writes, label-need | B |
| #7745 | Issue-matrix refusal omits "Missing rows" in round one | live defect | Bug= | P3= | M4→M11 | keep | A message completeness defect. Companion of #5011. | cluster:issue-matrix | C |
| #7749 | consolidate: lane guard + closed world block mid-Mission mai | deferred capability | Feature= | P2= | M3= | keep | Must not reopen the #7766 hole. Related to #7891 and #7951. | cluster:evidence-window, label-need | B |
| #7750 | safe-commit cannot conclude an in-progress git merge in a la | live defect | Bug= | P2= | M3= | keep | No fix in timeline. Related #7910 and #8423. | cluster:commits-own-writes, label-need | B |
| #7751 | agent action implement prints target: <checkout branch> not  | live defect | Bug= | P3= | M3→M11 | keep | Re-confirmed 2 Dec on 7d468013. Output fidelity (parent #2720 is M11). | cluster:root-checkout, label-need | B |
| #7752 | `spec-kitty review` fails lane check on an operator-canceled | live defect | Bug= | P2= | M4= | keep | No canceled/acceptable-ending handling found in `review/_lane_gate.py`. |  | C |
| #7758 | doctor --fix: opt-in removal of byte-proven ~/.claude copies | deferred capability | Feature= | P3= | M9= | keep | Report-only by ruling (20 Nov). Opt-in removal not built. | — | G |
| #7761 | doctor tool-surfaces: kept-skill check ~0.65 s; skip reasons | live defect (minor) | Task= | P3= | M9= | keep | Accepted residual of #7763. The human renderer still omits `skipped_reasons`; the repro JSON shows them only in `--json`. | cluster:tool-surface-honesty | G |
| #7766 | consolidate --dependency-ref can launder non-Mission content | live defect | Bug= | P1= | M3= | keep | Operator downgraded P0→P1 on 20 Nov; the attack is refused by `check_lane`. The first-parent gap stays. | label-need | B |
| #7782 | Pulled clones not told about pending clone-local migrations | deferred capability | Feature= | P2= | M5= | keep | The compat planner and doctor still never read `.kittify/migrations/clone-local.jsonl`. | cluster:clone-local | D |
| #7785 | CI gate selection: derive fan-out from import graph | live defect | Task= | P2= | M8= | keep | Real routing holes (changes to `upgrade` dependencies select nothing). Refresh the table: the src/charter row is gone. | cluster:routing | F |
| #7787 | doctor tool-surfaces --fix creates untracked dist/ | live defect | Bug= | P3= | M9= | keep | Reproduced on 0544370f (`?? dist/`, `dist/spec-kitty-plugins`). #8244 was closed as its duplicate (19 Dec). A write the operator did not ask for, inside the project. | cluster:plugin-bundles, cluster:tool-surface-honesty | G |
| #7798 | Descoped Mission's code_review criteria never auto-derive | live defect | Bug= | P2= | M4= | keep | The `all(... approved/done)` precondition is as reported. | cluster:acceptance-matrix | C |
| #7800 | Stale-lane refusal names sibling already on pre-run Mission  | live defect | Bug= | P3= | M3= | keep | `find_sibling_lanes` has no pre-run exclusion (22 Nov triage). | — | B |
| #7805 | Test-economy follow-ups from #7779/#7780/#7781 | deferred capability | Task= | P3= | M8= | keep | Includes one weak-oracle fix (test_reducer_lock_routing.py:46). The rest is economy. |  | F |
| #7811 | SonarCloud per-PR report shows 0.0% new-code coverage | live defect | Bug= | P2→P3 | M8= | keep | The reported-not-required report misstates coverage. diff-cover is the enforcing gate. | cluster:sonar | F |
| #7812 | Remove 15 s wall-clock assertion from AST scan test | live defect | Bug= | P3= | M8= | keep | Still at test_status_module_boundary.py:352. A flaky wall-clock budget on a deterministic gate. | cluster:timing-budgets | F |
| #7819 | per_pr_home_violations misses -k/--ignore= narrowing | live defect | Bug= | P3= | M8= | keep | Latent gap; not triggered today. | cluster:routing | F |
| #7820 | Editing a ci-module-registry.yml row selects no shard | live defect | Bug= | P2= | M8= | keep | Verified: `select_modules(['.github/ci-module-registry.yml'])` returns frozenset() at main. | cluster:routing | F |
| #7821 | No transition to withdraw a WP from review | deferred capability | Feature= | P3= | M4→M7 | move (home:open-packs) | S1 (#8565, merged) runs the work-package edges a recorded lifecycle declares. A "withdraw" edge belongs in the authored lifecycle (Open Packs software-dev), not in Core's fixed machine (Crossroads: do not extend it). | cloud-kitty, home:open-packs, needs-operator | C |
| #7823 | Remove test-only keyword seams from tracking_branch.py | live defect | Task= | P3= | M12= | keep | `remote_resolver`, `start_ref` and `local_head` are still parameters (`kernel/git/tracking_branch.py:58,89,90`). | cluster:git-runner | I |
| #7824 | Issue-matrix closing-keyword negation list | live defect | Bug= | P2→P3 | M4= | keep | Over-matching can over-block approval but fails loud. | cluster:issue-matrix | C |
| #7825 | Campsite: unify duplicated `#\d+` handle check | live defect | Task= | P3= | M4→M12 | keep | Duplicate logic (a maintainability concern). | cluster:issue-matrix | C |
| #7826 | Issue-matrix color filter fail-safe gaps | live defect | Bug= | P3= | M4= | keep | Fails safe (over-detects). | cluster:issue-matrix | C |
| #7827 | Where should a default Mission's lifecycle events live befor | live defect (verification gap) | Task= | P3= | M3= | keep | Narrowed 21 Dec to a test of a real guarantee: lifecycle events survive settlement and its undo. | cluster:commits-own-writes | B |
| #7830 | mission create --start-branch: rejected scaffold commit dele | live defect | Bug= | P1= | M3= | keep | Leaves a scaffold targeting a deleted branch, which the probe reports as found. No fix in timeline (#7828 is closed, a separate issue). | cluster:create-rollback | B |
| #7831 | Analysis-report freshness hashes raw CRLF bytes | live defect | Bug= | P2= | M10= | narrow | The charter is retired as an input (`analysis_report.py:248` `_RETIRED_INPUTS`). spec.md and plan.md are still raw-hashed (`_sha256_file`, :147). Retitle without "charter". | cluster:encoding | D |
| #7833 | Mission commands leave the files they write uncommitted (res | live defect | Bug= | P1= | M3= | keep | Cases still open; new case 30 Nov (a deleted WP prompt left unstaged after a success report). | cluster:commits-own-writes | B |
| #7838 | doctor workspaces: prove released lane rewritten by a later  | live defect | Bug= | P2= | M3= | keep | Residual 1 recurred on rc9 (26 Dec) and has a second trigger (5 Dec). | cluster:prune | B |
| #7843 | migrate ledger labels notice-only migration "recorded elsewh | live defect | Bug= | P3= | M5= | keep | Read-surface mislabel; selection is correct. | cluster:clone-local | D |
| #7844 | ref-advance obstruction check is case-sensitive | live defect | Bug= | P2= | M10= | keep | `GitPath.overlaps` comparison is unchanged. Can silently overwrite an ignored local file on macOS or Windows case collisions. Edge case, so P2. | — | D |
| #7845 | Install Spec Kitty with Nix flakes | deferred capability | Feature= | P3= | M6= | keep | PR #7472 was closed unmerged, and its flake read `packs/built-in.source.yaml`, which is gone. It needs a fresh contribution. |  | C |
| #7851 | Codex home exclusion: de-duplicate rc8/rc9 notices | live defect | Task= | P3= | M5= | keep | Already narrowed to N5 (Operator-confirmed 21 Dec). | cluster:clone-local | D |
| #7856 | Approved commits inside a canceled WP's review window attrib | live defect | Bug= | P2= | M3= | keep | Architect ruling (c) of 21 Dec is not yet built. A loud refusal, no loss. | cluster:evidence-window | B |
| #7858 | Codex home exclusion: newline in path splits rule | redundant | Bug= | P3= | M5= | close not planned | Counterflow ruling (9 Dec): "DEFER … Accept this proportionate limitation unless a real report appears." That reads as accepted limitation. No real report since. | needs-operator | D |
| #7859 | Codex home exclusion: failure doesn't name negation cause | live defect | Bug= | P3= | M5= | keep | Message improvement for an endless-retry case. Cheap. | cluster:clone-local | D |
| #7863 | archive create appends record and leaves it uncommitted | live defect | Bug= | P2= | M3= | keep | No fix in timeline; child of #7545. | cluster:commits-own-writes | B |
| #7864 | move-task --note refuses on coord Mission targeting protecte | live defect | Bug= | P2= | M3= | keep | Second trigger: review prints an approve command with `--note`. No fix PR. | — | B |
| #7866 | No standalone command records `--attest-canceled-superseded` | deferred capability | Feature= | P3= | M4= | keep | A gap in M4's "unforced route for every legitimate case". |  | C |
| #7877 | move-task --to done asks --done-override-reason for planning | live defect | Bug= | P3= | M3= | keep | Found during #7894; not folded there. | — | B |
| #7880 | Dependent stale lane: dependency self-heal conflicts before  | live defect | Bug= | P2→P3 | M3= | keep | #8438 (merged 22 Dec, #8392) made the manual resolution land and be reviewed. The rc9 recurrence predates it. What remains is usability: an extra manual merge. | — | B |
| #7883 | Pre-review scope-source label depends on how the run ended | live defect | Bug= | P1= | M4→M8 | keep | A real regression downgrades to a `SOURCE_MISMATCH` warning, so the gate does not report what it claims. | cluster:pre-review-gate | C |
| #7884 | spec-commit refuses adversarial-squad records under squads/ | live defect | Bug= | P2= | M3= | supersede by #8282 | Same class as #8282 (unclassified Mission files). | cluster:commits-own-writes | B |
| #7885 | accept --mode auto picks pr for lanes_with_coord; misreports | live defect | Bug= | P3= | M3= | keep | Already narrowed 21 Dec. Remaining: `choose_mode` records `pr`, and lane_cleanup gives the wrong "gone" reason. | — | B |
| #7888 | Porcelain git reads misparse with log.showSignature | live defect | Bug= | P2= | M3= | keep | `kernel/git/listing.py:76` guards listings only; other porcelain readers are not covered. Counterflow: set the config once in the runner. | — | B |
| #7889 | single_branch with minted Mission branch skips RESOLUTION_ME | live defect | Bug= | P2= | M3= | keep | The residual from the #7886 landing pass; no fix since. | cluster:evidence-window | B |
| #7890 | Evidence window: no operator act to restart a WP's window | deferred capability | Feature= | P2= | M3= | keep | Counterflow REFINE: fix why the window becomes uncomputable. | cluster:evidence-window | B |
| #7891 | Planning-lane reconciliation: target merge blocks owned path | deferred capability | Feature= | P3= | M3= | keep | A follow-up of #7894 that is still valid. | cluster:evidence-window | B |
| #7892 | No CLI records mission_base_sha after create | deferred capability | Feature= | P3= | M3→M5 | keep | Affects only Missions created on rc8 or earlier, i.e. a historical-state support route (M5). Counterflow: DEFER / document the envelope. | cluster:evidence-window | B |
| #7893 | #7560 pre-Mission exemption trusts any recorded mission_base | live defect | Bug= | P2= | M3= | keep | Unreviewed content could land, but only through a hand edit of `meta.json`. Sophistication-gated, so not P0. | p0-check, cluster:evidence-window | B |
| #7903 | No closeout path for a mission whose slices landed via per-s | deferred capability | Feature= | P2= | M3= | keep | Operator ruling of 10 Dec supports incremental landing in principle. May fold into #8538 S4 (consolidation/acceptance); not identified as Cloud Kitty work. | — | B |
| #7905 | retrospect create reads/writes root checkout for unlanded co | live defect | Bug= | P1= | M3= | keep | The Operator chose P1 over P0 on 21 Dec. Same root as #7972/#7974 (#1619). | cluster:root-checkout | B |
| #7907 | Committed state embeds machine-specific values | live defect | Bug= | P1= | M3→M5 | narrow | The `feedback_path` leg was delivered by #8248 (merged). Narrow to `node_id` and git-email actor, as already proposed 21 Dec. `node_id` is project identity (parent #5484 is M5). | — | B |
| #7909 | mission create switches to kitty/mission branch from non-pri | live defect | Bug= | P1= | M3= | keep | Operator raised it to P1 (21 Dec). The root-checkout ownership ruling is not yet implemented. | cluster:root-checkout | B |
| #7910 | safe-commit with malformed path list left unrequested merge  | live defect | Bug= | P3= | M3= | keep | `triage:needs-investigation`; no fix. | cluster:commits-own-writes | B |
| #7912 | implement re-claim refused as "already claimed for review" a | live defect | Bug= | P3= | M3= | close not planned (unreproduced transient) | `triage:repro-needed`; transient. | — | B |
| #7916 | Parallel implement claims: output reports another WP's in-fl | live defect | Bug= | P3= | M3= | keep | Child of #7545; no fix. | cluster:commits-own-writes | B |
| #7917 | finalize-tasks / record-analysis JSON list .worktrees/<m>-co | live defect | Bug= | P3= | M3→M11 | keep | Output fidelity; no fix. | cluster:finalize | B |
| #7918 | finalize-tasks re-run commits with original subject "Add tas | live defect | Bug= | P3= | M3→M11 | keep | A cosmetic history message. | cluster:finalize | B |
| #7919 | finalize-tasks settlement switches primary checkout without  | live defect | Bug= | P2= | M3= | keep | Still present: `lanes/topology_settlement.py:454-467`. The root-checkout ruling of 21 Dec applies. | cluster:root-checkout | B |
| #7928 | Two landed Missions carry the same mission_number (263) | live defect | Bug= | P3= | M3= | keep | Cause confirmed 22 Dec: consolidating into a branch behind main. Display-only. | — | B |
| #7933 | auto-rebase: make mission_slug required | live defect | Task= | P3= | M12= | keep | `lanes/auto_rebase.py:1299` still has `mission_slug: str \/None = None`. Dead in production, reachable by a future caller. |  | I |
| #7935 | Late-window proof judges only the status event log per windo | live defect | Task= | P2= | M3= | close not planned (record-only; residual documented in code) | A #7300 residual, documented in the `unproven_coord_window_base` docstring on main. | cluster:late-window | B |
| #7937 | recapture: timed-out shard still fills 3-run window | live defect | Bug= | P3= | M8= | keep | Only shard-weight staleness. | cluster:shard-timings | F |
| #7943 | Migration-actor cancellation inferred as operator provenance | live defect | Bug= | P2= | M4= | keep | `status/reducer.py::_cancellation_reason_source` has no migration-actor check on main. |  | C |
| #7944 | consolidate #7300 residuals: planning-only coverage; crash a | live defect | Task= | P2= | M3= | narrow | Item 1 (resume base) was fixed in #7932. Narrow to the #7959 crash-after-PASS residual, plus item 2 (a real-CLI planning-only run) only if it would catch a false refusal. | cluster:late-window | B |
| #7946 | Strict shard-timings check fails on duration drift alone | deferred capability | Task= | P2= | M8→M12 | keep | A sizing budget, not correctness (narrowed 23 Dec). Same class as the git-spawn ceiling retired 24 Dec. | cluster:ratchet-retirement | F |
| #7950 | finalize-tasks: missed owned_files overlaps collapse WPs, op | live defect | Bug= | P2= | M3= | keep | No fix in timeline. | cluster:finalize | B |
| #7951 | consolidate: content on mission branch outside any WP cannot | live defect | Bug= | P2= | M3= | keep | Counterflow: clarify guidance and name the WP route. Related #7749 and #8282. | cluster:evidence-window | B |
| #7952 | Reopening an approved WP refuses "Agent mismatch" | live defect | Bug= | P2= | M4= | keep | Re-measured on 7 Dec (538f41cfc). There is no unforced reopen route for the implementer or orchestrator. | cluster:review-ownership | C |
| #7953 | consolidation: integrate the Mission branch at a pinned SHA, | deferred capability | Task= | P2= | M3= | keep | `integrate_mission_into_target` still merges by name. #7949 only made the proof sound. | — | B |
| #7957 | No supported way to add a work package after finalize-tasks | deferred capability | Feature= | P3= | M7→M3 | keep | Mission re-scoping is a landing journey (M3). It deadlocks in #8588. Counterflow deferral (9 Dec) stands. | cluster:planning-refresh | E |
| #7958 | Acceptance matrix has no NFR or SC rows | redundant | Bug= | P2→— | M1→M4 | supersede by #4232 | #4243 was already closed as a duplicate of #4232 for the same report. Rows now follow declared `gated` kinds (#8389, closed). What is left (`reported` SC kinds have no verdict) is carried into the narrowed #4232. | dup-of-#4232 | C |
| #7960 | test_commit_router.py reload leaks stale exception class | live defect | Bug= | P3= | M8= | keep | importlib.reload still at tests/coordination/test_commit_router.py:551. | cluster:test-isolation | F |
| #7965 | Review prompt prints the implementer profile as resolved ide | live defect | Bug= | P2= | M4= | keep | A reviewer loads the wrong governance lens from the prompt. The event log is correct. | cluster:independence | C |
| #7968 | Decisions emit overloads step_id with slot_key; repair expe… | superseded | Task= | P2→(leave) | M7= | supersede once #8581 (S1b) lands | #8581 WP15 rewrites the DecisionPoint writers and rebuilds the index from the history route (`decisions/index_fold.py`). | cloud-kitty | E |
| #7970 | finalize-tasks accepts code WP owning only .kittify/ files | live defect | Bug= | P2= | M3= | keep | A dead end: the WP can never enter review. Counterflow: one shared exclusion list. | cluster:finalize | B |
| #7972 | next reports a missing template when the mission is absent f | live defect | Bug= | P2= | M3= | keep | `runtime/next/_internal_runtime/schema.py:376` message still present. Consolidated under #1619 (#7980 closed). | cluster:root-checkout | B |
| #7974 | Planning-artifact claim can use another mission's branch in  | live defect | Bug= | P2= | M3= | keep | The root-checkout ruling of 21 Dec decides it; not yet built. | cluster:root-checkout | B |
| #7983 | Nightly pytest steps lose xunit on step timeout kill | live defect | Task= | P3= | M8= | keep | Reds reach the escalation without naming the tests. #7981 fixed only the integration-next shards. |  | F |
| #7986 | implement claims a WP while analysis verdict is `blocked` | live defect | Bug= | P2= | M4= | keep | Confirmed: no reader of `VERDICT_BLOCKED` outside `analysis_report.py`. It needs a decision (refuse, or document the verdict as advisory). | cluster:analysis-verdict, needs-operator | C |
| #7988 | map-requirements rewrites only WP frontmatter; wps.yaml/task | live defect | Bug= | P2= | M3= | keep | Both commands report success while two maps disagree. #8026 (non-atomic batch) folded in. | cluster:finalize | B |
| #7991 | doctor workspaces: archived Mission's coord worktree misrepo | live defect | Bug= | P3= | M3→M11 | keep | Doctor never names `archive reclaim`. A remedy-text gap. | cluster:prune | B |
| #7992 | pre-ledger plugin staging reported missing; --fix no restage | live defect | Bug= | P2= | M9= | keep | Confirmed 15 Dec on 0f655dced: `--fix` now exits 1, so it no longer claims false success. Still does not restage or name the preserved members. Not P0. | cluster:plugin-bundles, cluster:tool-surface-honesty | G |
| #7996 | Rejection from in_progress counted as a rewind; consolidate  | live defect | Bug= | P2= | M4= | keep | `_REWORK_FROM_LANES` keys on `from_lane`. A silent mismatch that surfaces only at consolidate, which refuses (loud, and no data loss). | cluster:review-ownership | C |
| #8010 | doctor workspaces --prune can remove a canceled dependency l | live defect | Bug= | P2= | M3= | keep | Speculative, no repro, but the shared-rule direction is clear. Loud downstream refusal, no silent loss. | cluster:prune | B |
| #8056 | R-7: judge other-Mission changes against scope at approval | live defect | Bug= | P1= | M4= | keep | Operator ruled 10 Dec to track the gap. An unreviewed change can land by editing the declaration. |  | C |
| #8060 | Retire or justify advisory consolidate git-spawn budget job | already delivered | Task= | P3= | M8= | close completed | Retired in the #8497 landing (merged 24 Dec) under the operator ruling of 24 Dec. `ADVISORY_JOB_NAMES = frozenset()` at router_gate.py:62; the record is in tests/architectural/data/removed_tests.json. |  | F |
| #8087 | Point AGENTS.md at DIRECTIVE_056 once core pins open-packs | superseded | Task= | P3→— | M1= | close not planned | Core pins no pack (Saving Grace, ADR-0007). `packs/built-in.source.yaml` is absent on main. AGENTS.md:40 already names DIRECTIVE_056 and keeps the text as a copy by design. |  | C |
| #8123 | Upgrade on lanes Mission can deadlock across schema bump | live defect | Bug= | P2= | M5= | keep | Operator ruled (b), lane refresh after upgrade, on 21 Dec. Due before the next schema-bumping release. | — | D |
| #8124 | Upgrade on single_branch Mission refused during planning | unresolved responsibility question | Feature= | P2= | M5= | keep | `triage:needs-decision`. No ruling yet. | needs-operator | D |
| #8125 | Decide whether upgrade needs a detached-HEAD override | unresolved responsibility question | Feature= | P2→P3 | M5= | keep | `triage:needs-decision`. No demand evidenced. | needs-operator | D |
| #8135 | `tests (events consumers)` not selected on src changes | live defect | Bug= | P1= | M8= | keep | Verified: ci-router.yml:1717 gates the job on `reducer_lock` only. main went red via #8111. | cluster:routing | F |
| #8144 | acceptance-jvm: Gradle dependency locking vs caching | live defect | Task= | P2= | M8= | keep | Maven Central 429s red the acceptance-bdd nightly with no test run. #8488 (acceptance-bdd red) is open. |  | F |
| #8151 | Shard-timings recapture: spurious failures every night | live defect | Bug= | P3= | M8= | keep | Verified: ci-shard-recapture.yml has no `fetch-depth`. | cluster:shard-timings | F |
| #8153 | mission close --discard on default topology leaves no visibl | live defect | Bug= | P2= | M3= | keep | Not yet reproduced; follow-up of #8147. | cluster:discard, label-need | B |
| #8154 | Issue-matrix verdict lists omit not-applicable (skill, docto | live defect | Bug= | P3= | M4= | keep | Still present at `assets/skills/spec-kitty-implement-review/SKILL.md:545` and `status/doctor.py:619`. The body's `src/charter/...` path is stale. | cluster:issue-matrix | C |
| #8173 | move-task uncommitted-files remedy commits to root checkout' | live defect | Bug= | (none)→P2 | M3= | keep | The 13 Dec triage said P2 but no priority label is applied. The #5744 ruling decides the route. | cluster:closed-phase | B |
| #8174 | Commit-signing refusal reported as a merge conflict | live defect | Bug= | P3= | M3→M11 | keep | #8170 merged, so the defect is reachable. A wrong label, nothing lost. | — | B |
| #8177 | Decide who holds lane-transition legality: Core and Events… | superseded (question answered) | Task= | P3= | M7= | supersede once #8538 S1b lands | Answered 25 Dec: "Events is a simple ledger … Core decides". Events 13 removes `validate_transition`, and S1b drops Core's wire check. The duplicate value types go with the S1b/S2b rebuild. | cloud-kitty | E |
| #8179 | Reconcile ADR 2026-08-02-1 and kernel wheel manifest | already delivered | Task= | P3= | M12= | close completed | The ADR is retired to Git history (`docs/adr/RETIRED.md` row, #8579). `src/kernel/pyproject.toml` is gone (#8195). `src/charter` and `src/doctrine` are absent. The packaging-safety test no longer checks doctrine paths. |  | I |
| #8186 | Status writes after consolidation closed cannot record on in | live defect | Bug= | P2= | M3= | keep | A usability gap after #8162; clean refusals. | cluster:closed-phase | B |
| #8192 | doctor cutover reports 3.2.7-born lanes Mission not cut over | live defect | Bug= | P2= | M5= | keep | Count-parity check unchanged (`backfill_runtime_state.py`). The exemption covers only the CI guard (`cutover_guard.py:112`). | — | D |
| #8199 | Ledger records provision_kitty_env success, never provisione | unresolved responsibility question | Bug= | P3= | M5= | keep | Decision: is the repo-tier `.kitty.env` still wanted? The module is still referenced (`_env_file_doctor.py:42`). | needs-operator | D |
| #8200 | .pre-migration.bak files have no reader/cleanup | already delivered | Task= | P3= | M5= | close completed | The issue's own option 1 is delivered: `docs/migrations/upgrade-floor.md:155-164` (#8172) names the files and says they may be deleted. No affected project is known. | needs-operator | D |
| #8201 | Below 3.2.7 floor, report-only commands refused | live defect | Bug= | P3= | M5= | narrow | `charter lint` and `glossary list` are gone, and `charter context` is now a thin provider read. Narrow to read-only commands still refused (`agent tasks status`, dispatch) and the "healthy" session-start signal (comments 18 and 26 Dec). | — | D |
| #8204 | CI router: shared-harness-only diffs select no shard | live defect | Bug= | P1= | M8= | keep | Verified: select_modules returns frozenset() for tests/conftest.py and tests/_support/*. | cluster:routing | F |
| #8233 | No command repairs conflicting migration seed rows on a coor | live defect | Bug= | P2= | M3= | keep | Follow-up of #8221; `doctor mission-state --fix` is root-checkout only. | cluster:backfill | B |
| #8234 | Backfill seed rows can still differ between clones (seed tim | live defect | Bug= | P3= | M3= | keep | Residual of #8221. | cluster:backfill | B |
| #8238 | consolidate: landing target vs lanes.json target not checked | live defect | Bug= | P2= | M3= | keep | `needs-investigation`; reachable only through a legacy or hand-edited `meta.json`. Its mention of an orchestrator-api leg is obsolete (#8578). | — | B |
| #8242 | upgrade on closed stdin prints "cancelled", exits 0 | live defect | Bug= | P3→P2 | M5= | keep | `safe_confirm` folds EOF into a decline and exits 0 (`upgrade.py:931-935`). Automation reads that as success (false-success class, bounded). | — | D |
| #8255 | Project identification when .kittify/ has no metadata.yaml | unresolved responsibility question | Bug= | P2= | M5= | keep | The core M5 decision on four project states. It absorbs #3652. | cluster:home-identity, needs-operator | D |
| #8265 | Route BookkeepingTransaction and action-context through clos | live defect | Bug= | P2= | M3= | keep | Confirmed unchanged 21 Dec (`transaction.py:1031-1044`). Option A follow-up of #8266. | cluster:closed-phase | B |
| #8281 | spec template em dash vs validate-encoding (_SC_TRAILER) | live defect | Bug= | P3= | M11= | keep | Narrowed 21 Dec. `_SC_TRAILER` still matches only `—` (requirement_mapping/text.py:55). #8389 (suggested fold target) is closed, so it stands alone. | — | H |
| #8282 | spec-commit refuses mission-local files after settling to la | live defect | Bug= | P2= | M3= | keep | Confirmed on both refs: `commit_router.py:1067` vs the PATH_UNROUTABLE arm. | cluster:commits-own-writes | B |
| #8289 | PROCESS_IN_WORKTREE remedy can't clean non-primary-target la | live defect | Bug= | P2= | M3= | keep | Confirmed 21 Dec (`lane_cleanup.py:80,557`). The remedy prunes unrelated worktrees. | cluster:prune | B |
| #8326 | v4.0.0rc9: tag moved; SHA256SUMS paths; verify instructions | live defect | Task= | P2= | M6= | keep | `release.yml:396` still writes `sha256sum dist/*` (prefixed paths). Tag immutability is already `triage:needs-decision`. | needs-operator | C |
| #8356 | profile-invocation complete --evidence records caller's path | live defect | Bug= | P2= | M3= | keep | Ruling (c) of 21 Dec (record the repository-relative path) is not yet built. | — | B |
| #8357 | Reconcile review-independence material with 13 Dec ruling | live defect | Task= | P2= | M4= | keep | #8503 added "self-declared, not independently verified" wording. Triage on 21 Dec found charter.md:670 and AGENTS.md:68 unreconciled. Re-check them after #8503. | cluster:independence | C |
| #8358 | Assess actor-identity comparison behind REVIEW_NOT_INDEPENDE | unresolved responsibility | Task= | P3= | M4= | keep | The Operator ruled on 21 Dec that the rule change belongs here, with #8387 (P2) as its acceptance case. P3 plus `status:deferred` is lower than its live symptom. | needs-operator, cluster:independence | C |
| #8361 | RC9: next cannot run in a lanes_with_coord Mission | live defect | Task= | P2= | M3= | keep | Ruling (c) of 21 Dec (the Op record stays local on a protected target) is not yet built. A real operator dead end. | — | B |
| #8367 | RC9: retargeted consolidate leaves stale merged_commit backf | live defect | Bug= | P2= | M3= | keep | Already narrowed to item 1; live (`migrate_cmd.py:661-663`). | cluster:backfill | B |
| #8375 | Retire the documentation gap analyser from Core (doc_analysi | live defect | Bug= | P3= | M11= | keep | Operator ruling 21 Dec: delete. Still present: src/specify_cli/doc_analysis (4 files), wired in mission_setup_plan.py:1088-1158. Stale advice at AGENTS.md:804 and in CLAUDE.md. Overlaps #8538's retirement of the documentation special case. | cloud-kitty (overlap) | H |
| #8379 | Execute the work-package lifecycle a Mission Type's definit… | redundant | Feature= | P3= | M7= | supersede by #8538 (now) | #8538 is the commissioned undertaking for exactly this, and S1 (#8565) already executes recorded lifecycles. The reopen condition (R-1, D8) is met. | cloud-kitty, dup-of-#8538 | E |
| #8380 | Render the anti-patterns in force in review prompts, from t… | deferred capability | Feature= | P3= | M7= | keep (deferred) | Waits for Charter effective context (charter#768, unverified). It fits M7 loosely; no milestone holds post-4.0 governance-consumption increments. | needs-operator | E |
| #8382 | Dependency guard bypassed via blocked | live defect | Bug= | P2= | M4= | keep | Reproduced on rc9. S1 (#8565) now makes moves follow recorded edges and guards for Missions with a lifecycle. Legacy Missions keep the fixed machine. Check whether S1b covers it. | cloud-kitty | C |
| #8387 | No unforced takeover of in_review when implementer has no pr | live defect | Bug= | P2= | M4= | keep | It is the acceptance case for #8358 (Operator, 21 Dec). | cluster:independence | C |
| #8388 | --mission commands refuse a mission only its branch carries | live defect | Bug= | P2= | M3= | keep | Confirmed: `mission_resolver.py:239-256` never consults `branch_only_mission_metas`. A clone arrangement (M3). | — | B |
| #8390 | Research: environment-induced compensation in Core | unresolved responsibility question | Task= | P3= | M12= | keep | The Operator still has to decide (triage 21 Dec): investigate here as deferred research, or close as input to Wayfinder (#124). | needs-operator, home:wayfinder? | I |
| #8395 | backfill-merge-commit leaves meta.json uncommitted; spec-com | live defect | Bug= | P2= | M3= | keep | Confirmed; the workaround was a plain git commit with owner approval. | cluster:backfill, cluster:commits-own-writes | B |
| #8397 | Stepped 3.2.5→3.2.7→rc9 upgrade: four defects | live defect | Bug= | P1→P2 | M5= | narrow | Fixed in 4.x: item 1 (actor-shape tolerance, `backfill_runtime_state.py`), item 2 (`autocommit.py:63`) and item 3 (sentinel filter, `projection.py:199`). Item 4 is retired with #8393. The residue is only in released 3.2.7. Narrow to floor-hop guide warnings. | cluster:floor-hop, needs-operator | D |
| #8399 | Retire hand-synced counts, stale-entry failures, ratchets | deferred capability (umbrella) | Task= | P2= | M8→M12 | keep | The M12 description names #8399 as its grounds. Operator rulings of 21 Dec: purpose before proxy overrides Standing Order #5. | cluster:ratchet-retirement | F |
| #8402 | Docs site: decide what historical content to prune or archiv | already delivered | Task= | P2→— | M11= | close completed | Decided 21 Dec (option a). Deletion executed by #8579 (reports/archive/convergence/closed plans and 62 ADRs retired). Placement belongs to #7676, ADR hygiene to #8407. | cluster:docsite | H |
| #8407 | ADR status hygiene: superseded ADRs still read Accepted | live defect | Task= | P3= | M11= | narrow | #8579 retired 62 ADRs (docs/adr/RETIRED.md) and #7683 marked the #6164 ones. 186 ADRs remain (145 Accepted, 172 doc_status active). Narrow to those still mis-statused. | cluster:docsite | H |
| #8410 | Core 4.0.0 governed Charter integration qualification (A2) | unresolved responsibility | Task= | none→P1 | M2= | keep | It is the M2 gate. Its Composition table is stale (22 Dec decision: S1+S2 RC and the following Open Packs release; interim rc.10 + v0.4.0 18/18). It carries no priority label. | needs-operator | C |
| #8411 | safe-commit refuses published Mission file: phase vs write g | live defect | Bug= | P2= | M3= | keep | Two predicates (local main vs origin) disagree; no fix in timeline. | cluster:closed-phase | B |
| #8412 | implement-review skill: arbiter forced approval and consolid | live defect | Bug= | P2= | M4= | keep | The skill names neither the consolidate refusal nor a recovery. Prose fix in `assets/skills`. |  | C |
| #8423 | LANE_AUTO_REBASE_FAILED gives no next step (#1968 residual) | live defect | Bug= | P2= | M11= | keep | Confirmed 22 Dec: no remedy in LaneAutoRebaseSyncError. The possible claim-stays-committed leg should split to M3 if confirmed. | cluster:consolidate-recovery | H |
| #8424 | move-task out of approved silently blocks planned dependents | live defect | Feature= | P3= | M11= | keep | No dependent-block warning on the move-out path. Small, clear message ask. | — | H |
| #8427 | Deferred acceptance invariants are never verified after con… | deferred capability | none→Task | none= (cloud-kitty; proposal P3 noted for Cloud Kitty) | none→M7 | keep (deferred) | Operator D2 (22 Dec): no mechanism change, referred to Undertaking II (= #8538, S4 acceptance). The text was corrected in #8453. | cloud-kitty | E |
| #8428 | Replace the runtime/mission_runtime import allowlists with… | deferred tech-debt | none→Task | none→P3 | none→M12 | keep (deferred) | Operator A+D (22 Dec). The executor route is now decided (Crossroads: no second executor, #8538), so D can be scheduled after S1b. |  | E |
| #8442 | Identity readers may read meta.json from coord worktree | live defect | Bug= | none→P2 | M5→M3 | keep | Unverified grep list of #7734's siblings (#8440 fixed archive). Wrong-identity writes are the risk. Belongs with Mission landing and coordination topology (M3), not project identity. | — | D |
| #8447 | Residual Mission Type keyings after #8446: research spec ga… | deferred tech-debt | Task= | P2= | M7= | keep; supersede once #8538 S1b lands | Tracked for Undertaking II. S1b generic steps and "absence means none" address these keyings. | cloud-kitty | E |
| #8451 | Restore evidence the work-tip hook starts no interpreter | live defect | Task= | P2→P3 | M8= | keep | Narrowed 23 Dec to a structural check on `_HOOK_BODY`. No such test is at main yet. Still carries `status:triage`, which can be removed once applied. |  | F |
| #8458 | Execute an explicitly supplied undertaking definition witho… | deferred capability | Feature= | none→(leave) | none→M7 | keep | The ungoverned mode of #8538. Partly delivered (`mission-type add <pack-root>`, #8393/#8565); "run to completion" waits for S1b/S4 (#8454 closed). | cloud-kitty | E |
| #8461 | 3.2.7 floor hop's template sweep deletes customized files | live defect | Bug= | none→P2 | M5= | keep | Operator ruling 22 Dec: "Guide warning + issue". Guides were updated (#8453). No 3.2.x patch is planned, so the issue stays open as the record. | cluster:floor-hop | D |
| #8462 | Charter-unavailable refusal advises `report` without its cos | live defect | Bug= | P2= | M1= | keep | Still at `core/governance_provider.py:474`. It is M1's last fit: recording transitional limitations. | needs-operator | C |
| #8464 | dispatch capsule lacks charter-context pointer; doctor help  | live defect | Bug= | P3= | M11= | keep | dispatch.py:59 still "No governance was loaded for this Op." Ready (22 Dec triage). | — | H |
| #8470 | Question for Undertaking II: pre-review Mission Type commit  | unresolved responsibility question | Bug→Task | none= (cloud-kitty; proposal P3 noted for Cloud Kitty) | M3→M7 | keep | Operator, 22 Dec: the refusal is intended; kept as an Undertaking II question ("Reopen when …"). Wayfinder open-decisions lists Core #8470 as Undertaking II. This is Core's receiving side, so M7. | cloud-kitty, needs-operator | B |
| #8475 | Docs site: update parse5 to 8.1.1 in site/pnpm-lock.yaml (D… | live hygiene | Task= | P3= | none→M6 | keep | `site/pnpm-lock.yaml:2200` still locks `parse5@7.3.0` on main. Build-time only. M6 is the nearest fit (dependency integrity). |  | E |
| #8479 | [bug] Narrowing a WP's dependencies and canceling WPs after… | live defect | none→Bug | none→P2 | none→M3 | keep | Stale `depends_on_lanes`, and self-heal runs against canceled lanes with no report. A re-scope journey without a supported route. | cluster:planning-refresh | E |
| #8480 | consolidate refuses an approved lane as stale when a later… | live defect | none→Bug | none→P2 | none→M3 | keep | The cascade costs N reopen/re-review cycles, one per consolidate attempt. Loud and recoverable, so not P0. | cluster:stale-lane-cascade | E |
| #8481 | consolidate offers no route for a reviewed note in another… | deferred capability | none→Feature | none→P3 | none→M3 | keep | The need is recorded. It belongs with the Undertaking II question #8470 (M3) on the reviewed-content guarantee. |  | E |
| #8488 | Nightly suite red: acceptance-bdd | test defect | Bug→Task | P0→P1 | none→M8 | keep (auto-closes on green) | Every failure is `MISSION_TYPE_NOT_CHOSEN`: the fixture (`MissionFixture.java:107`, `MissionLifecycle.java`) creates Missions without `--mission-type`, which Afterimage Q1 deliberately refuses ("no type is defaulted"). | needs-operator, p0-check | E |
| #8495 | [bug] --refresh-planning-commit --allow-orphaned always ref… | live defect | none→Bug | none→P2 | none→M3 | keep | The documented recovery (#4827) fails on `lanes_with_coord`, and no doctor check reports the orphaned pin. Loud refusal with no route. | cluster:planning-refresh | E |
| #8508 | finalize-tasks: owned_files checked after the root checkout… | live defect | none→Bug | none→P2 | none→M3 | keep | Still live: `topology_settlement.py:519/522` runs `root_checkout_move` before `lanes_json_write`. `--validate-only` passes and the real run refuses without naming the path. |  | E |
| #8511 | consolidate: a lane's dependency-merge resolution made befo… | likely already fixed | none→Bug | none→P2 | none→M3 | keep (repro on rc10) | Reported on rc9 (5876f31f). #8438 (#8392, 22 Dec, 311 commits after rc9) opens the window at the pre-resolution base (`status/lane_head.py:86`). It may not cover the squash blob axis. | dup-of-#8392?, triage:repro-needed | E |
| #8512 | tasks prompts still say a `docs/`-only WP qualifies as `pla… | misfiled | none→Bug | none→P3 | none→M11 | move home:open-packs | The text is in the software-dev tasks prompt, now an Open Packs definition. Core's shells (`src/specify_cli/assets`) carry none of it. | home:open-packs | E |
| #8513 | review independence: after a bare claim and submission, the… | live defect | none→Bug | none→P2 | none→M4 | keep | The warning's first remedy cannot refine the record, so approval needs two forced moves. Exactly M4's "unforced route for every legitimate case". |  | E |
| #8538 | Definition-driven work-package execution: Core runs the aut… | umbrella (Cloud Kitty) | none→Feature | none→(leave) | none→M7 | keep | Commissioned 24 Dec; S1 landed (#8565). The Cloud Kitty owner sets priority. Consider the `epic` label. | cloud-kitty | E |
| #8567 | implement: LANE_AUTO_REBASE_FAILED prints no route for a st… | live defect | none→Bug | none→P2 | none→M11 | keep | `lanes/lifecycle_sync.py:43` message carries only the halt reason, no route. Unchanged since 25 Dec. Found landing S1. | cloud-kitty (found by) | E |
| #8568 | accept --waive-path-conventions still counts the waived che… | partly delivered | none→Bug | none→P3 | none→M11 | narrow | #8583 (26 Dec) stopped offering the waiver and announcing it for missing artifacts. Narrow to the open question: should the flag clear an artifact check, or should it be removed? | cloud-kitty (found by) | E |
| #8570 | [enhancement] Allow any PR branch name as long as the issue… | deferred capability | none→Feature | none→P3 | none→M3 | keep | Needs an amendment of the repo charter's "Issue branch first" line, which is the Operator's call, plus a check of the tooling. | needs-operator | E |
| #8572 | Nightly suite red: interpreter-3.13-shard-3 | test defect | Bug→Task | P0→P1 | none→M8 | keep (auto-closes on green) | Stale assertions in `tests/specify_cli/cli/commands/test_upgrade_command.py:301,493`. #8548 deliberately added `--pre` and a uv command (action `prompt`). It is an out-of-matrix dir, so PR CI never ran it. | needs-operator, p0-check, cluster:nightly-stale-tests, dup-of-#8573 (same 3 tests) | E |
| #8573 | Nightly suite red: specify-cli-out-of-matrix | test defect | Bug→Task | P0→P1 | none→M8 | keep (auto-closes on green) | Same three tests and cause as #8572 (#8548). One fix closes both. | needs-operator, p0-check, cluster:nightly-stale-tests | E |
| #8575 | Clarify font licensing in the debrief styleguide (Falling S… | already delivered | none→Task | none→— | none→— | close completed | 375ca9f9 (PR #8585, 26 Dec) removed Falling Sky and Swansea. The styleguide now takes DINish and JetBrains Mono (OFL) from Open Kitty Design (`debrief-styleguide.md:119-123`). |  | E |
| #8581 | Events 13.0.0 adoption: three Core breaks from Events #426… | in flight (Cloud Kitty) | none→Task | none→(leave) | none→M7 | keep | Owned by S1b Mission `authored-states-and-asset-guards-01MAPJKZ`. The pin `>=12,<13` keeps main safe. | cloud-kitty | E |
| #8582 | Nightly suite red: integration-next-shard-1 | test defect | Bug→Task | P0→P1 | none→M8 | keep (auto-closes on green) | `test_issue_4863...py:196` asserts that abort removes the coordination worktree. #8571 (25 Dec, Operator ruling) deliberately keeps it while its branch survives; the nightly-only test was not updated. | needs-operator, p0-check, cluster:nightly-stale-tests | E |
| #8587 | finalize-tasks reports required work-package conventions on… | live gap | none→Task | none→P3 | none→M11 | keep | The `tasks/README.md` scaffold is Core's (`core/mission_creation_scaffold.py`). One-refusal-at-a-time matches the batching gap in #7745. |  | E |
| #8588 | No supported way to add a work package after a mid-Mission… | live defect | none→Bug | none→P2 | none→M3 | keep | Two documented routes deadlock each other (orphaned pin vs `PLANNING_REFRESH_FAIL_CLOSED`) on `single_branch`. Loud, with no route. | cluster:planning-refresh | E |
| #8589 | spec-kitty next issues an implement step without recording… | already delivered | none→Bug | none→— | none→— | close completed | #8537 (#8525, 24 Dec): the next implement prompt opens with "BEFORE YOU START: claim the work package" (`prompt_builder.py:348`). Reported on rc9, which predates it. | dup-of-#8525 | E |
| #8590 | Approval gates check the form of review evidence more than… | live defect | none→Bug | none→P2 | none→M4 | keep | The URL-rejecting `#\d+` follow-up check and the placeholder reviewer `user` are plain defects. Matrix scope is a decision shared with #8598. | cluster:issue-matrix-gating, needs-operator | E |
| #8591 | Implement prompt and dispatch capsule carry doctrine unrela… | already delivered | none→Task | none→— | none→— | close completed | rc10 (#8393): dispatch loads no governance (`dispatch.py:59`), and prompts carry only the Charter provider's answer. Relevance of Charter's answer is charter#768's. | home:charter (if re-observed) | E |
| #8592 | dispatch writes untracked .kittify/events/ in projects whos… | already delivered | none→Bug | none→— | none→— | close completed | `src/glossary` is deleted (#8393). No src code on main writes `.kittify/events/`; only a stale `state/contract.py:422` entry remains (M12 residue). Reported on rc9. |  | E |
| #8593 | profile-invocation complete auto-commits an Op record namin… | live defect | none→Bug | none→P2 | none→M3 | keep | Op-record placement is named in M3's Done-when. The committed record points at an orphaned SHA after a squash. |  | E |
| #8594 | Specify-flow ergonomics: spec-commit's usage line hides the… | live gap | none→Bug | none→P3 | none→M11 | keep | Two small ergonomics items. The clean-tree clash with the uncommitted scaffold (#846) is a design choice to revisit. |  | E |
| #8598 | Mission board shows completed work packages as planned: mov… | live defect | none→Bug | none→P2 | none→M4 | keep | `move-task` is refused by `unknown` issue verdicts even with `--force`, so the board cannot track progress before acceptance. Where the verdict guard belongs is a decision (also #8590). | cluster:issue-matrix-gating, needs-operator | E |

---

# Appendix A: the squad's batch reports, with draft closing comments

These are verbatim, before the review. Where the review amended a row, the tables above take precedence.


## Batch A_M3a

## Batch A_M3a — triage verdicts (milestone M3 "Missions land honestly", 103 issues)

**Read-only advisory pass, 27 Dec 2026. No GitHub writes were made.** Every disposition below awaits the Operator.

### What was loaded

- **Profile:** `planner-priti`, read from the file `/opt/spec-kitty-cli/lib/python3.13/site-packages/packs/built-in/agent_profiles/planner-priti.agent.yaml`. The canonical route (`spec-kitty agent profile show`) returns `CHARTER_PROVIDER_NOT_ESTABLISHED` in this repository, so this file copy, shipped in the rc9 install's legacy built-in pack, is the copy available. It is **not** a Charter-resolved profile.
- **Guidance:** the triage brief (`grounding.md`, binding), the milestone definitions (`data/milestones.md`), and the triage sections of `docs/development/how-to/manage-issue-tracker.md` (type, priority and P0 rules, the triage pass, functional milestones, home routing). Also the repository's CLAUDE.md, and the orchestrator addendum: a surface a not-yet-landed #8538 slice will replace is marked "supersede once #8538 lands" (kept open, flagged `cloud-kitty`), never closed now.
- **Baseline:** `origin/main` at `0544370f2c543c2b7c9e12f54dd17db7f2862733` in `/home/user/spec-kitty`, plus `data/merged_prs.tsv`. I fetched the full comment threads (`gh api` GET only) for 51 issues: every close, supersede or narrow candidate and every unclear one. For keeps, I used the batch body plus a code check where the claim could be checked with `git grep` or `git show` on origin/main.
- **Limits:** "live" usually means the cited symbol or behaviour is still present on origin/main. I ran no end-to-end reproductions. Issues marked `needs-repro` have no code-level confirmation.

### Counts

| Disposition | Count |
|---|---|
| keep | 77 |
| narrow | 18 |
| close completed | 3 (#3926, #4625, #5797) |
| close not planned | 3 (#135, #3071, #5053) |
| supersede | 2 (#2400 by #2093, #3943 by #3966) |

Milestone moves proposed: 20 (M12 ×8, M11 ×4, M5 ×2, M4 ×2, M8 ×2, M7 ×2); the other 83 stay in M3. Type changes: #4227, #5069 Bug→Feature; #5099 Task→Feature. P0 proposals: **none**. Six borderline issues carry `p0-check`; each is recommended to stay at its current priority (see Needs the Operator).

### Verdicts

| # | title (≤60) | class | type cur→prop | prio cur→prop | milestone cur→prop | disposition | evidence / roadmap reason (≤40 words) | flags |
|---|---|---|---|---|---|---|---|---|

### Closures and supersessions

#### #135 Put specs into orphan branch — close not planned (needs-operator)
- The orphan specs branch was never built and appears in no roadmap objective (roadmap §9). The noise it targets is largely absorbed: since ADR `2026-11-06-3`, `agent mission create` mints a Mission topic branch on every target, and coordination topologies keep lifecycle churn on the coordination branch.
- The 2 Aug triage asked the reporter whether stronger history isolation is still needed. No answer since then (last reporter comment 4 Jul).
- Draft comment: "Closing as not planned in the 27 Dec triage pass, on the Operator's confirmation. Core 4.0 keeps Mission planning and lifecycle churn off the target until landing: every Mission gets its own topic branch (ADR 2026-11-06-3), and coordination topologies keep status on the coordination branch. A separate orphan branch for `kitty-specs/` is not on the roadmap. If you still need planning artifacts kept out of the target's history after landing, please open a new Feature that describes the outcome you need, and we will assess it against the current topology model."

#### #2400 Metadata & profile authority — supersede by #2093
- The 21 Dec clean-out recorded that the profile-loading half went away with the governance package (Saving Grace). What remains, WP frontmatter versus event-log authority, is exactly #2093's split. The former parent #1799 is closed not_planned.
- Draft comment: "Superseded by #2093. The agent-profile half of this issue was removed with Core's governance package in 4.0.0 (profiles now resolve through Charter). The remaining half, the authority split between WP frontmatter and the event log, is tracked in #2093, and the definition-driven work-package rebuild (#8538) will settle it. Closing this one so the work has a single home."

#### #3071 FR-007 follow-up (write-seam routing) — close not planned
- The premise was reversed. #2160 is closed as completed. The 14 Sep comment shows the implement arm already partitions (PRIMARY to the target, COORD residue to coordination), which closes #3371. What remains is "route it through the write-seam abstraction": a refactor that adds no new guarantee. Status writes are also due to move to the Events write transport (#8538 S5).
- Draft comment: "Closing as not planned. The deferral this issue waited for (#2160) was resolved the other way: implement's planning-artifact arm now partitions its writes by placement, and the guarantee FR-007 wanted is in place. Routing the same writes through `write_seam.write_artifact` as well would change their shape without adding a guarantee, and the status-write leg is due to move to the Events write transport under #8538. Reopen with a concrete failure if one appears."

#### #3926 coord-triple teardown order — close completed (needs-operator)
- PR #4378 (`f194d10956`) orders the teardown worktree → branch → flatten, re-verifies the ref and raises `CoordinationTeardownError`. The regression test is `tests/consolidation/test_coord_teardown_order_3926.py` on origin/main. The Operator de-escalated the issue to P1 on 15 Sep because the P0 defect was fixed.
- zohar's 1 Oct report (a resume cannot finish the teardown) predates resumable cleanup: `consolidate.py:638` resumes on `state.cleanup_started` once the landing is verified, and lane cleanup now reports Kept without failing the run. I did not reproduce zohar's variant end to end, so the Operator should confirm.
- Draft comment: "Closing as completed. #4378 fixed the teardown order and made an incomplete teardown fail loudly (`test_coord_teardown_order_3926.py`), and consolidation's cleanup has since become resumable from its `cleanup_started` marker once the landing is verified. If `consolidate --resume` on 4.0.0rc9 or later still cannot finish a coordination teardown, please open a new issue with the output."

#### #3943 Run gates on the merged mission branch — supersede by #3966
- Running the Mission's verification on the integrated tree before landing is #3966's scope ("acceptance runs the mission-declared … verification contracts against the true merge candidate"). The specific gates named here (Core's architectural suite, shard map) are this repository's own CI, which CI's cross-cutting lane already runs.
- Draft comment: "Superseded by #3966 (child of #3894). Evaluating a Mission's declared verification against the integrated tree, not each lane on its own, is that issue's scope. The F-61/F-63 evidence here is a good acceptance case for it. Closing in favour of #3966."

#### #4625 safe-commit refuses main while specify targets it — close completed (needs-operator)
- One half of the contradiction is gone. Since ADR `2026-11-06-3` (`docs/adr/4.x/2026-11-06-3-topology-is-settled-once-at-first-finalize.md`), `agent mission create` without `--topology` mints a Mission topic branch on every target, and `--commit-to-target` is the explicit, persisted per-Mission opt-in that `ProtectionPolicy.resolve_for_mission` honours. The other half, the `/spec-kitty.charter` → `safe-commit` flow, went away with the governance package in 4.0.0. #4632 was folded in as a duplicate.
- Not delivered: a project-wide "trunk-based" policy for commits that belong to no Mission. If the Operator wants that, it is a new Feature, not this Bug.
- Draft comment: "Closing as completed. Mission creation no longer targets protected `main` directly: every Mission gets its own topic branch (ADR 2026-11-06-3), and `--commit-to-target` is the explicit per-Mission choice to commit to the target. The charter-generation flow that sent you to `safe-commit` on `main` was removed with Core's governance package in 4.0.0. If you need a project-wide trunk-based policy for commits outside a Mission, please file it as a Feature."

#### #5053 3-way merge-resolution attribution residual — close not planned (needs-operator)
- The strict xfail `tests/consolidation/test_squash_three_way_merge_resolution_is_unattributable` records the case as "soundly unfixable", and #7626 narrowed it to a hand resolution committed straight onto the target. The behaviour fails closed. Under the M12 reading ("explicitly accepted"), the issue can close as an accepted residual, with the pinned xfail as the durable record.
- Draft comment: "Closing as not planned: an accepted, fail-closed residual. A hand-written three-way resolution committed directly onto the target matches no approved lane's authored content, so the squash gate refuses it. That is the safe direction, and no deterministic proof can attribute it (see the strict xfail and its reason). #7626 already attributes a resolution that arrives through a reviewed lane merge, which is the supported route: resolve in a lane (`implement --incorporate`) and have it reviewed."

#### #5797 next advance-mode wedge meta-tracker — close completed
- The meta-tracker lifecycle says it closes when its items are done. #5669, #5310 and #5670 are closed. The only open item, #4898, is already a native sub-issue of #2017 (confirmed with a `gh api` read).
- Draft comment: "Closing this meta-tracker as completed: #5669, #5310 and #5670 are closed, and the last open item, #4898, is tracked under #2017, which is its native parent."

### Needs the Operator

1. **P0 checks (none proposed; I recommend no escalation).** Each is borderline on the irreversibility × silence × false-success test:
   - #3874: finalize-tasks silently reverts hand-fixed derived topology fields and reports success. Recommend P1: the overwritten fields are recomputable, and the `requirement_refs` revert is the part to watch.
   - #3975: decision events are dropped silently when `DecisionGitLog` construction fails. Recommend P1: the trigger is rare (import or construction failure).
   - #5692 (I propose P2→P1): a finalize-tasks restore can wipe another writer's uncommitted event with a clean `git status`. That is silent loss, but whether any production writer reaches it is not established.
   - #5755: in a submodule layout, consolidate lands the squash and then wedges, and every route refuses. Loud and layout-specific. Recommend P1.
   - #5905: implement commits the operator's in-progress planning edits and merges them into the lane, exit 0. Nothing is lost. Recommend P1.
   - #5933: after `COORD_MOVED_AFTER_LANDING`, the target reads `done` while a reviewer's reopen sits on the coordination branch, and no command finishes. The reopen is preserved, not lost. Recommend P1, but this is the closest to the operator-betrayal class.
2. **Proposed closures #135, #3926, #4625 and #5053** need confirmation (see above). #5053 and #3071 apply the M12 principle that an accepted residual or a mechanism without a new guarantee can be retired.
3. **#8538 overlap (cloud-kitty flags).** None of these issues is referenced by #8538 or its slices. I flagged them because a not-yet-landed slice will replace the surface they touch. I kept them open and did not re-prioritise them:
   - next / runtime: #3932, #4898, #3975, #5970 (S3);
   - the fixed lane machine: #4818, #5794 (S5);
   - WP-metadata authority: #2093 (and #2400 through it), S5;
   - the local event store: #3893 (S2b/S5);
   - acceptance and integration view: #3894, #3965, #3966, #3967 (S4).

   For #2093 and #3893 I propose moving to M7, because their remaining scope is the destination architecture, not a defect users hit today. Cloud Kitty should confirm whether S4 covers #3894's integration view.
4. **#2685 (Op debrief), #5069 (safe-commit lifecycle refusal):** both add enforcement. DIRECTIVE_056 asks whether existing protection suffices. For #5069 it largely does: the consolidate closed world refuses never-claimed WP commits. Decide whether to narrow both to their non-enforcement halves or close them.
5. **#5282:** fix the `rebase` strategy or retire it. It cannot land a multi-lane Mission today; under M12, deletion is a valid outcome.
6. **Design decisions the issues themselves request:** #5784 (attested undo), #5871 (self-heal preserve versus repair), #5791 (authorship base after a release).
7. **Milestone fits that are judgement calls:** #2112 and #5327 to M5 (uninitialised / damaged in-flight state); #3468 and #4818 to M4 (guards refusing legitimate cases); #3583 and #5850 to M8; #3586, #4885, #5337, #5339, #5343, #5702, #5904, #6001 to M12; #2742, #2840, #4227, #5074 to M11.

### Clusters / duplicates

- **terminus (consolidate/resume integrity, under epic #5001):** #5048, #5330, #5333, #5334, #5337, #5339, #5371, #5372, #5643, #5748, #5750, #5784, #5791, #5847, #5933. Sequence #5337 with #5339 (one spine walker).
- **merge-drivers:** #3074, #4955, #5292, #5500, #5871 (all `lanes/consolidation.py` / `consolidation/drivers.py` / `.gitattributes`).
- **coord-residue (PRIMARY-checkout residue and placement):** #2482, #2802, #3088, #5543, #5751.
- **finalize-tasks robustness:** #5343, #5692, #5701, #5702, #5703 (plus #3874, #2644 on the same surface).
- **implement-planning-commit:** #5733, #5905, #5763 (one commit-timing and staging fix).
- **integration-view (epic #3894):** #3965, #3966, #3967; #3943 superseded into #3966.
- **cleanup-report:** #3895 and #3970 overlap (a machine-readable postcondition report); #3897 and #3969.
- **context-authority (epics #1619 / #1795 / #1878 / #2624):** #2112, #2840, #3586, #5246.
- **git-layout:** #5786 → #5755.
- **Duplicates:** #2400 → #2093; #3943 → #3966.

### Label needs for the consistency session

- `needs-repro` is used here as a flag (#2626, #5515). Core has no such label; check whether a `triage:*` sub-label serves.
- Several issues carry `domain:charter` (#2400, #5099) after the governance package was deleted. The consistency session should decide what `domain:charter` means in Core now (the provider seam only).
- #5797 carries `meta-tracker`, and #1619/#1795/#1878/#3893–#3897/#5001/#5786 carry `epic`. These are consistent with the tracker guide; no change needed.


## Batch B_M3b

## Batch B_M3b: triage of 102 open issues in milestone M3 "Missions land honestly"

**Mode.** Advisory and read-only. No GitHub writes: only REST `gh api` GETs (issue, comments, timeline, sub_issues, parent, pulls).

**What I loaded**
- Profile `planner-priti`, read from the file copy at `/opt/spec-kitty-cli/lib/python3.13/site-packages/packs/built-in/agent_profiles/planner-priti.agent.yaml`. `spec-kitty agent profile show` would return `CHARTER_PROVIDER_NOT_ESTABLISHED` here: this repository names no Charter provider. So the profile comes from the file, not from a governed source.
- The brief `grounding.md`, the milestone definitions `data/milestones.md`, and the triage, priority and milestone sections of `docs/development/how-to/manage-issue-tracker.md`.
- Wayfinder `docs/plans/roadmap.md` §"After Crossroads", for Undertaking II, and `open-decisions.md`, which lists Core #8470.
- The orchestrator's addendum: slice work that has not landed means "supersede once #N lands", and #7121 gets a P0 verdict.

**Baseline.** `origin/main` at `0544370f` in `/home/user/spec-kitty`. Merged PRs come from `data/merged_prs.tsv` and from per-issue timelines.

**Depth**
- Full body, comments, timeline, sub-issues and parent for all 102 issues.
- Code read on `origin/main` for every narrow or P0 call, and for a sample of keeps: #7121, #7302, #6032, #6152, #6721, #7187, #7197, #7241, #7336, #7888, #7699, #7972, #6299.

**Counts by disposition**

| Disposition | Count | Issues |
|---|---|---|
| keep | 94 | — |
| narrow | 8 | #6299, #7120, #7302, #7361, #7543, #7907, #7944, #7362 |
| close (completed / not planned) | 0 | — |
| supersede | 0 | — |
| move (home:) | 0 | — |
| keep, flagged needs-operator on close-vs-keep | 1 | #8470 (counted under keep) |

**Proposed milestone moves: 21.**
- M3→M11 (messages, remedies): #7197, #7355, #7751, #7917, #7918, #7991, #8174.
- M3→M5: #6032, #7219, #7892, #7907.
- M3→M4: #6721, #7187.
- M3→M7: #8470.
- M3→M12: #7699.
- M3→M13: #7698.
- The other milestone changes are proposals noted in the table rows.

**Priority changes proposed**
- Raise: #7219 P3→P2; #8173 →P2 (it has none); #8470 →P3 (none today).
- Lower: #7302 P1→P2; #7880 P2→P3.

**P0.** No issue is proposed as P0. #7121 was assessed as the requested P0 candidate. #7219 and #7893 were checked too. Verdicts are below, all flagged needs-operator / p0-check.

Cloud Kitty: no issue in this batch is a sub-issue of, or references, #8538, #8524 or #8529. #8470 is an Undertaking II question (Core's receiving side, the #8538 line), so it is flagged `cloud-kitty` and not re-prioritised.

### Triage table

| # | title (≤60) | class | type cur→prop | prio cur→prop | milestone cur→prop | disposition | evidence / roadmap reason (≤40 words) | flags |
|---|---|---|---|---|---|---|---|---|

### Closures and supersessions

None proposed. No issue in this batch is fully delivered or retired on `origin/main`. Where part of an issue was delivered, it is proposed as a narrow instead. Each narrow cites its positive evidence:

- **#6299.** Delivered part: #8578 (merge `e1c44be4`, ADR 2026-12-25-1, #8569) removed the `orchestrator-api` verbs. Remaining: the host leg, `agent tasks status --json` reporting `mission_type: ""` on a coordination Mission, as the maintainer confirmed on 26 Dec. Retitle to the host leg.
- **#7302.**
  - Item 3 was fixed by #8084. Item 2, the 4.0.0 leg the Operator ruled on 11 Dec, was fixed by #8102 and #8127: `keep_per_worktree_only_commits` runs in both guard doors, and the merge workspace now goes through the guard.
  - Remaining: item 1 (the O1 checks live only in the prune) and items 4–8. None of these loses work; item 4 is a false `LANDED` verdict with the tip kept.
  - The P1 rested on item 2, so P1→P2 is proposed. Item 1 still gates routing other callers through the guard.
- **#7361.** Delivered part: #8578 removed `orchestrator-api consolidate-mission`. Remaining scope: the open children #3074 (merge-driver venv from `sys.executable`) and #5334 (self-hosting import mid-run).
- **#7362.** All six children are closed. Remaining: a new rc9 instance from 23 Dec. The forecast does not run the stale-lane auto-rebase, so `--dry-run` exits 0 and the real run refuses. File it as a child, or narrow the epic to that one gap.
- **#7543.** Children #7544, #7546–#7549, #7578 and #7598 are closed. Open: #7545 (M3) and #7821 (M4). Narrow to a pointer epic, or close it and re-parent both under #5001 / #2017. Flagged because epic lifecycle is the Operator's call.
- **#7907.** `review_result.feedback_path` was delivered by #8248 (merged). Remaining: `project.node_id` / `build_id` (host-derived) and the git email recorded as the `MissionCreated` actor.
- **#7944.**
  - Item 1 was fixed and pinned in #7932: `unproven_coord_window_base` returns `coord_landing_tip` only when the run does not continue an interrupted attempt, so a resume's window starts at its persisted base (`run_state.py:460-487`).
  - Remaining: the #7959 crash-after-PASS residual (the landed-coordination ref covers foreign commits). Also item 2, a real-CLI planning-only run, but only as verification that would catch a false refusal. A unit cell already covers it (DIRECTIVE_056).
- **#7120.**
  - Option 1 landed in #7146.
  - For a default Mission, the shape is now judged on its own window. Two changes do this: the size-based default topology (ADR 2026-11-06-3), and #7894 (#7860), which judges a planning work package on the Mission-branch window.
  - What is left is an explicit `lanes` Mission that no lane ever served, where option 2 would widen what counts as evidence.
  - Operator: narrow to that case, or close as superseded by ADR 2026-11-06-3 plus #7894.

### Needs the Operator

1. **#7121, the P0 candidate. Verdict: not P0. Keep P2 and rule on the fix.**
   - Code on `origin/main`: `phase_teardown._land_late_coordination_commits` (l.585-598) still returns at `if not base:`, and its comment says the loss "is REAL and still reachable in that corner: filed as #7121".
   - `_late_window_base` falls to `run_state.unproven_coord_window_base` → `coord_window_anchor`. That returns `None` only when the run has no landing tip, no persisted `coord_window_sha` / `pre_mutation_coord_sha`, and no claim checkpoint. `_capture_coord_checkpoint` returns `None` only when `status_surface_tip` cannot resolve the coordination placement (a legacy Mission, or a non-coordination topology).
   - So the defect still reproduces by reading. It needs two things together: an unresolvable coordination placement on a Mission that still has a coordination branch, and another writer's commit in the window between the merge's last write and the in-teardown tip read.
   - It meets the silent / exit-0 / loss axes. Under the tracker's downgrade rules ("edge-case-only", "narrow race window") it is P2.
   - The Operator still has to pick option 1 (refuse at the record), 2 (anchor on the snapshot) or 3 (warn). If either premise turns out reachable on current Missions, re-escalate.
2. **#7219, p0-check.** It meets the "false success" trigger: exit 0 with `"success"`, the target Missions unrepaired, and files written into another checkout. It is bounded, recoverable and preview-visible, so not P0. Proposed P3→P2. The Operator also has to choose the intended behaviour (options 1–3 in the body).
3. **#7893, p0-check.** Unreviewed content can land at exit 0, but only through a hand edit of `meta.json`. That is sophistication-gated, so P2 stands.
4. **#8470.** The disposition says "Reopen when: Undertaking II examines …", yet the issue is open with `status:deferred` and no priority. Wayfinder open-decisions lists it as an Undertaking II question. Decide whether to close it as not planned (it keeps its reopen trigger) or keep it open in M7 as the Core reference for that decision. Cloud Kitty line, so it is not re-prioritised here.
5. **#7120.** Narrow it, or close it as superseded by the default topology plus #7894 (see above).
6. **#7543.** Narrow it to a pointer epic, or close it and re-parent #7545 and #7821.
7. **#7302.** Confirm P1→P2 now that the 4.0.0 leg (item 2) has shipped.

### Clusters / duplicates

No duplicates found. Clusters:

- **cluster:commits-own-writes** (sub-epic #7545): #7736, #7750, #7827, #7833, #7863, #7884, #7910, #7916, #8282, #8395. #7884 and #8282 share the cause: Mission files that classify to no `MissionArtifactKind`.
- **cluster:root-checkout** (ruling of 21 Dec; #1619): #7751, #7905, #7909, #7919, #7972, #7974.
- **cluster:owned-checkout** (#2624): #6143, #7197, #7204, #7205, #7344, #7345.
- **cluster:prune / destructive guard** (#7276, #4915): #6032, #7241, #7302, #7333, #7838, #7991, #8010, #8289. #8010 and #8289 both ask prune to share the accept/consolidate keep rule.
- **cluster:evidence-window / reconciliation** (#7358): #7120, #7229, #7355, #7749, #7856, #7889, #7890, #7891, #7892, #7893, #7951. #7749, #7891 and #7951 are one shape: a target merge or out-of-WP content on the Mission branch is un-attributable. #7892 and #7893 are linked: the base is recorded only at create, and nothing validates it.
- **cluster:late-window** (#7360): #7121, #7301, #7935, #7944.
- **cluster:closed-phase** (#8149 gate): #7650, #8173, #8186, #8265, #8411.
- **cluster:backfill**: #8233, #8234, #8367, #8395.
- **cluster:discard** (#3897): #7735, #7736, #8153.
- **cluster:create-rollback**: #7686, #7687, #7830.
- **cluster:finalize**: #7917, #7918, #7950, #7970, #7988.

### Label needs for the consistency session

No label definitions are needed. Hygiene on existing labels:

- **No `domain:*` label:** #6721, #7197, #7735, #7736, #7749, #7750, #7751, #7766, #8153. These could get `domain:status`, `domain:cli`, `domain:consolidation` or `domain:git` as appropriate.
- **#6152 `triage:needs-revision`** looks stale: the Oct triage confirmed the scope.
- **#7686 and #8470 carry `status:deferred`.** #8470 also says "Reopen when …", which is a closed-issue idiom. The tracker should say whether a deferred question stays open with `status:deferred` or is closed as not planned with a reopen trigger. This is the cross-repo consistency question.
- **#8173 and #8174** were filed "priority intentionally unset". #8174 has since received P3; #8173 has no priority label applied.


## Batch C_M4_M1_M2_M6

## Batch C: M4 / M1 / M2 / M6 triage (82 issues) — advisory, read-only

**Loaded.** Profile `planner-priti` read from the installed copy `/opt/spec-kitty-cli/lib/python3.13/site-packages/packs/built-in/agent_profiles/planner-priti.agent.yaml`. `spec-kitty agent profile show` returns `CHARTER_PROVIDER_NOT_ESTABLISHED` in this repo (no `.kittify/charter/charter-service.json`), so the file is the only available copy and was not served by a Charter provider. Also read: the grounding brief, `data/milestones.md`, the triage sections of `docs/development/how-to/manage-issue-tracker.md` (lines 31-134 and 135-356). No GitHub writes were made; I used `gh api` GET only.

**Baseline.** `origin/main` at `0544370f`, plus merged PRs (`data/merged_prs.tsv`, `gh api pulls/<N>`). Coordinator addendum applied: a #8538 slice that has not landed justifies "supersede once #N lands" (keep, flag cloud-kitty), never a close now. S1 (#8565) **has** landed on main.

**M1 and M2 findings**
- **M1 is delivered except for one open item.** #8393 (Saving Grace) is closed, merged 2026-12-21. #8389 (declared requirement kinds) is closed as completed. Core now pins `openkitty-charter-client==0.2.0rc10` (#8516), which is past the rc.7 the M1 definition names. Of the four open M1 issues in this batch:
  - #8462 is the only one that fits M1's "transitional limitations are recorded".
  - #8087 is moot.
  - #4221 belongs to M7.
  - #7958 is a duplicate.

  M1's "Done when" text ("rc.7 client") is stale: the Operator may update it to name rc.10.
- **#8410 is accurately the M2 gate.** Its body's Composition table is stale. It still proposes "the RC carrying #773 + Open Packs v0.3.0". The Operator decision of 22 Dec changed that to the RC carrying Keystone S1+S2 together, paired with the Open Packs release that follows it. Interim evidence on rc.8 (18/18) and on rc.10 with Open Packs v0.4.0 (18/18, 24 Dec) is recorded in comments, not in the body. Two defects from the rc.10 run are already fixed: #8486 by #8561 and #8534 by #8549. What is still missing is a released Core that carries the `charter` extra (rc9 has none).

**Counts by disposition (82):** keep 71 (of which 9 are "keep (narrow)": 2743, 2839, 3133, 3440, 3535, 4232, 5159, 5675, 5721); narrow 3 (#2872, #4221 to M7, #5815); close completed 1 (#3451); close not planned 3 (#3047, #4802, #8087); supersede 3 (#2961 by #3996, #3445 by #8358, #7958 by #4232); move 1 (#7821 to home:open-packs). P0: two existing (#5458, #5464), kept and unchanged; no new P0 proposed. #4937 is flagged p0-check. Priority changes proposed: 23 (counting the closures, which drop their label). Milestone changes proposed: 17 (mainly M4 to M8 for gate truthfulness, M4 to M11 for remedies and messages, M1 to M7 or M4).

### Table

| # | title (≤60) | class | type cur→prop | prio cur→prop | milestone cur→prop | disposition | evidence / roadmap reason (≤40 words) | flags |
|---|---|---|---|---|---|---|---|---|

### Closures and supersessions

#### #3047: close not planned
- Evidence: the body assumes PyPI publication (`uv tool install spec-kitty-cli`, "45+ rcs shipped to PyPI"). Nothing new is published to PyPI; releases go to GitHub Releases and the release index (ADR 2026-12-15-1, CLAUDE.md "Release").
- Operator direction: Operator rulings say the Operator cuts tags, and on 22 Dec: "We will release the ecosystem when it works", with no deadline and no release-blocker ceremony. An unattended weekly cut contradicts both.
- Draft comment: "Closing as not planned. This proposal rests on PyPI prereleases, which Spec Kitty no longer publishes (release index, ADR 2026-12-15-1), and on an unattended weekly cadence. The Operator cuts tags and has directed that we release when it works rather than on a schedule. The consumer-side parts (a prerelease-aware update check and rc-tolerant migration chains) can be refiled individually if they are still needed against the release index."

#### #4802: close not planned
- Evidence: #8578 (merged 2026-12-26, closes #8569, ADR `2026-12-25-1`) withdrew `orchestrator-api`. No `orchestrator_api` module remains under `src/` on `origin/main`.
- The issue's only failing path was `orchestrator-api merge-mission`/`consolidate-mission`. CLI `consolidate` calls `_assert_mission_terminal_ready` (`consolidation/phase_claim.py:152`) before any mutation. The maintainer comment of 26 Dec says "may now be closeable on review".
- Draft comment: "Closing as not planned. The path this issue found, `orchestrator-api merge-mission`/`consolidate-mission`, was withdrawn by #8578 (ADR 2026-12-25-1). The ordinary `spec-kitty consolidate` enforces the terminus precondition (`_assert_mission_terminal_ready`) before any mutation, so the non-blocking evidence gate is no longer the only guard on any live path. If the evidence gate should block again in its own right, that is a separate design question."

#### #8087: close not planned
- Evidence: Core pins no pack (Saving Grace #8393, Wayfinder ADR-0007). `packs/built-in.source.yaml` does not exist on `origin/main`, and `make sync-packs` is gone.
- `AGENTS.md:40` already names `DIRECTIVE_056` in Open Packs as the authoritative home and keeps the text as an explicit copy ("Core pins no pack, and the text below is a copy").
- Draft comment: "Closing as not planned. Both steps assumed Core pins Open Packs. Since Saving Grace (#8393) Core pins and loads no pack, so there is no pin to bump. AGENTS.md now points at DIRECTIVE_056 in Open Packs as its authoritative home and keeps the text as a deliberate copy for agents reading the file."

#### #3451: close completed
- Evidence: `tests/integration/test_review_cycle_rejection_only.py` drives `move-task --to planned --review-feedback-file` and asserts that the counter advances by exactly 1 with exactly one new `review-cycle-N.md`. `tests/specify_cli/cli/commands/agent/test_review_cycle_counter.py` pins implement re-runs as a counter no-op (`agent/workflow.py` module docstring).
- The issue was `triage:repro-needed` from maintainer memory and was never reproduced.
- Draft comment: "Closing: the counter is now derived from review-cycle artifacts, and only a real rejection writes one. `tests/integration/test_review_cycle_rejection_only.py` pins exactly +1 per `move-task --to planned` rejection, and `test_review_cycle_counter.py` pins implement re-runs as a no-op. The double increment was never reproduced. Reopen with a current-main reproduction if a 2× delta is seen."

#### #2961: supersede by #3996
- B1 delivered: the mission-review, implement-review and program-orchestrate skills under `src/specify_cli/assets/skills/` cite `kitty-specs/<slug>/retrospective.yaml`. No `.kittify/missions/.../retrospective.yaml` reference remains.
- B2 is #3996's defect: the baseline is still the target tip (`consolidation/phase_advance.py:481`), not the fork point.
- Draft comment: "Closing in favour of #3996. B1 (skills citing the retired `.kittify/missions/<id>/retrospective.yaml`) is resolved on main: the skills now point at `kitty-specs/<slug>/retrospective.yaml`. B2 (`baseline_merge_commit` taken as the target tip rather than the fork point) is the defect #3996 tracks. Its evidence table (49 vs 24 files) is carried there. Both sit under epic #3041."

#### #3445: supersede by #8358
- Evidence: the 13 Dec proportionate-review ruling (Wayfinder `architect-definition-2026-12-13-...`) treats independence as relational to the work and the evidence. On #8387 (21 Dec, Op `01MAD6SJ`) the Operator ruled that replacing the identity-segment test belongs in #8358.
- A configurable-strictness hard block on identity would extend the mechanism under reassessment.
- Draft comment: "Superseded by #8358. Since the 13 December proportionate-review ruling, independence is judged relationally, by the work and the evidence, not by actor identity. The Operator ruled that the rule change belongs in #8358. A strictness knob over the identity comparison would build on the rule being reassessed. If a configurable policy is still wanted after #8358, refile it against the rule that comes out of it."

#### #7958: supersede by #4232
- Evidence: #4243 (the same report: FR-only scaffold, SC ids refused) was closed as a duplicate of #4232 on 2026-09-27.
- #8389 (closed completed) made rows follow the Mission Type's declared kinds: `mission_finalize_lanes.py:558` passes `gated_spec_requirement_ids`. NFR/C/SC get rows when declared `gated`. The rc.10 journey recorded "FR gated, NFR and C untracked, SC reported" for software-dev.
- Draft comment: "Closing as a duplicate of #4232, which already absorbed #4243. Since #8389 the matrix scaffolds a row for every requirement kind the Mission Type declares `gated`; for software-dev, NFR and C are declared untracked and SC reported. What remains, that a `reported` kind has no place for a verdict with evidence, is carried into #4232."

#### #7821: move to open-kitty/open-packs (home:open-packs)
- Evidence: #8565 (S1 of #8538, merged) runs the work-package edges and guards a Mission's recorded lifecycle declares. The Crossroads disposition says not to extend Core's fixed nine-lane machine.
- A "withdraw from review" edge is lifecycle content for the software-dev Mission Type in Open Packs. Core's part (cancelling a review claim on that edge) may need S5 (authored states), so the issue is flagged cloud-kitty.
- Draft: recreate in open-packs as "software-dev lifecycle: declare a withdraw edge (for_review/in_review → in_progress, with reason)" with a `Moved from open-kitty/spec-kitty#7821` header. Close here as not_planned with a link forward. This needs Cloud Kitty's confirmation that S1 or S5 covers the claim-cancel side.

### Needs the Operator
1. **P0s #5458 and #5464** stay open. Their p0_repro tests are still marked on main, and they are deferred to Undertaking II (ruling of 22 Dec). Under M2's "Done when" ("no open P0 Bug"), M2 cannot close while they are open unless the Operator releases with them named in the notes. Confirm that this is the intended M2 reading.
2. **#4937 p0-check.** `move-task` refusals reportedly exit 0, which is operator-betrayal class (false success to `$?`). It was not re-run on main, and I propose P1 pending a repro. If a repro confirms it on main, the Operator decides whether it is P0.
3. **#8410 body.** The Composition table still proposes the "#773 RC + Open Packs v0.3.0" pairing. The 22 Dec decision (S1+S2 RC and the following Open Packs release) and the interim rc.10 + v0.4.0 18/18 evidence appear only in comments. A body edit and a priority label (P1 proposed) are the Operator's call.
4. **M1 closure.** M1's "Done when" is met (#8393 merged, #8389 closed, client at rc.10, which is past rc.7) except #8462. Decide whether #8462 keeps M1 open or moves to M11, and whether M1's text should name rc.10.
5. **#8358 vs #8387.** The rule change lives in #8358 (P3, `status:deferred`), and its acceptance case #8387 is P2. Align the two priorities, or say that #8387 waits for #8358.
6. **#3047 close** contradicts its earlier P1 (set by whom is not recorded in the batch). Confirm the close.
7. **#7821 move.** Confirm with Cloud Kitty that S1 or S5 covers the claim-cancel side before the move to Open Packs.
8. **Decision issues held in M4:** #5985 (a gate that ran no tests: refuse or warn), #7337 (deferred criteria verdict), #7986 (is the analysis verdict advisory?).

### Clusters / duplicates
- **pre-review-gate** (gate truthfulness, arguably M8): #2493 (item 3), #2762, #2929, #3046, #3260, #5985, #6851, #7883. I propose moving #2762, #2929, #3260, #5985, #6851 and #7883 to M8, because they are about gates not running or reporting what they claim. #3046 stays in M4, since an advisory gate that blocks a transition is about the review route.
- **acceptance-matrix** (under sub-epic #5227): #2743, #4089, #4230, #4232, #5025, #5464, #5542, #7337, #7347, #7798, plus #7958 (dup of #4232).
- **independence / actor identity:** #3445 (→ #8358), #6400, #7732, #7965, #8357, #8358, #8387.
- **review ownership / unforced routes:** #5815, #7329, #7952, #7996.
- **issue-matrix:** #5011, #7745, #7824, #7825, #7826, #8154.
- **for-review gate:** #5331, #5675 (both bounded by the #6715 owned-file evidence axis at approval).
- **analysis verdict:** #3133 and #7986 (one question: what the recorded verdict means and who reads it).
- **Duplicates:** #2961 B2 = #3996, and #7958 = #4232 (#4243 was already closed as a duplicate of it).

### Label needs for the consistency session
- #2771's split half lives at `spec-kitty/spec-kitty-open-packs#217`, in the closing spec-kitty org. It may need re-filing in `open-kitty/open-packs`. That is a cross-repo hygiene item, not a label definition.
- Several epics still carry the legacy `epic` label (#2017, #3041, #3044, #3260, #3535, #4748, #5227). The tracker rules call it legacy, so leave it until they are reworked; no change proposed.
- #8410 has no `priority:*` label, and #3047 and #3445 would lose theirs on closure. No new labels needed.


## Batch D_M5_M10_M13

## Batch D: M5 Upgrade and project identity, M10 Cross-platform parity, M13 Responsive CLI (63 issues)

**What I loaded.** The planner-priti profile, read from the installed file
`/opt/spec-kitty-cli/lib/python3.13/site-packages/packs/built-in/agent_profiles/planner-priti.agent.yaml`.
No Charter provider is established in this repository, so `spec-kitty agent profile show` answers
`CHARTER_PROVIDER_NOT_ESTABLISHED`. The file is the only copy available, and its provenance is
the built-in pack of the installed rc9 CLI, not a governed answer. Also loaded: the triage brief
(`grounding.md`), the milestone definitions (`data/milestones.md`), and the triage sections of
`docs/development/how-to/manage-issue-tracker.md`, from "Triaging issues" to "Milestones are functional".
I also applied the orchestrator addendum: a not-yet-landed #8538 slice is "supersede once #N lands" (keep, flag cloud-kitty), and I close only on evidence from origin/main or a merged PR.

**Baseline.** `origin/main` at `0544370f` in /home/user/spec-kitty. Saving Grace (#8393) is merged
(2026-12-21). Every issue's comments were fetched (`gh api` GET only). The 21 Dec milestone passes
(Ops `01MAD0GK`, `01MAD180`, `01MAD3F1`) had already marked several narrowing candidates. I re-checked
those against `0544370f` rather than taking them as given. Nothing was written to GitHub.

**Counts by disposition.**

| Disposition | Count |
|---|---|
| keep | 46 |
| narrow | 11 |
| close completed | 3 |
| close not planned | 2 |
| supersede | 1 |
| Total | 63 |

- **Closes and supersessions:** close completed #2617, #5052 and #8200; close not planned #4902 and #7858; supersede #3652 by #8255.
- **P0 proposals:** none. #5471 is flagged `p0-check`: it meets the false-success criterion, but the path is legacy-only, so I recommend it stays P1.
- **No #8538 sub-issue or reference in this batch.** Three issues (#4518, #5456, #7563) touch the `next` and run-engine code that #8538's S3 and S4 slices rebuild. They are flagged `cloud-kitty` as "supersede once the slice lands", and their priorities are not changed.

### Triage table

| # | title (≤60) | class | type cur→prop | prio cur→prop | milestone cur→prop | disposition | evidence / roadmap reason (≤40 words) | flags |
|---|---|---|---|---|---|---|---|---|

### Closures and supersessions

#### #2617: close completed (needs the Operator's confirmation)
- The version window that made a same-version build a no-op is retired. `MigrationRegistry.get_applicable` selects by ledger-diff (`src/specify_cli/upgrade/registry.py:87-113`, ADR `2026-10-17-1` §3), so a newer build's new migrations are pending in any project whose ledger lacks them.
- A run where `current_version == target_version` still makes a pass (`cli/commands/upgrade.py:2885`), and the run ends in surface repair inside the version-stamp boundary.
- Not verified here: a real two-build run. The Hallafax comment (28 Jul) concerned a review gate, not upgrade selection.
- Draft comment: "Closing as completed. Since the explicit migration ledger (ADR 2026-10-17-1), `spec-kitty upgrade` no longer compares version strings to decide what to apply. It applies every declared migration its ledger does not record as successful (`upgrade/registry.py`), and a same-version run still performs the pass and the final managed-surface repair. A newer build of the same version therefore reaches the project. If you find a same-version build whose changes still do not apply, please reopen with the two build SHAs and the `spec-kitty migrate ledger` output."

#### #5052: close completed
- `tests/specify_cli/invocation/test_doctor_ops.py:565` still asserts the 2.0 s budget.
- The weekly Performance job of `ci-nightly.yml` concluded `success` on the 2026-12-13, 12-15 (three runs) and 12-20 nightlies on `main`. The suite escalations (#5049, #7914) were auto-closed on green.
- Not established: which commit fixed the throughput, because history before `5a1ef6b5` is not visible here.
- Draft comment: "Closing as completed. The budget test this issue tracks (`test_sweep_real_closes_against_large_spine_under_2s`, still asserting 2.0 s) passes in the weekly nightly performance suite. The Performance job was green on the 13, 15 and 20 December nightlies, and the suite's escalation issues closed automatically on green. A new regression will reopen an escalation issue through the nightly."

#### #8200: close completed (needs the Operator's confirmation; the issue carries `triage:needs-decision`)
- The issue says: "If the affected population is judged empty, close this as documented by #8172."
- `docs/migrations/upgrade-floor.md:155-164` on `main` names both `.pre-migration.bak` files, says nothing reads them and that they may be deleted, and warns that `doctor mission-state --fix` refuses while they are untracked.
- No affected project is known (issue body and guide).
- Draft comment: "Closing as completed by #8172, as this issue proposed for an empty affected population. `docs/migrations/upgrade-floor.md` names the leftover `.pre-migration.bak` files, says they may be deleted, and says that `doctor mission-state --fix` wants them deleted or committed first. No project is known to hold them. No new cleanup machinery is planned."

#### #4902: close not planned (needs the Operator's confirmation)
- The issue was harvested from meeting notes and carries no command or output.
- The one Windows 11 desktop witness (comment of 22 Sep) reports that rc4 installs fine and that the failure was in `upgrade`. That failure was filed and closed completed as #4923.
- The install route has since moved from PyPI to the release index (ADR 2026-12-15-1), so an RC4 install report no longer describes a current route. The issue also points to a QA repository under the old org.
- Draft comment: "Closing as not planned. No failing command or output was captured. The only Windows 11 desktop evidence shows 4.0.0rc4 installing correctly, with the real failure in `upgrade`, fixed under #4923. Installation now goes through the release index. If a current release candidate fails to install on Windows, please open a new issue with the command, the full output, and the Windows, Python and uv versions."

#### #7858: close not planned (needs the Operator's confirmation)
- Counterflow triage (9 Dec): "DEFER. A newline inside a project directory name is a pathological input. Accept this proportionate limitation unless a real report appears."
- No report has appeared since. Accepting the limitation is a not-planned outcome, and keeping it open as DEFER adds backlog with no trigger.
- Draft comment: "Closing as not planned, following the 9 December triage that accepted this limitation: a project directory whose name contains a newline is pathological input, and no real report has appeared. If one does, reopen with the path shape and the resulting `.git/info/exclude` lines."

#### #3652: supersede by #8255
- The destructive path in this report (`spec-kitty upgrade` from `$HOME`, `Current version: unknown`, migrations run against the home directory) now refuses. For an unknown version without ledger evidence, `upgrade_target_refusal` returns `UPGRADE_FLOOR_REFUSED` (`src/specify_cli/upgrade/floor.py:119-155`, PR #8252), and `~/.kittify` holds no migration ledger. Not run here.
- The root cause, that `~/.kittify` is both the user-global state root and the project marker, is case 4 ("Global configuration") of #8255. #8255 records that gating more broadly broke "every command run from a non-git directory under `$HOME`, because the root walk reaches the global `~/.kittify`". #2904 (XDG) is one way to remove that cause.
- Draft comment: "Superseded by #8255. Since #8252, `spec-kitty upgrade` refuses a `.kittify/` that records no version and has no migration ledger, so it no longer migrates `$HOME`. The misidentification itself, `~/.kittify` read as a project root, is case 4 of #8255, which decides how the CLI tells an uninitialised project, a historical installation, damaged metadata and global configuration apart. The `review` and `config` symptoms in this thread belong there too. Moving the user-global root off `~/.kittify` (#2904) is one candidate resolution."

### Needs the Operator

1. **Closures to confirm:** #2617, #4902, #7858 and #8200, plus the supersession of #3652 by #8255. #5052 rests on green nightly evidence.
2. **#5471 (`p0-check`).** It meets the false-success criterion. `doctor mission-state --fix` exits 0, writes a `mission_number`, and the runtime then treats an unmerged Mission as consolidated and suggests approving unreviewed work. Its reach is narrow (pre-3.2.x missions via `feature_number`, behind the 3.2.7 floor), and the remedy is a hand edit. I recommend it stays P1. It is your call.
3. **#8397 narrowing.** All four items are fixed or retired in Core 4.x. The residue lives only in the released 3.2.7 floor hop, and you ruled on 22 Dec that 3.2.x gets no patch (#8461). Proposal: narrow to floor-hop guide warnings for items 1 and 2 (`upgrade-floor.md` does not mention them), or close after a docs line. P1→P2 reverses your 21 Dec P1 setting, so it needs your ruling.
4. **#5456 narrowing and priority.** The CLI-upgrade trigger is gone with bundled Mission Types. Editing a Mission's recorded definition still blocks `next` with "Migration required" and no migration exists. Decide whether that residual stays P1 (the 6 Oct ruling kept it P1 with a release-time condition) or is handed to #8538 S1/S4 as "supersede once it lands".
5. **#644 retype.** Bug→Feature, P1→P2: it asks for an encoding contract, not a reproduced defect. Your 14 Jun escalation proposed a dedicated epic, so this is a scope call.
6. **Open decisions without a ruling:** #5712 (mission-state migrations and the coordination surface), #8124, #8125, #8199 (is the repo-tier `.kitty.env` still wanted?) and #8255 (identification evidence for four project states). #8255 is the load-bearing M5 decision and absorbs #3652.
7. **#8442 milestone.** M5→M3 proposed: Mission identity read from the coordination worktree is a landing and topology concern, not a project-state one.
8. **#7496 milestone.** M5→M8 proposed: it widens verification. Its #5472 and #5934 fixtures concern states below the 3.2.7 floor that Core no longer migrates, so re-scope it.

### Clusters / duplicates

- **cluster:home-identity:** #3652 (supersede into) #8255, and #2904 (XDG relocation as a structural fix). Decide #8255 first.
- **cluster:clone-local** (ledger partition UX): #7728, #7782, #7843, #7851, #7859 (#7858 proposed closed). They are siblings from the #7778 review and could be one dispatch.
- **cluster:encoding** (CRLF / text mode): #644 (contract), #4182, #4280, #7831. Same class as closed #5576 and #6235.
- **cluster:floor-hop** (defects in released 3.2.7 that the supported route runs): #8461, #8397. Both are mitigated by guidance only, by your ruling.
- **#8538 overlap:** #4518, #5456 and #7563 sit in `next` and run-engine code that S3 and S4 rebuild. Keep them now and supersede once the slice lands, with no re-prioritisation. #2463 overlaps S4 (legacy Missions) more loosely.
- **#7449 re-parenting:** its parent S5 #7408 is closed as duplicate. Re-parent it to #3347.
- **Perf children of #4514:** #4516, #4517, #4518, #4519, #4522, #4525, #5052, #7213, #7563. After the proposed narrowings, the remaining startup cost is the `init` registration and the eager imports in `status/__init__`.

### Label needs for the consistency session

- `domain:charter` is stale on #2703 (a skill-text recipe, so `domain:skills`) and on #4182 (its charter site is deleted). After #8393 the `domain:charter` label has no Core code domain left. The consistency session should decide whether it survives, perhaps re-scoped to the provider seam.
- No label marks "defect only in a released older version that will not be patched" (#8397, #8461). It may be worth a label, or a recorded convention, so such issues are not read as open Core defects.
- `status:triage` is still set on #8442 and #8461, and on several issues that carry a `triage:*` sub-label. It should be removed once these verdicts are applied.


## Batch E_M7_none

## Batch E: M7 "Successor architecture" (37) + no milestone (31), triage proposals

**Advisory only, read-only.** No GitHub writes were made (only `gh api` GETs).

### What I loaded
- **Profile:** `planner-priti` from the installed package file
  `/opt/spec-kitty-cli/lib/python3.13/site-packages/packs/built-in/agent_profiles/planner-priti.agent.yaml`.
  It was not loaded through the canonical route: `spec-kitty agent profile show` returns
  `CHARTER_PROVIDER_NOT_ESTABLISHED` in this repo, so the file is the only copy available.
- **Guidance:** the brief (`grounding.md`, binding); `data/milestones.md`; the triage sections of
  `docs/development/how-to/manage-issue-tracker.md` (types, P0 criteria, running a pass, milestones);
  `data/umbrella_8538.txt` and #8538's three comments (slice amendments of 24 Dec, the S1 landing report,
  and the 25 Dec K4/K5 reconciliation); Wayfinder `docs/plans/roadmap.md` §9 and the Architect rulings of
  25 Dec 2026 (`architect-rulings-2026-12-25-events-reads-and-storage-boundary.md`,
  `...-events-ledger-and-write-route.md`, `...-events-persistence-and-checkout-independence.md`) at
  wayfinder `0510168`.
- **Baseline:** `origin/main` `0544370f` in /home/user/spec-kitty. The clone is shallow, so ancestry
  checks went through `gh api .../compare`. I read every issue body, plus the full comments for
  40 issues and all four nightly issues. I also read the nightly run `51931559759` (job logs, plus the
  xunit and cucumber artefacts for acceptance-bdd and integration-next-shard-1) and PRs #8548, #8565,
  #8571, #8583 and #8537.
- **Not reachable:** spec-kitty-events, spec-kitty-charter and spec-kitty-planning issues returned 403
  in this session. Cross-repo states (events#158, #261, #225, charter#768, ...) are taken from the
  Core comments and were **not verified**.

### Key facts that drive many rows
- **S1 of #8538 is on main.** PR #8565, merged 25 Dec, closes #8564. It executes the recorded
  lifecycle: legal edges, built-in guards with `on_indeterminate`, steps chosen by definition, and
  generic authored prompts. It refuses `asset:` guards (`GUARD_ASSET_UNSUPPORTED`,
  `runtime/next/lifecycle_definition.py:28`). Operator rulings of 25 Dec in #8538:
  - **S1b** runs asset guards "under guard/1, from trusted packs, with a timeout and fail closed".
    The trust declaration is an Operator decision taken during S1b planning.
  - **S1b** deletes the built-in incumbent lifecycle and replaces the implement/review step
    classification with generic steps.
  - **S4** owns consolidation, acceptance and `land`, and cancelling a whole undertaking.
  - **S5** owns the write transport and retires the Python read-oracle parity comparison
    ("Parity: Yes, retire it", 24 Dec).

  Per the orchestrator addendum, an issue a not-yet-landed slice replaces is **"supersede once
  #N lands"**: it stays open and is flagged `cloud-kitty`.
- **25 Dec Events rulings.** "Services only" covers both reads and writes. Core reads through the
  read-service client, not by parsing `status.events.jsonl`. "Events is a simple ledger … Core
  decides." Events owns persistence and its file-system layout.
- **All four nightly P0s are test defects, not product defects** (addendum item 2; details in
  "Needs the Operator").

### Counts by disposition (68, from the table)
- keep: 36. Of these, 3 (#2744, #2889, #8447) are "keep; supersede once their #8538 slice lands", and the 4 nightly P0s are kept for auto-close.
- supersede once a #8538 slice lands (keep open now, cloud-kitty): 18.
- supersede now: 3 (#3420, #5211, #8379).
- close completed: 5 (#6411, #8575, #8589, #8591, #8592).
- close not planned: 2 (#2788, #6446).
- narrow: 2 (#3020, #8568).
- move: 2 (#2789 home:events, #8512 home:open-packs).
- Cloud Kitty flagged: 31 rows. No new P0. 4 P0 downgrades are proposed to the Operator.

### Table

| # | title (≤60) | class | type cur→prop | prio cur→prop | milestone cur→prop | disposition | evidence / roadmap reason (≤40 words) | flags |
|---|---|---|---|---|---|---|---|---|

`(leave)`: a Cloud Kitty item. Current value shown, no re-prioritisation proposed. `—`: none
(closing).

### Closures and supersessions

**#3420, supersede by #8538 (now).** `MissionStepContract`/`GateBinding` lived in `src/charter`,
which #8393 deleted. `src/specify_cli/review/gate_bindings.py` on main is "an interim constant …
the lifecycle transfer (R-1) removes it". #8565 records and executes definition-declared guards.
> Closing as superseded. The gate binding this issue would re-home lived on `MissionStepContract` in the governance package that #8393 deleted. Core now keeps one interim constant (`review/gate_bindings.py`), and #8565 (S1 of #8538) executes the guards a Mission Type's definition declares. Removing the interim constant is part of #8538's S1b. Nothing in this issue's original design remains to build in Core.

**#5211, supersede by #8565 (now).** In #8565, WP06 makes prompts "the generic authored prompt plus
the declared moves". Core bundles no step templates (#8393), and the parent #3896 is closed.
> Closing as superseded. Step prompts are no longer Core's static prose: since #8393 they come from the Mission's recorded definition, and #8565 renders the authored prompt plus the moves the definition declares. Tailoring the content to repo shape is authoring work for the definition's owner (Open Packs or the Charter provider), not a Core generator.

**#8379, supersede by #8538 (now).** The reopen condition is met: Keystone D8, and #8538 was
commissioned on 24 Dec. S1 (#8565) already executes recorded lifecycles.
> Closing as a duplicate of #8538, the commissioned undertaking for exactly this need ("Core runs the authored work-package lifecycle"). Its first slice (#8565) has landed. Remaining work is tracked on #8538's slices.

**#6411, close completed.** #6425 closed #6399 with the 11.x pin and removed `LOCAL_ONLY_EVENT_TYPES`.
Children #6447, #6448, #6449 and #6414 are closed. `pyproject` pins `spec-kitty-events>=12.0.0,<13`.
> Closing as completed. The 11.0 adoption shipped in #6425, its children are closed, and Core is now on Events 12. The one remaining child, #6412, is superseded by the Events 13 adoption (#8581) under #8538.

**#8575, close completed.** Commit 375ca9f9 (PR #8585, 26 Dec) removed the Falling Sky and Swansea
lines. `docs/development/reporting/debrief-styleguide.md:119-123` now points at Open Kitty Design
(DINish, JetBrains Mono).
> Closing as completed: #8585 replaced the Falling Sky/Swansea guidance with Open Kitty Design's DINish and JetBrains Mono (both OFL-1.1). The styleguide no longer directs anyone to the All-Rights-Reserved face.

**#8589, close completed (duplicate of #8525).** #8537 (merged 24 Dec) puts a claim step at the top
of `next`'s implement prompt (`src/runtime/next/prompt_builder.py:348`). It also refuses an
uncoverable commit at submission. The report was made on rc9.
> Closing as completed by #8537 (#8525): `next`'s implement prompt now opens with "BEFORE YOU START: claim the work package" (`spec-kitty agent action implement <WP> …`), which records the claim base the `for_review` gate counts from. That is the second fix this issue proposed. It is not in 4.0.0rc9; please reopen if it recurs on a build with #8537.

**#8591, close completed.** In rc10 (#8393), `dispatch` "loads no governance for the Op"
(`cli/commands/dispatch.py:4,59`). `prompt_builder` takes governance only from the Charter provider
(`governance_provider`). The local catalogue and charter.md inlining the report saw on rc9 are gone.
> Closing as completed by #8393: Core no longer inlines a local doctrine catalogue. `dispatch` loads no governance, and step prompts carry only what an established Charter provider returns. If a governed project's prompt still carries irrelevant items, that is the relevance of Charter's answer; please raise it on spec-kitty-charter (effective context, #768).

**#8592, close completed.** `src/glossary` is absent on main, and no `src` code writes `.kittify/events/`
(git grep). The glossary emitter existed in rc9 (`site-packages/glossary/events.py`). A stale
descriptor remains at `state/contract.py:422`; that is M12 residue, not this defect.
> Closing as completed: the glossary pipeline that wrote `.kittify/events/glossary/…` on every dispatch was deleted in 4.0.0rc10 (#8393), so dispatch no longer leaves untracked files there. Projects that already have such files may delete them. The leftover state-contract entry for that path is cleanup residue.

**#2788, close not planned.** There is no live consumer. The bundled dashboard was deleted (#5530),
the orchestrator-api withdrawn (#8578, 26 Dec) and Team Kitty retired (25 Dec). The stated anchor,
##956, is closed not planned.
> Closing as not planned for now: the external read-model consumers this projection was for are gone (dashboard removed, orchestrator-api withdrawn, Team Kitty retired), and we add no contract surface without a consumer. Reopen with a named consumer and its need.

**#6446, close not planned.** No production trigger detects a decision timeout.
`emit_decision_timeout_expired` is declared but never called (comment of 27 Oct). Under the 25 Dec
"services only" rulings, a Core-minted producer is not the route.
> Closing as not planned. Nothing in Core detects a decision timeout, and under the 25 Dec "services only" direction any new Events fact goes through the Events write-service client (#8538). If a timeout capability is wanted, design its trigger there. The never-called emitter path is dead code for the maintainable-core sweep.

**Moves.**
- #2789 → spec-kitty-events: a journal cursor is a read-service contract.
- #8512 → open-packs: the software-dev tasks prompt text.

**"Supersede once the slice lands" (keep open, `cloud-kitty`).**
- S1b: 2535, 2539, 2540, 3416, 3417, 3419, 3421, 8177, 8447, 6412/7968 (via #8581).
- S4: 2744, 2889.
- S2b/S5: 957, 2819, 3532, 5528, 6117, 6195, 6608, 7482.

  Suggested comment for each: "This will be superseded by <slice> of #8538; it stays open until
  that slice lands on main."

### Needs the Operator

1. **Four nightly P0s are test defects. Downgrade to Task/P1 or keep P0?** Each was verified first-hand:
   - **#8572 and #8573**: the same three tests. PR #8548 (merged 24 Dec) deliberately made pip hints
     carry `--pre` and made a uv-tool upgrade to a known version print the guide's command
     (`action: "prompt"`). `tests/specify_cli/cli/commands/test_upgrade_command.py:301` still expects
     `"guidance"`, and `:493` expects the old pip line. That directory is out of matrix, so #8548's
     PR CI never ran it. This is a **test defect**.
   - **#8582**: `tests/integration/test_issue_4863_merge_abort_no_state.py:196` asserts that abort
     removes the coordination worktree. #8571 (merged 25 Dec) implements the Operator's 25 Dec ruling
     that `--abort` keeps it while its branch survives, and it updated other tests but not this
     nightly-only one. The first red was 26 Dec. This is a **test defect**.
   - **#8488**: every scenario in the 26 Dec artefact fails with `MISSION_TYPE_NOT_CHOSEN`. The JVM
     fixtures (`acceptance-jvm/.../MissionFixture.java:105-108`, `MissionLifecycle.java`) create
     Missions without `--mission-type`, and their comment still says software-dev is used "when none
     is named". The product refusal is deliberate (Afterimage Q1, `core/mission_creation.py:525`).
     This is a **test defect**. I checked only the ubuntu shard-1 artefact; the other OS shards show
     the same fixture lines in the job logs.

   Proposal: Task, P1 (they keep the nightly, and so the release gate, red), M8. Leave them open; they
   auto-close on the next green nightly. None is a product defect, and none blocks 4.0.0 on product
   grounds, but by the red-main ADR they still block release until fixed. Underlying M8 concern: the
   out-of-matrix and nightly-only test directories let behaviour-changing PRs land with stale
   assertions three times in one week.
2. **Asset guards and pack trust (#2539/#2540/#2541).** S1b will run `asset:` guards "from trusted
   packs", and the trust declaration is an Operator decision taken during S1b planning. Confirm that
   these issues are superseded by that decision. #2541 (OS-level sandbox) would then stay a deferred
   P3.
3. **Read-API core halves (#957, #5528, #7627).** These follow from the 25 Dec "services only covers
   reads" ruling and the 24 Dec "retire the parity oracle" ruling. Confirm: supersede #957 and #5528
   by S5. For #7627 (doc-kitty batch export), decide whether it is a Core verb over the read client
   or an Events read-service export.
4. **Issue-verdict gating (#8598, #8590).** Should `move-task` be gated on issue-matrix verdicts that
   only exist at acceptance (refused even with `--force`), or only `done` and acceptance? This is a
   product-rule decision.
5. **#8570.** Amend the repo charter's "Issue branch first" line? The charter is the Operator's.
6. **Milestone gap.** #8380 (and similar post-4.0 Charter-consumption increments, such as
   effective-context use in prompts) has no milestone that fits. M1 is done-when-scoped and M7 is D8
   plus Events. Accept M7 loosely, or add a milestone?
7. **#2973 (persisting refusals and faults).** It blocks on Wayfinder's open decision "the
   representation of a refusal". Hold as deferred until the Architect rules?

No new P0 is proposed in this batch.

### Clusters / duplicates
- **cluster:nightly-stale-tests**: #8572, #8573 (identical tests, two lanes), #8582, #8488. All are
  stale tests or fixtures left behind by deliberate behaviour changes (#8548, #8571, Afterimage Q1).
- **cluster:gate-assets** (S1b): #2535, #2539, #2540, #2541, #3416, #3417, #3419, #3421; #3420 is
  superseded now.
- **cluster:events-services (S5)**: #957, #5528, #6117, #6195, #6608, #7482, #3532, #2819; the Events
  13 part is #8581 → #6412 and #7968.
- **cluster:planning-refresh**: #7957, #8588, #8495, #8479. These are re-scoping and adding work
  packages after finalize. #8588 and #8495 are the same refusal (`PLANNING_REFRESH_FAIL_CLOSED`) on
  two topologies.
- **cluster:issue-matrix-gating**: #8590, #8598.
- **cluster:stale-lane-cascade**: #8480, #8511 (possible duplicate of #8392, fixed by #8438), and
  #8567.
- **Duplicates**: #8589 = #8525 (closed); #8379 = #8538; #8573 = #8572 (same failing tests; the
  per-suite dedupe keeps them separate, and both close on green).

### Label needs for the consistency session
- There is no label to mark Cloud Kitty or #8538-slice ownership (for example an `owner:` or `slice:`
  family). The flag is carried in prose only.
- The nightly escalation (`scripts/ci/nightly_escalation.py`) stamps every red as `priority:P0` Bug.
  There is no way to record "red because of a stale test, not a product defect" without retyping by
  hand. That is a process question, not a new label.
- #8538 is an umbrella without the `epic` label.


## Batch F_M8

## Batch F_M8: M8 "CI and verification tell the truth" (67 issues)

**What I loaded.** The planner-priti profile, read from the file `/opt/spec-kitty-cli/lib/python3.13/site-packages/packs/built-in/agent_profiles/planner-priti.agent.yaml`. This file is the only available copy: no Charter provider is established in this repository, so `spec-kitty agent profile show` returns `CHARTER_PROVIDER_NOT_ESTABLISHED`. I also read the brief `grounding.md` (binding; I made no GitHub writes), `data/milestones.md`, the triage sections of `docs/development/how-to/manage-issue-tracker.md`, and DIRECTIVE_056 as CLAUDE.md quotes it. I applied the orchestrator's addendum: I propose a close only when there is evidence on origin/main or in a merged PR, and a nightly red must be attributed to the product or to the test.

**Baseline.** `origin/main` `0544370f` (26 Dec 2026). The routing claims for #7820, #8204 and #8135 were checked by running `scripts/ci/gate_selection.py` from an archive of `origin/main`. The SonarCloud quality gate for `main` was read live through the public API. The nightly (`ci-nightly.yml`) is **red on all of its last 5 runs** (22 to 26 Dec; latest is 51931559759 on `e1c44be4`). Its open auto-filed issues are #8488 (acceptance-bdd), #8572, #8573 and #8582. None of them is in this batch, and they are linked only as children of #5106.

**Counts.** keep 49 · narrow 10 · close completed 3 · close not planned 5 · supersede 0 · move 0. Milestone changes are proposed for 7 issues (M8 to M12 ×5, M8 to M13 ×1, plus the #6166 reparent). No P0 is proposed. No Cloud Kitty issue is in this batch: there are no #8538/#8524/#8529/Events-13 references.

| # | title (≤60) | class | type cur→prop | prio cur→prop | milestone cur→prop | disposition | evidence / roadmap reason (≤40 words) | flags |
|---|---|---|---|---|---|---|---|---|

### Closures and supersessions

**#3959 (close not planned).** The `.pytest_cache/spec-kitty-test-venv` fixture (tests/conftest.py:150-200) builds a venv that records the checkout's `source_version`. Sharing it across worktrees would make a child process in one checkout run another checkout's source. The operator ruling of 2026-12-23 (#7760, CLAUDE.md "Every checkout is tested with its own installed environment") refuses exactly that.
> Closing as not planned. A shared test venv across lane worktrees would make subprocess tests in one checkout run another checkout's source. The operator ruling of 23 Dec 2026 (#7760) rules this out: every checkout is tested with its own installed environment. #3283 already fixed the lock-timeout half. If the per-worktree build cost becomes the bottleneck again, a new issue should look at warming the uv cache, not at sharing the environment.

**#4824 (close not planned).** The body says the five facts come from one maintainer's local agent memory and mostly describe pre-Convergence topology (Blacksmith, `integration-tests-*`). The live CI topology is documented in CLAUDE.md and in the workflows themselves.
> Closing as not planned. The facts listed here describe CI before the Convergence. The current lean modular CI (ci-router / module-tests / ci-aggregate, with the release-index route) is documented in CLAUDE.md and in the workflows. Moving stale memory into docs would add text that has to be corrected first. Any single fact that is still missing from the docs can be filed on its own, against the current CI.

**#5075 (close not planned).** ADR `2026-04-20-1` (Accepted) makes mutation testing local-only, with "No CI gate". The triage of 26 Sep found no disabled lane to restore. Two of the four `scripts/mutants/*_3115.py` plugins target sync tests that are deleted. DIRECTIVE_056: no work to raise mutation scores.
> Closing as not planned. ADR 2026-04-20-1 keeps mutation testing local-only, and no CI mutation lane ever existed to restore. DIRECTIVE_056 rules out work done to improve mutation scores. Two of the four `scripts/mutants/*_3115` plugins target sync tests that have been deleted. They can be removed as campsite cleaning in any nearby change. A test that cannot fail is better handled directly (#5344) than through mutation metrics.

**#5351 (close not planned).** The quality-relevant PT rules (PT011, PT012, PT017, PT030, PT031) are already selected, per the comment of 21 Dec. What remains is PT018, a readability rule with about 2,585 hits, and the same note says "a new per-file baseline for a readability rule should not be the outcome".
> Closing as not planned: PT018 stays off. The rules that catch weak or vacuous assertions (PT011, PT012, PT017, PT030, PT031) are enabled. PT018 only splits composite asserts for readability. Enabling it would mean either a large unsafe rewrite or a new baseline, and neither protects a guarantee (DIRECTIVE_056).

**#5553 (close not planned, low confidence).** A one-off "verify after merge" task from Oct (#5510). There is no positive record of the check being done, and no fault has been reported since. Reproducing it costs a deliberate draft-then-ready run.
> Closing as not planned. This was a one-off observation of the skip-if-green re-point after #5510 merged. The re-point is verified offline by tests/ci/test_aggregate_source.py and test_green_match.py. A live fault would show as a failed or fallen-back CI Aggregate run on a ready_for_review attempt, and none has been reported since October. Reopen with the run id if one appears.

**#6166 (close completed; reparent #8135 and #8204 to #4437).** Native children #6172, #6173, #6175, #6183 and #6221 are closed completed; #6189 and #6214 are closed not planned. The body of 19 Oct says to keep the epic open "until its actual remaining decision (#6175) is resolved", and #6175 is now closed completed. Only #8135 and #8204 are still open; they are later routing holes, not the original pack/lifecycle scope.
> Closing as completed. The pack-content and lifecycle.py routing work was delivered by #6190, #6251 and #6221, and the remaining decision (#6175) is resolved. The two open routing holes found later, #8135 (events-consumer job gated on uv.lock only) and #8204 (shared harness selects no shard), move under #4437 (CI pipeline honesty), which owns CI routing honesty.

**#7113 (close completed).** PR #7139 (merged) removed the S5756 and S3827 BLOCKERs at source. SonarCloud `qualitygates/project_status` for `main` today reports `new_reliability_rating` = 1, which meets the issue's own done-bar ("back to A").
> Closing as completed. #7139 removed both reliability BLOCKERs at source, and SonarCloud now reports main's new-code reliability rating as A (1). The leftover Java S5960 finding in acceptance-jvm, and the 19 findings outside the new-code window, are recorded in the Mission evidence. They do not affect the rating and are not tracked further here.

**#8060 (close completed).** The #8497 landing (merged 24 Dec) retired the test, the advisory lane `tests (consolidate git-spawn budget)`, its router group and its `ADVISORY_JOB_NAMES` entry, under the operator ruling of 24 Dec. `scripts/ci/router_gate.py:62` is `ADVISORY_JOB_NAMES: frozenset[str] = frozenset()`. The record is in `tests/architectural/data/removed_tests.json` (reason text cites #8003 and #8060).
> Closing as completed. The advisory git-spawn budget job is retired, not justified. The operator ruled on 24 Dec 2026 to retire ratchet gates rather than accommodate them, and the #8497 landing removed the test, the per-PR lane, its router group and its advisory entry (`ADVISORY_JOB_NAMES` is now empty). A slow consolidate is still caught by the acceptance-bdd consolidate scenario on Windows under its 4-minute ceiling.

### Needs the Operator

1. **#6101, the status of spec-kitty-qa after the wind-down.** I could not verify whether spec-kitty-qa is a public MIT repository (the session proxy refused it). If it is private or retired, the shared-ownership half of this epic falls away. It would then narrow to slimming the tests/e2e and tests/integration trees.
2. **#4851, #7195, #7946, #8399 and #5348 to M12.** These are keep-or-retire decisions on mechanisms, which is how the M12 reading describes its work (M12 itself cites #8399). Confirm the move, or keep them in M8.
3. **#5753 to M13.** Its remaining items are the M13 "Done when": cold-start imports, and a next benchmark with a threshold.
4. **Close calls with judgement in them:** #3959 rests on the #7760 ruling, #5075 on ADR 2026-04-20-1, #5351 on the PT018 decision, and #5553 has low confidence. Please confirm each.
5. **Nightly red streak.** The nightly has been red 5 of 5 runs. Its open escalations (#8488, #8572, #8573, #8582) are outside this batch. Following the addendum, #8572 and #8573 may be stale test assertions after #8548 and not product reds; another agent is handling them.

### Clusters / duplicates

- **cluster:routing**: #7785, #7820, #8135, #8204, #7819, #7411, plus #5623. #8135 and #8204 should go under #4437 once #6166 closes.
- **cluster:ratchet-retirement** (#8399 umbrella): #7946, #5142, #5348, and #4015/#7812 (timing budgets). The 24 Dec ruling covers this whole family.
- **cluster:timing-budgets**: #4015, #7812, #5109.
- **cluster:corpus**: #5838, #7152, #5623 (corpus reality check: cost, live-remote flake, and routing).
- **cluster:test-isolation** (#5105): #4017, #4666, #5602, #5706, #7192, #7960.
- **cluster:sonar**: #7259, #7532, #7811 (informational report; #4304 and #7113 are the rating side).
- **cluster:shard-timings**: #7937, #8151, #7946.
- No exact duplicates found.

### Label needs for the consistency session

- Epics #5103, #5105, #5106 and #5109 carry `epic` but no `domain:ci`. #6166 carries `epic` while it is native type Bug; the label and the type disagree.
- #6959, #7488, #8151 and #8451 have no `domain:*` label (all are `domain:ci`). #4666 and #4017 also lack one (test harness).
- #8451 still carries `status:triage`, which can be removed once this pass is applied.


## Batch G_M9

## Batch G_M9 — M9 "Agent harnesses and skills" (43 issues)

**Loaded.** Profile `planner-priti` from the file copy `/opt/spec-kitty-cli/lib/python3.13/site-packages/packs/built-in/agent_profiles/planner-priti.agent.yaml` (disclosure: `spec-kitty agent profile show` is not usable here, this repository names no Charter provider, so it returns `CHARTER_PROVIDER_NOT_ESTABLISHED`; the file is the only copy available and is not served by a provider). Brief `grounding.md` (binding, read-only), `data/milestones.md`, the triage sections of `docs/development/how-to/manage-issue-tracker.md` (type, priority/P0, triage pass, functional milestones), and Wayfinder's Native Kitty disposition (16 Dec, D1–D4). The orchestrator addendum is applied: #8538 slices are "supersede once landed", and #5677 has a P0 verdict below.

**Baseline.** `origin/main` 0544370f (the local checkout HEAD is the same commit; its `.venv` is an editable install of this checkout, reporting `4.0.0rc10`). Every issue was re-read in full with its comments through `gh api` GET. Repros ran in scratch dirs with an isolated HOME. Nothing was written to GitHub.

**Live repros on 0544370f** (scratch: `/tmp/claude-0/s/160715909993/scratchpad/repro5677`, `.../repro3048`):
- #5677: an edit to `.agents/skills/spec-kitty-specify/SKILL.md` is lost under `doctor tool-surfaces --fix`, which exits 0, prints `Repaired: 386 surface(s)`, does not name the file and writes no backup. An edited managed skill (`.claude/skills/spec-kitty-git-workflow/SKILL.md`) is kept.
- #3048: no agent home folders are written (`--help`, `doctor --help`, `agent tasks status`); only `~/.kittify/cache` and a cold-install lock.
- #2315: `init --ai claude,codex` still writes 34 skills to `~/.claude/skills`, 34 to `~/.agents/skills` and 13 commands to `~/.claude/commands`.
- #5225: `agent config sync` in a linked worktree exits 0. `upgrade` there refuses with `UPGRADE_IN_WORKTREE` and prints a remedy.
- #7787: `?? dist/` remains after `--fix`.
- #4740: the `Config file not found: /.kittify/config.yaml` warning still prints.

**Counts by disposition:** keep 29 · narrow 7 · close completed 3 (#3048, #5225, #7731) · move 3 (#3056 → home:charter, #5193 → home:open-packs, #6469 outreach half, see below) · supersede 0 · close not planned 0 (#6469 is a close-or-narrow Operator call, counted as move/narrow). P0 proposals: **none**. #5677 was checked as a P0 candidate: verdict is not P0 (details below).
Cloud Kitty: no issue in this batch is a #8538/#8524/#8529 sub-issue or reference, and none has an open Cloud Kitty PR (checked against `sub_8538.tsv`, `umbrella_8538.txt`, `open_prs.tsv` and the issue texts).

| # | title (≤60) | class | type cur→prop | prio cur→prop | milestone cur→prop | disposition | evidence / roadmap reason (≤40 words) | flags |
|---|---|---|---|---|---|---|---|---|

### Closures and supersessions

**#3048 — close completed.**
- PR #8045 (merged 2026-12-10, de1f619a) changed startup to refresh-only. It writes only for agents `.kittify/config.yaml` configures, only where their global root already holds Spec Kitty files, and nothing outside a project. First installs are now explicit: `init`, `agent config add`, `agent config sync --create-missing`, `upgrade`.
- Repro on 0544370f with fresh HOMEs: `spec-kitty --help`, `doctor --help` and `agent tasks status` (inside a kittified project) and `doctor --help` (outside) write no agent home folder. They write only `~/.kittify/cache` and a cold-install lock, which is spec-kitty's own state.
- Draft comment: "Closing as completed by #8045. Since 10 Dec an ordinary command no longer installs commands or skills into agents' home folders. Startup only refreshes Spec Kitty files that already exist, and only for the agents your project configures; a first install is an explicit `init`, `agent config add`, `agent config sync --create-missing` or `upgrade`. Re-checked on `main` 0544370f: `doctor --help` and `agent tasks status` in a fresh HOME write no agent folder, only spec-kitty's own `~/.kittify` cache. The `init`-time global write for the selected agents is tracked in #2315, and plugin-mode ownership in #6472."

**#5225 — close completed.**
- Repro on 0544370f, in a linked worktree under `.worktrees/`: `spec-kitty agent config sync` exits 0 with no `Owner effect conflict`. `spec-kitty upgrade --yes` refuses with `Error [UPGRADE_IN_WORKTREE] … upgrade writes project-global state once, in the repository root checkout` and prints the commands to run instead (`src/specify_cli/upgrade/checkout_guard.py:43`). The crash is gone, and running upgrade from a worktree is now a deliberate refusal with a remedy.
- Related: #7783 fixed the empty-logical-owner effect failure.
- Draft comment: "Closing as completed. On `main` 0544370f, `agent config sync` run inside a linked worktree completes (exit 0, no owner-effect conflict). `upgrade` from a worktree is now refused by design with `UPGRADE_IN_WORKTREE`, naming the repository root checkout and the commands to run there, because upgrade writes project-global state once. The ValueError crash this issue reports no longer occurs. Reopen with a repro if any tool-surface path still raises `Owner effect conflict` (the guard is in `tool_surface/operations.py:240`)."

**#7731 — close completed (delivered as #7723).**
- PR #7763 (merged 2026-11-20) closes #7723: "doctor: report leftover ~/.claude commands and skills when CLAUDE_CONFIG_DIR redirects the user-global root".
- On main, `src/specify_cli/runtime/doctor.py::find_old_root_leftovers` scans, for every agent with a documented user-global config root, the home mirror of a moved root. It lists only proven Spec Kitty files, never follows symlinks and deletes nothing. That is #7731's goal. The opt-in removal stays open in #7758.
- Draft comment: "Closing as completed: the same need was filed as #7723 and delivered by #7763. `doctor command-files` and `doctor skills` now report Spec Kitty-owned files left under an agent's old default user-global root when its resolved root moved (`runtime/doctor.py::find_old_root_leftovers`). Only byte-proven files are listed and nothing is deleted. Opt-in removal is tracked in #7758."

**#3056 — move to home:charter (close in Core after transfer or re-file).**
- `docs/adr/RETIRED.md:62` at origin/main: ADR 2026-07-28-1 (progressive disclosure of doctrine context) was retired from Core at `e1ff192f`, "Owner: Charter (`open-kitty/spec-kitty-charter`); Wayfinder ADR-0007". Doctrine delivery to agents is Charter's after Saving Grace. Item 2 already moved to open-packs (#224 there).
- Draft comment: "Core no longer delivers doctrine context: ADR 2026-07-28-1 was retired from Core and is owned by Charter (`docs/adr/RETIRED.md`, Wayfinder ADR-0007). The remaining item, instructing agents to fetch linked artefacts plus the harness-fidelity study, is Charter's delivery concern (cf. Native Kitty D4: progressive disclosure with authoritative access). Moving to spec-kitty-charter; item 2 continues in open-packs #224."

**#5193 — move to home:open-packs (with charter#107 for serving).**
- `docs/adr/RETIRED.md:68`: ADR 2026-09-27-1 (pack skills) was retired from Core, "Owner: Open Packs (`open-kitty/open-packs`); Wayfinder ADR-0007". The 21 Dec note records that the Core implementation in `src/charter/offering/pack_skills` was removed with Saving Grace; `src/charter` is absent at 0544370f.
- Draft comment: "The pack-skill design now belongs to Open Packs (ADR 2026-09-27-1 retired from Core, `docs/adr/RETIRED.md`), and how Charter serves pack skills is decided in spec-kitty-charter#107. Core bundles no pack and carries no governance package in 4.0.0 (ADR-0007). Moving to open-packs. Any Core-side consumption of Charter-served skills, if it is wanted, should be re-filed against Core's provider seam once charter#107 settles."

### Needs the Operator

1. **#5677, P0 verdict: not P0. Keep P1 and narrow. Escalation is the Operator's decision.**
   - **Reproduced on 0544370f.** I appended to `.agents/skills/spec-kitty-specify/SKILL.md`, which is gitignored at `.gitignore:43`, uncommitted, and has no "do not edit" marker. `doctor tool-surfaces --fix` then replaced it: exit 0, `Repaired: 386 surface(s)`, no path named, no backup. In the same project an edited managed charter skill was kept as consent-required.
   - **Upgrade gives the same result but names the file.** `upgrade --yes` also replaced the command-skill edit, and printed "Regenerated a generated command skill that differed from the current version: …specify/SKILL.md".
   - **Why not P0.** The overwrite is the operator-directed contract for DERIVED/IGNORED command-skill projections: #6113 (#702, FR-001, 5 Oct) and ADR 2026-10-04-3 Amendment 2026-10-13, applied in `skills/command_installer.py:950-964`. The agent-profile half, which was the original case, is gone with Saving Grace. Edits to managed skills keep their consent guard. What is left is a reporting gap: `doctor --fix` does not name the regenerated derived path, although #6155 (closed by #6160) made `init` and `upgrade` name it.
   - **Reasons to escalate anyway.** Silence, irreversibility (gitignored) and exit 0 together hit the operator-betrayal shape, and `Repaired: 386` on a project with 132 surfaces is itself a number that does not add up.
   - **Proposal.** Narrow the issue to two things: `doctor tool-surfaces --fix` names every regenerated derived file, and the `Repaired` count matches the surfaces actually changed. Keep P1, M9, and make it a child of #4807.
   - **Operator decides.** Accept "regenerate derived on --fix" as the contract and keep P1, or escalate to P0 because the edit is lost silently by the command the drift report recommends.
2. **#6469** (P1 Task): close as not planned, or narrow to a Core-side item? The in-repo target (`src/charter/offering/skills`) is deleted, and the outreach sits on a plugin tracker I could not read (403). A wind-down question.
3. **#4122 / #752** (Desktop/Codex app): #4122 is `status:blocked` on `spec-kitty-planning#2660`, which this session cannot read (403) and which is likely a wind-down-era repository. Should the integration-shape decision move to Wayfinder, where Native Kitty D2/D3 already frame it? P1→P2 is proposed for #4122 because no failing Desktop operation has been reproduced.
4. **#5193** priority: moving it drops its Core P1. Confirm the Operator wants no Core consumption slice kept.
5. **Milestone fit.** Every issue fits M9. Bob (#890–#899), Factory Droid (#1694) and codebuddy (#2230) are new-host onboarding that M9's Done-when ("each supported harness…") does not strictly cover. M9 is still the closest home, and the Operator kept the Bob tree on 27 Sep, so this is not a milestone gap.

### Clusters / duplicates

- **cluster:tool-surface-honesty** (#4807 epic): #5225 (close), #5677, #7761, #7787, #7992. Make #5677 a sub-issue of #4807.
- **cluster:plugin-bundles**: #4740, #6479, #7787, #7992, #6472. Shared root: `plugin build` and the plugin-bundle provider run without a project root, or stage into `dist/` inside the project.
- **cluster:surface-ownership**: #6471 and #6472. Settle them together in one ADR amending ADR 2026-04-07-1, per the 19 Oct ruling. #3048 (delivered) was their prerequisite, and #2315 Harm 1 is the remaining global-write piece.
- **cluster:bob**: #890 (parent), #891–#896, #899 (`blocked_by` #890). Deferred.
- **cluster:desktop-hosts**: #752 (Codex app) and #4122 (Claude Desktop).
- **cluster:capability-model**: #7391 (epic) and #7406.
- **cluster:new-hosts**: #1694, #2230. #890 is the same pattern.
- **dup:** #7731 duplicates closed #7723, delivered by #7763. #8244 was already closed as a duplicate of #7787.

### Label needs for the consistency session

- No domain label for plugin bundles or the tool-surface provider. Issues use `domain:skills`, `domain:cli` or `domain:ci` inconsistently: #6479 carries `domain:ci` but is the bundle builder.
- `triage:needs-revision` on #6469, #6471, #6472 and #6479 predates their 21 Dec homing. The consistency session should decide whether it still means anything.
- `design-spike` and `research` are used interchangeably (#752, #891, #1646, #4122).
- Several issues still reference closed release milestones in their body ("CLI 4.x stable": #3048, #5830, #6469, #6471, #6472). That needs body hygiene, not a label change.
- Native Kitty D3 "harness adaptation" has no label that marks the responsibility apart from `domain:skills` content. This matters for routing between Core (shells, installers) and open-packs (skill content).


## Batch H_M11

## Batch H_M11: M11 "Operator experience and authoring" (67 issues)

### Header

- **Profile loaded:** `planner-priti`, read from the file at
  `/opt/spec-kitty-cli/lib/python3.13/site-packages/packs/built-in/agent_profiles/planner-priti.agent.yaml`.
  This repository names no Charter provider, so `spec-kitty agent profile show` returns
  `CHARTER_PROVIDER_NOT_ESTABLISHED`. The file is the only copy available, so the profile has not
  been verified through a provider.
- **Guidance loaded:** the brief `grounding.md` (binding: read-only), `data/milestones.md`, the
  triage sections of `docs/development/how-to/manage-issue-tracker.md` (file-in-owning-repo, type,
  priority/P0, triage pass, functional milestones), and the orchestrator addendum: work in a
  #8538 slice that has not landed means "supersede once #N lands" (keep, flag cloud-kitty), not a
  close.
- **Baseline:** `origin/main` at `0544370f`, in `/home/user/spec-kitty` (HEAD = origin/main, clean
  apart from an untracked Op record). Evidence comes from `git grep`/`git show` on origin/main,
  `merged_prs.tsv`, and `gh api` GETs of each issue and its comments (all 67 comment threads
  fetched). No GitHub writes were made.
- **Reproductions run (read-only, scratchpad only):**
  - **#6176:** reproduced on 0544370f with the checkout's `.venv`. With
    `HOME=<x>/sub/../home`, `charter context` fails with "Expected normalized confined relative
    path". With `HOME=../home` it fails with "is not in the subpath".
  - **#6835:** regenerating the CLI reference at 0544370f gives a generated envelope that differs
    by one line wrap only.
- **Counts by disposition:**

  | Disposition | Count |
  |---|---|
  | keep | 47 |
  | narrow | 12 |
  | close completed | 4 |
  | close not planned | 2 |
  | supersede | 1 |
  | move | 1 |

  Priority changes are proposed on 24 open-staying issues (mostly P2→P3 deferrals, and P1→P2 where the item is loud and recoverable). No P0 is proposed. One issue (#6300) gets a
  p0-check flag; it is recommended to stay P2.

### Triage table

| # | title (≤60) | class | type cur→prop | prio cur→prop | milestone cur→prop | disposition | evidence / roadmap reason (≤40 words) | flags |
|---|---|---|---|---|---|---|---|---|

### Closures and supersessions

#### #648: close completed
- **Hosting:** the docsite is built and deployed with doc-kitty. #6938 (canary deploy and cutover)
  and #6943 (Retire DocFX) are closed as completed, and PR #8596 builds on doc-kitty 0.9.1.
- **Vision:** PR #8579 (Operation Alexandria) retired "the visions" and the product-line framing.
- **Roadmap:** lives in Wayfinder (`docs/plans/roadmap.md`).
- **Glossary:** has its own issue, #6940.
- **Draft comment:** "Closing as completed. The project docsite is hosted and published through
  doc-kitty: #6938 cut it over, #6943 retired DocFX, and #8596 now builds it on doc-kitty 0.9.1.
  Of the four content strands, Vision was retired from Core's docs by Operation Alexandria
  (#8579). The roadmap lives in Wayfinder. The glossary page continues in #6940. No
  static-site generator ships in the CLI. Nothing further is tracked here."

#### #3024: close completed
- **Scope:** narrowed on 12 Nov to three items: the fate of `docs/context/*.md`, the
  `generate_contextive_glossaries.py` repoint, and the empty `src/specify_cli/glossary/`.
- **Item 1, `docs/context`:** it is the Contextive source, read by `scripts/generate_contextive_glossaries.py`.
  A drift gate guards it: PR #8307, `Makefile:37`, and `ci-router.yml:1179`.
  Operation Alexandria (#8579) cut it down to the provider terms Core uses.
- **Item 2, the repoint:** not needed. The script already reads `docs/context`, the kept source.
- **Item 3, `src/specify_cli/glossary`:** absent on origin/main.
- **Destination:** the issue's target, the `internal` pack, is no longer pinned or loaded
  (operator decision 2026-12-17). The pack-artefact half was moved to open-packs#221.
- **Draft comment:** "Closing as completed. The narrowed scope is settled on `main`. `docs/context/`
  stays as the canonical glossary source that `generate_contextive_glossaries.py` reads, and CI
  gates it for drift (#8307). Operation Alexandria (#8579) trimmed it to the terms Core uses. The
  script needs no repoint. The empty `src/specify_cli/glossary/` directory is gone. The original
  destination, the internal pack, is no longer loaded by Core (17 Dec), and the pack authoring is
  tracked in open-packs#221."

#### #6835: close completed
- **Check:** at `0544370f`, running
  `python -m scripts.docs.build_cli_reference --output <tmp>` gives a generated envelope that
  differs from the committed `docs/api/cli-commands.md` by one wrapped line (L1797, the
  command-skills sentence). The 1,014 stale lines reported here are no longer there.
- **History:** the file was regenerated in 09fba177, 8ba0186a and 5a1ef6b5.
- **Guard:** the #7526 squad recorded the body as "accurate and protected by a parity test"
  (`tests/architectural/test_docs_cli_reference_parity.py`).
- **Not closed by this:** the stale "3.2" frontmatter description belongs to #7679.
- **Draft comment:** "Closing as completed. On `main` at `0544370f`, regenerating with
  `build_cli_reference` changes only a single wrapped line inside the generated envelope, so the
  22-command drift reported here has been regenerated away. The parity test guards it. The
  remaining '3.2' label in the page's frontmatter is part of #7679."

#### #8402: close completed
- **Decision:** the Operator ruled option (a) on 21 Dec, Op `01MAD6SJ`.
- **Deletion:** executed by PR #8579. It retired `docs/reports`, `docs/archive`, `docs/convergence`,
  the closed plans and 62 ADRs, listed in `docs/adr/RETIRED.md`. Only items that a gate, `src/` or
  an open issue reads were kept.
- **Redirects:** `legacy-redirects.json` was regenerated.
- **Remaining work:** the archive placement of ADRs and the changelog is #7676, as the ruling says.
  ADR status hygiene is #8407.
- **Draft comment:** "Closing as completed. The decision was taken on 21 Dec (option a), and the
  deletion half was carried out by Operation Alexandria (#8579). Superseded reports, archive,
  convergence and closed plans, plus 62 ADRs, are retired to Git history with redirects; what
  remains in the tree is what a gate, `src/` or an open issue still reads. The archive placement
  of ADRs and the changelog continues in #7676, and ADR status hygiene in #8407."

#### #425: supersede by #1676
- **Parent:** PRD #424 was hand-closed on 2026-09-05.
- **Overlap:** #425 is a native child of #1676. #1676's body carries the same
  structured-planning-data need.
- **Prior proposal:** Op 01MAD180 (21 Dec) already proposed folding #425 into #1676.
- **Direction:** under D8, artefact shape comes from the recorded Mission Type definition.
- **Keep #1676 open:** do not close it now. It is flagged cloud-kitty and waits for #8538 to land.
- **Draft comment:** "Closing as superseded by #1676. The parent PRD #424 is closed, and #1676
  carries the same need (planning data validated as structured content rather than scraped from
  Markdown). Under the definition-driven direction, the artefact schemas this issue would define
  come from the Mission Type definition recorded in each Mission. #1676 will be rescoped to that
  once the #8538 slices land."

#### #901: close not planned (needs the Operator)
- **Premise retired:** the issue's intended effect needs Core to load "only the doctrine relevant
  to the operation", record doctrine inclusion in the capsule, and enforce charter clauses. Since
  4.0.0, `spec-kitty dispatch` loads no governance by design (FR-015, `dispatch.py:59`), and
  governance is Charter's.
- **Children:** all 5 are closed (#4838, #4839, #4840, #4917, #5270).
- **Hosted visibility:** the Zeitgeist moments named in scope are retired (#6164; Team Kitty
  retired 25 Dec).
- **Where it would belong:** a front-door routing skill would be content for Open Packs, and the
  routing architecture is a Wayfinder matter.
- **Draft comment:** "Closing as not planned. This epic's design assumes Core selects and loads
  doctrine per operation and enforces charter clauses. Since 4.0.0 Core consumes governance from a
  Charter provider and `dispatch` deliberately loads none. Its delivered children (#4838, #4839,
  #4840, #4917, #5270) are closed, and the hosted visibility it planned is retired. A single
  `/spec-kitty` front door, if still wanted, would be a skill in Open Packs over Core's existing
  `dispatch`, with its routing architecture decided in Wayfinder."

#### #5122: close not planned
- **Children:** #706, #436 and #695 are closed. Only #1638 (Spec Kit import) is open.
- **Retired half:** the `--from-ticket` half depends on the tracker integration, retired by ADR
  2026-12-17-1.
- **Prior proposal:** Op 01MAD0GK offered "close the epic and keep #1638".
- **Draft comment:** "Closing as not planned. The ticket-intake half rested on the tracker
  integration, retired by ADR 2026-12-17-1, and the other children (#706, #436, #695) are closed.
  The one remaining slice, the non-destructive Spec Kit importer, continues on its own in #1638."

#### #5093: move to open-packs (needs the Operator; or close not planned)
- **Whose practice:** mission tracer files are a Standing Order of this repository's charter
  (project governance). They are not a Core product behaviour.
- **Conflict:** auto-seeding them in `mission create` and warning at `accept` puts project doctrine
  into Core. ADR-0007 forbids that ("no local resolution, defaults or fallbacks"). In the intended
  architecture, a seeded artefact or step comes from the Mission Type definition.
- **Already in Open Packs:** the procedure half is open-packs#232.
- **Draft comment:** "Moving to open-kitty/open-packs. Mission tracer files are a governance
  practice, not Core behaviour. Under ADR-0007, a Mission seeds an artefact because its recorded
  Mission Type definition declares it, not because Core hard-codes it. The procedure half is
  already open-packs#232. Recreated there as
  open-kitty/open-packs#<new> with this issue's body and a comment summary."

### Needs the Operator

1. **#901: close or keep the governed front-door epic.** Its doctrine-loading and
   charter-enforcement premise is retired and all its children are closed. Close not planned is
   recommended. If a front door is still wanted, decide its home: an Open Packs skill, or
   Wayfinder for the architecture.
2. **#5093: is mission-tracer seeding Core work at all?** Recommended: move to Open Packs
   (definition-supplied artefact). The alternative is close not planned in Core.
3. **#1746: who owns a machine-readable Mission summary?** The "mission card" overlaps the Mission
   Status Read API overview (spec-kitty-events) and the #8538 Events-facts rebuild. The answer
   decides whether #1746 and #1739 stay in Core. Downgrade P1→P2 in the meantime.
4. **#6940: is a published glossary still wanted?** Operation Alexandria retired both the glossary
   pages and `.kittify/glossaries/spec_kitty_core.yaml`. Either re-point #6940 to the Contextive
   output from `docs/context`, or close it.
5. **#637: does CLI-owned checklist state survive D8?** Checklists are now definition-supplied.
   Keep as a #1676 child until #8538 lands, then decide.
6. **#6300 (p0-check, recommend P2):** `agent decision verify` reports `clean` on a diverged
   index/log, which is a false-health signal. It does not reach P0, for three reasons: it is a
   diagnostic with no shipped accept/merge caller, `doctor decisions --json` reports
   `clean:false` as a workaround, and it is loud on the doctor surface. The Operator should
   confirm.

No milestone gap was found: every kept issue fits M11. The #8423 claim-stays-committed leg may
need an M3 split if it is confirmed.

### Clusters and duplicates

- **cluster:structured-authoring:** #1676 (epic, cloud-kitty), #425 (supersede), #637, #5065,
  #5072. All of it waits on the definition-driven rebuild (#8538).
- **cluster:one-pass-refusals:** #1149 (accept), #5731 (consolidate), #1801. One theme: report
  every blocker in one run.
- **cluster:json-fidelity (under #2720):** #3483, #4664, #5157, #6300.
- **cluster:consolidate-recovery:** #5291, #8423 (related #7359, #3936, #7880).
- **cluster:docsite (under #6100):**
  - delivered: #648, #8402;
  - remaining: #6940, #6941, #6942, #7489, #7676, #7682, #7684, #8407.
- **cluster:docsite-version (#7675):** #7679, #7680.
- **cluster:docs-refresh (#3891):** #7523–#7528, #6835 (close).
- **cluster:glossary:** #3024 (close), #6940.
- **cluster:mission-clarity:** #1746, #1739, #3947 (the #1746 child).
- **Duplicates:** none new. #1740–#1744 and #1733 were already folded into #1746.
- **Stale cross-org references:** #6941 and #7680 cite issues in the closing `spec-kitty` GitHub
  org (doc-kitty#343, #372; see #8585). They need repointing to open-kitty/doc-kitty.

### Label needs for the consistency session

- **Split halves to file:**
  - `home:events` for the overview half of #7629.
  - `home:open-packs` for the tasks-prompt half of #5719.
  There is no "split pending" marker other than `home:*`. Consider whether one is needed.
- **#648** carried `domain:dashboard` before the rescope (a 13 Oct comment notes `domain:docs` fits
  better). Its labels now show `domain:docs`. Nothing to do here; noted for completeness.
- **Retired-surface residue:**
  - #4414 and #1801 describe Team Kitty/Zeitgeist strands, retired 25 Dec, but carry no
    `legacy:hosted` label.
  - #5122's ticket half is tracker residue (`legacy:tracker`).
  The Operator should decide whether to apply legacy labels to partly-residue issues or to rely on
  body narrowing.
- **#8424** has a `[bug]` title on a Feature type, which is consistent with the tracker rule
  (capability ask). Labels are fine; consider dropping `[bug]` from the title.


## Batch I_M12

## Triage batch I_M12 — M12 "Maintainable core" (67 issues)

**Loaded.** Profile `planner-priti` from `/opt/spec-kitty-cli/lib/python3.13/site-packages/packs/built-in/agent_profiles/planner-priti.agent.yaml`. This is the available copy: no Charter provider is established in this repository, so `spec-kitty agent profile show` answers `CHARTER_PROVIDER_NOT_ESTABLISHED` and the profile was not served by a provider. Also loaded: the brief (`grounding.md`, binding), `data/milestones.md` (M12 disposition principles), the triage, milestone and M12-reading sections of `docs/development/how-to/manage-issue-tracker.md`, and the orchestrator addendum (a slice that has not landed means "supersede once #N lands", so keep and flag `cloud-kitty`; close only on evidence on origin/main or a merged PR). For every issue I read the full body and comments over GET, with the boilerplate "M12 disposition (Operator, 21 Dec 2026)" comment skipped because it is identical on all 67. Every claim that something is still live, or already gone, was checked against `origin/main` **0544370f** (a shallow clone, 50 commits, so I can't follow the removal history of deleted paths; I cite the merged PR instead). Nothing was written to GitHub.

**Counts by disposition.** keep 42 · narrow 12 · close completed 3 · close not planned 9 · supersede 1. That makes 67, with 13 closures in all. No P0 is proposed. `cloud-kitty` is flagged on 5 issues, each as "supersede once #8538 lands", with values left unchanged.

| # | title (≤60) | class | type cur→prop | prio cur→prop | milestone cur→prop | disposition | evidence / roadmap reason (≤40 words) | flags |
|---|---|---|---|---|---|---|---|---|

### Closures and supersessions

**#1059 (close not planned).** Evidence: Saving Grace (#8393) and the hosted-residue removal (#8576) deleted the bulk of the legacy, compat and shim surfaces the inventory would catalogue. The remaining "compat" seams are judged one at a time. The plan (a registry, a CI guard on words, doctor output) is replacement enforcement machinery, which the M12 disposition says not to introduce by default.
> Closing as not planned. Since this was filed, Core 4.0.0 deleted most of the legacy surfaces it would have inventoried: Saving Grace (#8393) and the hosted-residue removal (#8576). The proposed mechanism (a registry, a CI word guard and a doctor report) is new enforcement machinery, and M12's disposition is to delete unneeded compatibility code directly rather than catalogue it. A specific compat seam that still needs a decision should get its own issue naming the guarantee it protects.

**#1928 (supersede by #1932).** Evidence: 43 of 46 children are closed. The open children are #4304 (Sonar security, M8), #5084 and #5917. #5917 was made "the single home for strict-mypy debt" on 23 Dec. The epic's stated effect ("errors trend to zero", "only decrease") is a count target, and M12 says counts are not completion criteria.
> Superseded by #1932. Strict-mypy debt now has a single home in #5917, and the remaining children are re-parented: #4304 under M8, #5084 and #5917 under #1932. The "trend to zero" framing is a metric target, which the M12 disposition (21 Dec) says is not a completion criterion. The ruff and format gates stay in force as CI checks.

**#2730 (close not planned).** Evidence: the parent #2653 and Track 1 (#2729) both closed completed. The glossary carries the `primary` disambiguation (`docs/context/orchestration.md`). The remaining rename is internal symbols (`primary_feature_dir_for_mission`, `_canonicalize_primary_read_handle`) in `mission_runtime/resolution.py` and others, with no operator-visible effect.
> Closing as not planned and explicitly accepted under M12. Track 1 (#2729) and the parent (#2653) delivered the disambiguation where readers meet it: the glossary and prose. A bulk rename of about 490 internal occurrences would cost a high-risk bulk-edit Mission for no change in behaviour or operator experience (DIRECTIVE_056). Symbols can be renamed when their code is next changed for a real reason.

**#3154 (close not planned).** Evidence: the Operator retired Team Kitty on 25 Dec. #8576 (merged 2026-12-25) removed the hosted and TeamSpace residue, including the `teamspace-blocker` → `blocker` rename with no alias. `git grep -i teamspace origin/main -- src` returns one docstring line (`migration/mission_state.py:2039`). The issue depends on private Priivacy-ai/spec-kitty-saas#704 and events v7 workspace contracts.
> Closing as not planned. The Team Kitty product this rename targeted was retired (Operator, 25 Dec 2026), and #8576 deleted the hosted and TeamSpace residue from Core outright, with no alias. That is the "delete residue, do not rename" route already ruled here. The issue also depends on the private spec-kitty-saas repository, which is being wound down. Nothing in Core remains to migrate.

**#4793 (close not planned).** Evidence: the same as #3154. Also, the target term "Team Kitty / Zeitgeist" was retired (#6164), and #7389 removed `--teamspace-dry-run`. `triage:needs-revision` is resolved by closing.
> Closing as not planned. The canonical term this epic would rename to (Team Kitty) is retired. The TeamSpace residue it targeted was deleted by #8576 (the blocker gate renamed with no alias) and #7389 (the dry-run flag removed). Its only child, #3154, closes with it.

**#3446 (close not planned).** Evidence: `docs/contracts/contract-registry-schema.yaml:64` holds kinds `fallback_name` and `retired_literal` only. The handoff packet is governed by its ADR and `docs/contracts/handoff-packet-v1.md`, and is implemented in `intake/packet.py`.
> Closing as not planned. Adding a payload-contract kind would extend the registry schema, loader and doctor gate: new enforcement machinery, which M12 says not to introduce by default. `handoff-packet-v1` is already versioned and owned through its ADR and contract document. Reopen if a concrete failure shows the contract changing meaning under an unchanged version.

**#4363 (close not planned).** Evidence: the cited schema path `src/charter/offering/schemas/` is gone (#8393). The schema is now `src/specify_cli/assets/schemas/occurrence-map.schema.yaml`, with a canonical template beside it. Landed maps are immutable Mission history (C-004). The bulk-edit gate validates the active Mission's map.
> Closing as not planned. The landed occurrence maps are immutable records of past Missions, and the bulk-edit gate validates each Mission's own map when it runs. The real cost reported here was an agent copying an old map. That is now answered by the canonical template (`src/specify_cli/assets/templates/occurrence-map-template.yaml`) and the rule never to copy structure from older Missions. A validator over the historical corpus would be machinery protecting no live guarantee.

**#5041 (close completed).** Evidence: an Architect ruling comment on this issue (21 Dec 2026, Op `01MAD6SJ`) chose option (b), a kernel-owned output adapter. #2634 was re-scoped as its implementation.
> Closing as completed: the decision is made. The Architect ruled on 21 December 2026 for (b), a kernel-owned output adapter that non-CLI layers print through. The migration of the remaining `Console()` sites is tracked in #2634.

**#5064 (close completed).** Evidence: #7415 put ruff and mypy in the `dev` group. #8336 (merged 2026-12-18) makes the gates skip with a `uv sync` hint. Operator ruling #7760 made `uv sync --frozen --all-extras` the documented per-checkout install (CLAUDE.md, Commands), and it includes the `test` extra (pytest-cov, pytest-asyncio). `git grep radon origin/main -- src pyproject.toml` finds nothing, and the only hits are ADR/assessment prose.
> Closing as completed. One documented command, `uv sync --frozen --all-extras` (ruling #7760), now gives every tool the test suite uses, including ruff and mypy (#7415). The subprocess gates skip with a hint when a tool is missing (#8336). radon is not invoked by Core. Where a Mission Type's validation step text calls it, that belongs to the step definitions in Open Packs, not here.

**#5084 (close not planned).** Evidence: the parent tracker #5059 closed completed. It was based on one tracer item. The proposal is a new lint class over `is False` and `dict.get` patterns.
> Closing as not planned. A class-wide fail-open lint is new enforcement machinery, which M12 says not to add by default. A suggestive syntax pattern is not evidence of a failure. Specific fail-open defects continue to be filed and fixed where they are found (for example #2992).

**#5101 (close not planned).** Evidence: `src/specify_cli/runtime/migrate.py` (`classify_asset`, `filecmp.cmp`) does not exist on main. `src/doctrine/` (holding `sources/git_source.py`) was deleted by #8393. No importer of `_dirty_entries` or `_target_tree_paths` remains in src. I couldn't confirm the removal commits in the shallow clone.
> Closing as not planned: both subjects are gone. The duplicate byte-identity decision in `runtime/migrate.py` and the cross-package private reach from `doctrine/sources/git_source.py` were both removed with their modules in the 4.0.0 cleanup (Saving Grace, #8393).

**#5162 (close not planned).** Evidence: the issue is an unbounded, suite-wide rename and docstring sweep. The 21 Dec assessment said it was "mechanical, unbounded; needs slicing". DIRECTIVE_056 says not to undertake unrelated historical cleanup merely to demonstrate compliance.
> Closing as not planned. A suite-wide sweep of mission labels in existing tests is the unrelated historical cleanup DIRECTIVE_056 asks us not to do. Tests are cleaned when they are touched for a real change, under the campsite rule, and new tests should state the contract they guard.

**#8179 (close completed).** Evidence: `docs/adr/RETIRED.md` lists 2026-08-02-1 as retired to Git history (owner Charter; Wayfinder ADR-0007), via #8579 (merged 2026-12-26). #8195 (merged 2026-12-13) removed the kernel wheel manifest, and `src/kernel/pyproject.toml` is absent on main. `src/charter` and `src/doctrine` are absent. `tests/cross_cutting/packaging/test_packaging_safety.py` has no doctrine or kernel-wheel checks left.
> Closing as completed. Following the Architect's ruling here (21 Dec), ADR 2026-08-02-1 is retired to Git history (`docs/adr/RETIRED.md`, #8579). The dormant kernel wheel manifest and its packaging-test checks were removed (#8195), and the doctrine and charter packages no longer exist in Core.

### Needs the Operator

1. **Confirm the M12 "challenge the mechanism" closures**: #1059, #3446, #5084 (new enforcement machinery) and #2730 (accept the internal naming). These rest on the M12 disposition principles, not on delivered code.
2. **#1928**: retire the metric-framed epic in favour of #1932 and #5917, and re-parent #4304 to M8.
3. **#5497 (keep or retire the dead-symbol gate)** is now a blocking decision for #3508 (with contributor PR #8343 open) and #5200.
4. **#8538 supersession set** (#5629, #5735, #5737, #5841, #5842): confirm with Cloud Kitty that S3 and S5 replace these surfaces. Until then they stay open and unscheduled ("supersede once #8538 lands"). #3158, #2849 (item 2) and #7310 are adjacent but not flagged.
5. **#8390**: keep as deferred Core research, or close as input to Wayfinder (#124). This is still open from the 21 Dec triage.
6. **Priority reductions** on P1 maintenance items (#1868, #1928, #3042, #5251, #5475 to P2): none of them is a user-facing defect or a 4.0.0 gate.

### Clusters / duplicates

- **cluster:git-runner**: #5475 (umbrella), with #7218 and #7717 as sub-scopes (make them sub-issues), plus #5857, #5859, #7823 and #7269.
- **cluster:ratchets**: #5145, #5147, #5149, #5198 and #5200. All are read under #5198's 23 Dec narrowing: correct or retire before strengthening. Linked to #5497.
- **cluster:feature-terminology**: #2964 (the family) and #3042 (the author-facing slice).
- **cluster:seams**: #1868 (umbrella), with #2907, #5630, #2634 and #3446.
- **cluster:8538-supersede**: #5629, #5735, #5737, #5841 and #5842 (the paired runtime_bridge Mission).
- **Team Kitty pair**: #4793 is the parent of #3154. Both close together.
- **Decision → implementation**: #5041 (decided) → #2634.
- I found no exact duplicates.

### Label needs for the consistency session

- `domain:charter` sits on #3042, #4363 and #5917, but `src/charter` is deleted. The label now means nothing in Core's code-domain axis. Decide whether it maps to the provider seam or is retired, and re-domain those issues (#3042 → runtime; #5917 → several domains).
- `triage:needs-revision` on #4793 and #5162 is resolved by closing them.
- No label marks "supersede once an in-flight umbrella lands" (#8538). Consider a shared, cross-repo way to mark this (for example `triage:needs-decision` plus a link), rather than an ad hoc flag.
- `status:ready` set by the Sep "[groom]" bot on items now narrowed (for example #3154) may be stale. Check it when the closures are applied.


---

# Appendix B: opposed review (reviewer-renata)

## Opposed review of the triage squad's proposals (reviewer-renata)

Profile: reviewer-renata, read from the file copy `/opt/spec-kitty-cli/lib/python3.13/site-packages/packs/built-in/agent_profiles/reviewer-renata.agent.yaml`. The Charter provider is not established, so `spec-kitty agent profile show` could not serve it. Grounding: scratchpad `grounding.md`. Baseline: origin/main 0544370f in /home/user/spec-kitty. The local clone is shallow (50 commits), so ancestry was checked with the compare API: #8565 (S1) is an ancestor of main, and S1b/S2b/S4/S5 are not landed. Every GitHub call was a GET. open-kitty/open-packs and spec-kitty-charter were not reachable from this session (HTTP 403), so claims about their contents are unverified.

Verdict key: **uphold** = the proposal stands on the evidence given, or on stronger evidence I added; **amend** = the disposition is close to right but the evidence, wording or scope must change; **reject** = do not apply.


### 1. Close, supersede and move proposals (all 90 rows of closures.tsv)

| # | squad proposal | verdict | corrected disposition | evidence |
|---|---|---|---|---|
| 135 | close not planned (P1=) | amend | close not planned, Operator decision; P1 is wrong in any case | Orphan-branch proposal is undelivered (07-04 adversarial check refused closure for that reason). Real ground for not-planned is design, not silence: PRIMARY artifacts land on the target by design once consolidate records the landing (placement seam, ADR 2026-11-06-3) and the default squash landing gives one commit, which answers the "log spam" complaint. Cite that, not "reporter silent". |
| 425 | supersede by #1676 (P1→P3) | uphold | supersede by #1676 | #424 closed; #1676 open; 21 Dec clean-out already proposed folding. |
| 648 | close completed (P1→—) | uphold | close completed (glossary to #6940) | #8596/#6943 merged; #6940 open for glossary; vision/roadmap retired or moved to Wayfinder. |
| 901 | close not planned (P3=) | uphold | close not planned | All children closed; doctrine-loading/charter-clause/synthesizer effects retired with governance; `dispatch` is the lightweight front door. |
| 957 | supersede once #8538 S5 lands (P1→P3) | amend | stays open; revert P1→P3 (Cloud Kitty-flagged) | The disposition is fine. The priority change breaks the Cloud Kitty rule: give the current value, do not re-prioritise. |
| 1059 | close not planned (P3=) | uphold | close not planned (M12: accepted) | Proposal is pure mechanism (registry, CI guard, doctor). M12 disposition (Operator 21 Dec) permits retire/accept and "no replacement enforcement by default". Legacy surfaces largely deleted: one hidden `--feature` left (`__init__.py:379`). |
| 1928 | supersede by #1932 (P1→P2) | uphold | supersede by #1932, re-parent #4304/#5084/#5917 | #1932 open; epic target is a metric (M12 rules out). |
| 2400 | supersede by #2093 (P1=) | amend | close (profile half retired with governance; metadata half delivered by #2684/#2816), not "supersede by #2093" | #2093 is itself closable: its question was answered by the 05 Jul architect ruling and its dynamic half shipped (#2684, #2816 closed completed); residue is #2849. Superseding #2400 by an issue that should close is circular. If the Operator keeps #2093 open as an S5 pointer, superseding is acceptable. |
| 2535 | supersede once #8538 S1b lands (P1→(leave)) | uphold | stays open now (supersede when the slice lands) | Not closed now, which is correct: the slice has not landed. |
| 2539 | supersede once #8538 S1b lands (P2→(leave)) | uphold | stays open now (supersede when the slice lands) | Not closed now, which is correct: the slice has not landed. |
| 2540 | supersede once #8538 S1b lands (P1→(leave)) | uphold | stays open now (supersede when the slice lands) | Not closed now, which is correct: the slice has not landed. |
| 2617 | close completed (P1=) | uphold | close completed | Confirmed: `MigrationRegistry.get_applicable` (registry.py:86ff) selects by ledger-diff and discards `from_version`; a same-version build with a new migration selects it. Surface repair on same-version runs per upgrade.py:2885 (not re-run). |
| 2730 | close not planned (P3=) | uphold | close not planned (M12: accepted) | Parent #2653 and Track 1 #2729 closed; internal rename with no operator effect. |
| 2744 | keep; supersede once #8538 S4 lands (P2=) | uphold | stays open now (supersede when the slice lands) | Not closed now, which is correct: the slice has not landed. |
| 2788 | close not planned (P2→—) | uphold | close not planned | No consumer; #956 closed; external readers use the Read API (events) boundary. Alternative: move home:events. |
| 2789 | move home:events (P3=) | uphold | move home:events | Journal cursor belongs with the read service. |
| 2819 | supersede once #8538 S2b/S5 lands (P2→P3) | amend | stays open; revert P2→P3 (Cloud Kitty-flagged) | Same Cloud Kitty rule as #957. |
| 2889 | keep; supersede once #8538 S4 lands (P3=) | uphold | stays open now (supersede when the slice lands) | Not closed now, which is correct: the slice has not landed. |
| 2961 | supersede by #3996 (P1=) | uphold | supersede by #3996 | B1 verified delivered: skills cite `kitty-specs/<slug>/retrospective.yaml` (mission-review SKILL.md:43, implement-review :900). #3996 open, covers the baseline anchor. |
| 3024 | close completed (P2→—) | uphold | close completed | `src/specify_cli/glossary` absent; docs/context kept and gated (PR #8307 merged; Makefile:37). Decision is de facto; say so in the comment. |
| 3047 | close not planned (P1→—) | amend | close: completed in part, not planned in part | Better evidence than the squad gave: the prerelease-aware update checker is delivered (`core/channel.py`, `SPEC_KITTY_PRERELEASE`, `upgrade_probe.py:147`), and rc-tolerant migration chains are answered by ledger-diff selection. Only the automatic cadence is not planned (Operator cuts tags). Note the 21 Dec assessment said the checker was missing; it is not. |
| 3048 | close completed (P2=) | uphold | close completed | PR #8045 merged 10 Dec; squad repro on 0544370f (not re-run by me). |
| 3056 | move (home:charter) (P2=) | uphold | move home:charter | RETIRED.md row for ADR 2026-07-28-1 names Charter as owner (verified). |
| 3071 | close not planned (P2=) | uphold | close not planned | Deferral premise reversed (14 Sep comment). |
| 3154 | close not planned (P1→—) | uphold | close not planned | One `teamspace` hit left in src (mission_state.py); Team Kitty retired 25 Dec; depends on a private repo. |
| 3416 | supersede once #8538 S1b lands (P2→(leave)) | uphold | stays open now (supersede when the slice lands) | Not closed now, which is correct: the slice has not landed. |
| 3417 | supersede once #8538 S1b lands (P2→(leave)) | uphold | stays open now (supersede when the slice lands) | Not closed now, which is correct: the slice has not landed. |
| 3419 | supersede once #8538 S1b lands (P2→(leave)) | uphold | stays open now (supersede when the slice lands) | Not closed now, which is correct: the slice has not landed. |
| 3420 | supersede by #8538 (now) (P2→—) | uphold | supersede by #8538 now | `MissionStepContract` absent in src; `review/gate_bindings.py` is the interim constant. Rests on landed work (#8565 is an ancestor of main: compare API 50 ahead / 0 behind). Cloud-Kitty-flagged: closing is a disposition, not a re-prioritisation, but give Cloud Kitty notice. |
| 3421 | supersede once #8538 S1b lands (P2→(leave)) | uphold | stays open now (supersede when the slice lands) | Not closed now, which is correct: the slice has not landed. |
| 3445 | supersede by #8358 (P3→—) | uphold | supersede by #8358 | #8358 open; Operator ruling on #8387 puts the rule change there. |
| 3446 | close not planned (P3=) | uphold | close not planned (M12) | Registry, loader and handoff contract exist; extending the registry is bookkeeping with no guarantee anyone relies on. Weak but acceptable. |
| 3451 | close completed (P2→—) | amend | close completed, citing #7571 | Stronger evidence: the 12 Nov reproduction (+2 when the reviewer writes a cycle) names #7571 as the cause, and #7571 is closed completed. The +1 pin test exists. |
| 3532 | supersede once #8538 S5 lands (P2=) | uphold | stays open now (supersede when the slice lands) | Not closed now, which is correct: the slice has not landed. |
| 3652 | supersede by #8255 (P1=) | uphold | supersede by #8255 | #8255 body names "every command run from a non-git directory under `$HOME`" (case 4); destructive upgrade now refuses. |
| 3926 | close completed (P1=) | amend | close completed, after naming the residuals | #4378 merged and its test exists. A 1 Oct report (zohar) shows the teardown failing again with no recovery; `cleanup_started` (FR-035, phase_teardown.py:1470, consolidate.py:638) now sends a resumed run straight to cleanup, which answers it. The three residuals of the 15 Sep de-escalation (mission_number bake, husk detection, retrospective isolation) are not verified: list them as accepted or filed in the closing comment. |
| 3943 | supersede by #3966 (P1=) | uphold | supersede by #3966 | Mission-declared verification against the merge candidate covers it. |
| 3959 | close not planned (P2→P3) | uphold | close not planned | Stronger reason than the squad gave: the shared test venv is `pip install -e REPO_ROOT` (tests/conftest.py:1140). Sharing it across worktrees gives a lane subprocess another checkout's source, the #7760 hazard. |
| 4363 | close not planned (P3=) | uphold | close not planned | Schema and canonical template exist under assets/; landed maps are history. |
| 4625 | close completed (P2=) | uphold | close completed | Create mints a topic branch by default (`topology_source`, mission_creation.py); `--commit-to-target` is the explicit opt-in; charter-commit flow gone. Both commands now refuse direct writes to a protected target unless opted in. |
| 4793 | close not planned (P1→—) | uphold | close not planned | Same as #3154. |
| 4802 | close not planned (P2→—) | uphold | close not planned (or completed) | API leg removed (#8578); 26 Dec comment itself says closeable; `blocking=False` at merge_gates.py:193/199 is now harmless because CLI consolidate checks terminal readiness first. |
| 4824 | close not planned (P3=) | uphold | close not planned | Stale pre-Convergence facts; low value. |
| 4902 | close not planned (P1=) | uphold | close not planned (cannot reproduce) | Same-day comment: rc4 installs fine on Windows 11; diagnosed failure #4923 closed completed. Say "reopen with output". |
| 5041 | close completed (P2→—) | uphold | close completed | Architect ruling (b), 21 Dec; implementation is #2634 (open). |
| 5052 | close completed (P2=) | amend | close as no longer reproducing (acceptance clause 1 met), not "completed" | Weekly perf job 2026-12-20 (job 156055867758): 124 passed, 1 skipped, including this `@pytest.mark.performance` test, still at budget 2.0 s (test_doctor_ops.py:588). No fixing commit and no root cause: the second acceptance clause is unmet. The closing comment should say so. |
| 5053 | close not planned (P2=) | amend | close completed: the disposition is now recorded | The acceptance asks for a recorded direction "or a documented permanent REFUSE". The strict xfail reason (test_reconciliation.py:2271ff) now records "soundly unfixable" and #7626 (closed completed) delivered item 2. This is acceptance met, not "not planned". The issue is the Operator-named live tracker (27 Sep), so say the tracker closes because the residual is accepted. |
| 5064 | close completed (P3=) | uphold | close completed (radon note: home:open-packs) | ruff/mypy in dev group (#7415); skip hints (#8336); radon is Mission Type step text. |
| 5075 | close not planned (P3=) | amend | split: close the CI-lane half not planned (ADR 2026-04-20-1, Accepted); open a small Task to delete the two dead `_3115` plugins | The 26 Sep triage explicitly asked for an Operator decision. The ADR covers the lane half. The two plugins whose targets are gone (`test_saas_client.py`, `test_sync_status_per_project_3030.py`, both absent) are still in `scripts/mutants/`. "Campsite work" with no home loses them. |
| 5084 | close not planned (P3=) | uphold | close not planned (M12) | New lint class; parent closed; M12 no enforcement by default. |
| 5093 | move (home:open-packs) (P3=) | uphold | move home:open-packs (Operator) | Tracer seeding is doctrine-shaped (ADR-0007). Flagged needs-operator already. |
| 5101 | close not planned (P3=) | uphold | close not planned | Subjects absent on main (not re-verified beyond squad). |
| 5122 | close not planned (P2→—) | uphold | close not planned; keep #1638 | #1638 open; tracker half retired; 21 Dec note proposed exactly this. |
| 5162 | close not planned (P3=) | uphold | close not planned | Unbounded sweep; campsite rule. |
| 5193 | move (home:open-packs) (P1→P3) | uphold | move home:open-packs (or close not planned) | RETIRED.md:68 names Open Packs as owner (verified). The first pass's close-not-planned is equally valid; Core has nothing left. |
| 5211 | supersede by #8565 (now) (P2→—) | uphold | supersede by #8565 now | #8565 merged and on main; prompts are authored upstream. |
| 5225 | close completed (P2=) | uphold | close completed | Squad repro on 0544370f; `UPGRADE_IN_WORKTREE` refusal with a remedy is deliberate. |
| 5351 | close not planned (P2→P3) | amend | close not planned only as an Operator decision | The issue was narrowed (23 Dec) to "decide on PT018". The squad supplies the decision; nobody has made it. Present it as a recommendation for the Operator to rule, not as an existing ruling. |
| 5528 | supersede once #8538 S5 lands (P1→(leave)) | uphold | stays open now (supersede when the slice lands) | Not closed now, which is correct: the slice has not landed. |
| 5553 | close not planned (P2→P3) | amend | close completed (verified live), not "not planned" | Positive evidence found: CI Aggregate runs 52013166488 (#8596, head 67de429c) and 51956596877 (#8585, head fd94daea) re-pointed `SOURCE_RUN_ID` from the triggering CI Modules run to an earlier green run of the same head and concluded success. That is the live skip-if-green re-point the issue asked to observe. 51782321854 re-pointed and failed: check its cause before closing. |
| 5797 | close completed (P2=) | uphold | close completed | Children #5669, #5310, #5670 closed; #4898 open under #2017. |
| 6117 | supersede once #8538 S5 lands (P1→(leave)) | uphold | stays open now (supersede when the slice lands) | Not closed now, which is correct: the slice has not landed. |
| 6166 | close completed (P1=) | uphold | close completed, re-parent #8135 and #8204 to #4437 | All recorded children closed incl. decision #6175; two open children must move first. |
| 6195 | supersede once #8538 S5 lands (P2→(leave)) | uphold | stays open now (supersede when the slice lands) | Not closed now, which is correct: the slice has not landed. |
| 6411 | close completed (P2→—) | uphold | close completed | #6425 pin; children closed. |
| 6412 | supersede once #8581 (S1b) lands (P2→(leave)) | uphold | stays open now (supersede when the slice lands) | Not closed now, which is correct: the slice has not landed. |
| 6446 | close not planned (P2→—) | uphold | close not planned | No production trigger; Operator blocked it 27 Oct; services-only writes. Track the dead emitter path under M12. |
| 6469 | narrow or close not planned (P1→P3) | reject | narrow (in-repo scope, P3); do not close | The Operator ruling of 19 Oct gives a concrete in-repo scope: an indexable public location for the canonical skills (now `src/specify_cli/assets/skills/`, not deleted, just moved), keeping test-only SKILL.md out of any index, and documenting the install command. Only the path moved. That is operator-facing distribution. Narrow and re-anchor; do not close. |
| 6608 | supersede once #8538 S5 lands (P1→(leave)) | uphold | stays open now (supersede when the slice lands) | Not closed now, which is correct: the slice has not landed. |
| 6835 | close completed (P2→—) | uphold | close completed | Parity test exists (tests/architectural/test_docs_cli_reference_parity.py); squad regeneration shows a one-line diff. |
| 7113 | close completed (P2=) | uphold | close completed | SonarCloud `spec-kitty_spec-kitty` new_reliability_rating = 1.0 (A), queried 27 Dec. Overall reliability_rating is 4.0 (D), which is outside this issue. |
| 7482 | supersede once #8538 S5 lands (P2→(leave)) | uphold | stays open now (supersede when the slice lands) | Not closed now, which is correct: the slice has not landed. |
| 7731 | close completed (P3=) | uphold | close completed (dup of #7723) | `runtime/doctor.py:198 find_old_root_leftovers` present; #7723 closed completed. |
| 7821 | move (home:open-packs) (P3=) | uphold | move home:open-packs (Operator, Cloud Kitty notified) | Withdraw edge is authored-lifecycle content; S1 executes declared edges. |
| 7858 | close not planned (P3=) | uphold | close not planned (accepted limitation) | Counterflow 9 Dec "Accept this proportionate limitation" is an explicit acceptance. Low reach. |
| 7958 | supersede by #4232 (P2→—) | uphold | supersede by #4232 | #4232 open and narrowed. |
| 7968 | supersede once #8581 (S1b) lands (P2→(leave)) | uphold | stays open now (supersede when the slice lands) | Not closed now, which is correct: the slice has not landed. |
| 8060 | close completed (P3=) | uphold | close completed | `ADVISORY_JOB_NAMES = frozenset()` at router_gate.py:62 (verified). |
| 8087 | close not planned (P3→—) | uphold | close not planned | Core pins no pack. |
| 8177 | supersede once #8538 S1b lands (P3=) | uphold | stays open now (supersede when the slice lands) | Not closed now, which is correct: the slice has not landed. |
| 8179 | close completed (P3=) | uphold | close completed | `src/kernel/pyproject.toml` absent (verified). |
| 8200 | close completed (P3=) | uphold | close completed | Option 1 delivered in docs (not re-verified). |
| 8379 | supersede by #8538 (now) (P3=) | uphold | supersede by #8538 now | #8538 is the commissioned undertaking; S1 landed. |
| 8402 | close completed (P2→—) | uphold | close completed | #8579 executed the ruling. |
| 8447 | keep; supersede once #8538 S1b lands (P2=) | uphold | stays open now (supersede when the slice lands) | Not closed now, which is correct: the slice has not landed. |
| 8512 | move home:open-packs (none→P3) | uphold | move home:open-packs (or close completed if open-packs is fixed) | Core ships no step prompt. Could not read open-packs from this session. The first pass says open-packs@17607db is already fixed; Core's own test pin (tests/_support/fixtures/open_packs/138e9173…/tasks.prompt.md:203) still carries the old `docs/` text. If 17607db holds, close completed. |
| 8575 | close completed (none→—) | uphold | close completed | debrief-styleguide.md:123 names DINish and JetBrains Mono; no Falling Sky/Swansea left (verified). The first pass's keep read older text. |
| 8589 | close completed (none→—) | uphold | close completed (dup of #8525) | #8525 closed completed. |
| 8591 | close completed (none→—) | uphold | close completed; relevance is Charter's | On main, dispatch loads no governance and Core no longer reads charter.md, so the reported 30 inlined directives cannot come from Core. charter#768 not verifiable from here. |
| 8592 | close completed (none→—) | uphold | close completed | No writer of `.kittify/events/` on main; only a reader (`_events_tail_logs.py:115`, comment cites the deleted `src/glossary/events.py`) and `state/contract.py:422`. Note this as M12 residue: the `glossary` tail kind reads a log nothing writes. |

Counts over the 90 rows: uphold 77, amend 12, reject 1. Of the uphold rows, 19 are "once … lands" rows that rightly stay open now (21 such rows in all; #957 and #2819 are amended for their priority change).


### 2. Disagreements between the squad and the first pass (all 86 rows of disagree.tsv)

| # | squad proposal | verdict | corrected disposition | evidence |
|---|---|---|---|---|
| 425 | squad: supersede / first pass: keep | uphold | squad |  |
| 896 | squad: keep / first pass: close-not-planned | uphold | squad (keep, deferred) | Custom modes and approval defaults do not depend on the withdrawn orchestrator/MCP. Drop the private planning#2651 dependency. |
| 901 | squad: close not planned / first pass: defer | uphold | squad | See closures table. |
| 1059 | squad: close not planned / first pass: defer | uphold | squad | See closures table. |
| 1928 | squad: supersede / first pass: narrow | uphold | squad | Supersede and re-parent is narrower than "narrow". |
| 2093 | squad: keep / first pass: close-completed | reject | first pass (close completed) | The 05 Jul ruling answered the question; #2684 and #2816 are closed completed; residue is #2849. The squad's "remaining half is S5" rests on unlanded work. Flagged cloud-kitty: Operator decides. |
| 2400 | squad: supersede / first pass: narrow | amend | neither (amend) | See closures table. |
| 2617 | squad: close completed / first pass: keep | uphold | squad | Ledger-diff verified (registry.py). |
| 2644 | squad: keep / first pass: supersede-by:#8538 | uphold | squad (keep) | Live defect on main; S2b is not landed. |
| 2730 | squad: close not planned / first pass: defer | uphold | squad | See closures table. |
| 2744 | squad: supersede / first pass: keep | uphold | no conflict | Squad keeps it until S4 lands. |
| 2849 | squad: narrow / first pass: close-not-planned | uphold | squad (narrow) | The 25 Dec ruling governs post-S1b Missions; S1b is not landed. Note: the squad set P2→P3 while its own evidence ties item 2 to #8538. Check the Cloud Kitty rule. |
| 2889 | squad: supersede / first pass: keep | uphold | no conflict | Kept until S4. |
| 2961 | squad: supersede / first pass: narrow | uphold | squad | B1 delivered; B2 is #3996. |
| 3020 | squad: narrow / first pass: close-not-planned | uphold | squad (narrow) | First-pass close rests on #8581 (unlanded). |
| 3024 | squad: close completed / first pass: keep | uphold | squad | See closures table. |
| 3047 | squad: close not planned / first pass: narrow | amend | squad (amended) | Update checker delivered; cadence not planned. |
| 3158 | squad: keep / first pass: close-not-planned | uphold | squad (keep, P3) | First-pass close rests on S1b deletion (unlanded). Low stakes. |
| 3446 | squad: close not planned / first pass: keep | uphold | squad | M12. |
| 3532 | squad: supersede / first pass: keep | uphold | no conflict | Kept until S5. |
| 3652 | squad: supersede / first pass: keep | uphold | squad | #8255 case 4 covers $HOME. |
| 3943 | squad: supersede / first pass: keep | uphold | squad | #3966. |
| 3959 | squad: close not planned / first pass: keep | uphold | squad | Editable install of REPO_ROOT. |
| 4363 | squad: close not planned / first pass: keep | uphold | squad |  |
| 4414 | squad: narrow / first pass: close-completed | uphold | squad (narrow), low confidence | No `spec-kitty setup` on main, so the guided local setup the epic names is not shown delivered. Closing as completed needs evidence that the children delivered the guided flow. |
| 4625 | squad: close completed / first pass: keep | uphold | squad | Topic branch by default. |
| 4802 | squad: close not planned / first pass: narrow | uphold | squad | API leg removed. |
| 4815 | squad: keep / first pass: close-not-planned | uphold | squad (keep P3) | A snapshot-schema lift, not a lifecycle recording; the ruling does not plainly cover it. |
| 4818 | squad: keep / first pass: supersede-by:#8538 | uphold | squad | Live guard; S5 unlanded. |
| 4937 | squad: keep / first pass: close-completed | reject | first pass (close completed), squad rejected | Both refusal paths are `RefuseExit1` guards (`_guard_*` in tasks_transition_core.py) and the shell raises `typer.Exit(1)` (tasks_move_task.py:2278-2283). The squad's P2→P1 rests on "not re-run". Not a P0. Run one repro before closing. |
| 4963 | squad: keep / first pass: close-not-planned | uphold | squad (keep P1) | A shipped standalone command that corrupts state. The ruling is future-facing. A cleaner fix may be to delete the below-floor command. |
| 5052 | squad: close completed / first pass: keep | amend | squad (amended) | See closures table. |
| 5053 | squad: close not planned / first pass: keep | amend | squad (amended) | See closures table. |
| 5064 | squad: close completed / first pass: narrow | uphold | squad |  |
| 5069 | squad: narrow / first pass: supersede-by:#8538 | uphold | squad (narrow) | First pass rests on unlanded #8538. |
| 5075 | squad: close not planned / first pass: decide | amend | neither (split) | See closures table. |
| 5084 | squad: close not planned / first pass: defer | uphold | squad |  |
| 5154 | squad: keep / first pass: close-not-planned | uphold | squad (keep) | Live code; ruling is future-facing. |
| 5162 | squad: close not planned / first pass: defer | uphold | squad |  |
| 5193 | squad: move / first pass: close-not-planned | uphold | either | Move and close-not-planned both end Core's copy. |
| 5211 | squad: supersede / first pass: move-home:charter | uphold | squad | #8565 landed. |
| 5225 | squad: close completed / first pass: keep | uphold | squad | Repro. |
| 5246 | squad: keep / first pass: supersede-by:#8538 | uphold | squad | Live; S1b unlanded. |
| 5327 | squad: keep / first pass: close-not-planned | uphold | squad | Live salvage route for rc5-era Missions; Events persistence not landed. |
| 5351 | squad: close not planned / first pass: keep | uphold | squad (as Operator recommendation) |  |
| 5528 | squad: supersede / first pass: keep | uphold | no conflict | Kept until S5. |
| 5553 | squad: close not planned / first pass: keep | amend | squad's close, corrected to completed | Live re-point observed. |
| 5629 | squad: keep / first pass: close-not-planned | uphold | squad (keep, supersede on landing) | Debt in code #8538 deletes; do not close on unlanded work, and do not schedule. |
| 5701 | squad: keep / first pass: supersede-by:#8538 | uphold | squad |  |
| 5702 | squad: keep / first pass: supersede-by:#8538 | uphold | squad |  |
| 5735 | squad: keep / first pass: close-not-planned | uphold | squad |  |
| 5737 | squad: keep / first pass: close-not-planned | uphold | squad |  |
| 5763 | squad: keep / first pass: supersede-by:#8538 | uphold | squad |  |
| 5794 | squad: keep / first pass: supersede-by:#8538 | uphold | squad | Multi-hop partial commit then failure is a live defect. |
| 5841 | squad: keep / first pass: close-not-planned | reject | first pass (close), squad rejected | `runtime_bridge_composition` no longer exists in src/runtime/next/ (only docstring mentions in runtime_bridge_cores.py and decision_mapping.py). runtime_bridge_io now defers only to runtime_bridge_engine, and engine does not import io, so the cycle is gone. The squad's "Live on main" is wrong. Close completed; the paired DAG-gate half falls under M12 (no new enforcement by default). |
| 5842 | squad: keep / first pass: close-not-planned | uphold | squad |  |
| 5850 | squad: keep / first pass: close-not-planned | uphold | squad |  |
| 5857 | squad: keep / first pass: close-not-planned | uphold | squad |  |
| 5995 | squad: narrow / first pass: close-not-planned | uphold | squad (narrow) |  |
| 6117 | squad: supersede / first pass: keep | uphold | no conflict |  |
| 6166 | squad: close completed / first pass: keep | uphold | squad | Re-parent the two open children first. |
| 6195 | squad: supersede / first pass: keep | uphold | no conflict |  |
| 6469 | squad: close not planned / first pass: defer | amend | neither: narrow, do not close | See closures table. |
| 6608 | squad: supersede / first pass: keep | uphold | no conflict |  |
| 7113 | squad: close completed / first pass: narrow | uphold | squad | Sonar A on new code. |
| 7185 | squad: keep / first pass: close-not-planned | reject | first pass (close not planned) | Not recurring on open-kitty: the first pass counted 36/40 successes and 0 failures. Reopen on recurrence. |
| 7218 | squad: keep / first pass: supersede-by:#5475 | uphold | either | Make it a sub-issue of #5475 (squad) or supersede it (first pass). One home either way. |
| 7256 | squad: keep / first pass: close-not-planned | reject | first pass (close not planned) | Single external transient (5 Nov, old org), no recurrence, no Core fix. |
| 7259 | squad: keep / first pass: close-not-planned | uphold | squad (keep P3) | The first pass itself notes unexplained sonar.yml failures 15-24 Dec. Check those before closing. |
| 7482 | squad: supersede / first pass: keep | uphold | no conflict |  |
| 7496 | squad: keep / first pass: close-not-planned | reject | first pass (close not planned), moderate | The four target states are below the 3.2.7 floor (upgrade/floor.py); #5470/#5934 closed by #8393. The squad's own note says "may now be moot". Re-file only for a reachable state. |
| 7543 | squad: narrow / first pass: close-not-planned | uphold | squad (narrow) | Equivalent. |
| 7563 | squad: keep / first pass: close-not-planned | uphold | squad |  |
| 7731 | squad: close completed / first pass: keep | uphold | squad | Delivered by #7723. |
| 7858 | squad: close not planned / first pass: keep | uphold | squad | Accepted limitation. |
| 7877 | squad: keep / first pass: close-not-planned | uphold | squad |  |
| 7884 | squad: keep / first pass: supersede-by:#8282 | reject | first pass (supersede by #8282) | The 21 Dec triage on #8282 says "Same cause as #7884 … One fix closes both". That is a supersession, not a sibling. |
| 7892 | squad: keep / first pass: close-not-planned | uphold | squad |  |
| 7912 | squad: keep / first pass: close-not-planned | reject | first pass (close not planned) | Seen once, retry works, never reproduced. A repro-needed transient with no reproduction does not need to stay open. |
| 7935 | squad: keep / first pass: close-not-planned | reject | first pass (close not planned) | The body says "keep this open only as a record"; the residual is already recorded in the `unproven_coord_window_base` docstring on main. A record-only issue is a proxy (DIRECTIVE_056). |
| 8447 | squad: supersede / first pass: keep | uphold | no conflict |  |
| 8461 | squad: keep / first pass: close-completed | uphold | squad (keep), Operator | The 22 Dec ruling "Guide warning + issue" can be read as wanting the issue as the standing record. The Operator decides. |
| 8512 | squad: move / first pass: close-completed | uphold | either | See closures table. |
| 8575 | squad: close completed / first pass: keep | uphold | squad | Verified. |
| 8591 | squad: close completed / first pass: narrow | uphold | squad |  |
| 8592 | squad: close completed / first pass: narrow | uphold | squad | No writer on main. |

Counts over the 86 rows: amend 7, reject 9, uphold 70. Here "reject" means the first pass is right and the squad is not.

### 3. Priority

#### Live P0s that gate M2
- **#5458: P0 upheld. It still reproduces.** Nightly run 51931559759 (26 Dec, head e1c44be4), job "Open-P0 reproductions": `test_owned_wp_without_implementation_cannot_reach_approved_through_in_review` FAILED. A hollow WP reaches `approved` (`--to in_review` rc=0, `--to approved` rc=0).
- **#5464: P0 upheld. It still reproduces** in the same run: all three parametrisations of `test_accepted_mission_cannot_land_code_that_violates_its_negative_invariant` FAILED (accept exits 0, consolidate lands the forbidden code, and the matrix says `confirmed_absent`).
- Both are false-success defects. The Operator deferred both to Undertaking II on 22 Dec, but M2's gate is "no open P0 Bug", so the two positions conflict. Only the Operator can resolve it, either by fixing before 4.0.0 or by an explicit gate exception. The squad flags this correctly.

#### The four nightly P0→P1 downgrades
I uphold all four as test defects: the product behaviour is the deliberate change, and the test was not updated. In each case the nightly closes the issue when it goes green, so the priority mostly changes routing.
- **#8572 / #8573:** PR #8548 (merged) deliberately made pip hints carry `--pre`, to follow the documented install route, and changed the action to `prompt`. The three `test_upgrade_command.py` assertions are stale, and the directory is out-of-matrix, so PR CI never ran them. One product risk to note: a hint of `pip install --upgrade --pre` sends a user on stable onto release candidates after GA. Review that choice at 4.0.0 GA; it is not a reason to keep P0.
- **#8582:** PR #8571 (merged, closes #8566) deliberately keeps a surviving coordination worktree on `--abort`. The nightly-only test still asserts removal. This is a test defect.
- **#8488:** every scenario fails building the fixture at `agent mission create … --topology lanes_with_coord` without `--mission-type`, which is now refused by design. I uphold P1, not lower: all 41 acceptance BDD scenarios are blind, so the acceptance safety net for consolidation and review is off on every OS until the fixture passes a type.
- Hygiene: these are test defects filed as Type Bug by automation. Raise label/type consistency for the cross-repo label session; do not re-type here.

#### P0 candidates
| # | squad | my verdict | why |
|---|---|---|---|
| 5677 | P1, narrow | P1 upheld | The overwrite of DERIVED/IGNORED projections is Operator-directed (#6113, FR-001). The residual (`doctor --fix` does not name the path) is honesty-adjacent but not loss of user-owned content. |
| 7121 | P2 | P2 upheld | It needs an unresolvable coordination placement plus a commit inside a narrow window. |
| 5471 | P1 | P1 upheld, not P0 | It does steer an operator to approve unreviewed work (betrayal-adjacent), but its documented route (3.0.x → 4.0 upgrade) is now below the 3.2.7 upgrade floor, which cuts its reach. Keep P1 and record that the floor narrows it. |
| 4937 | P2→P1 | **reject the raise; close completed after one repro** | Both named refusal paths (subtasks, issue matrix) are `RefuseExit1` guards, and the shell raises `typer.Exit(1)` (tasks_move_task.py:2278-2283). The squad raised the priority without re-running anything. Not a P0. |
| 5933 | P1 | P1 upheld | Rare post-landing race. It fails loud (exit 1), but no route finishes the teardown. |
| 6300 | P2 | P2 upheld | A false-clean diagnostic with a machine-readable workaround (`doctor decisions --json` `clean:false`). Lean to P1 if any CI job gates on `agent decision verify`; none found. |

#### P1→P3 drops (7)
##3133, #6989, #425 and #5193 I uphold. #957: revert (Cloud Kitty rule). #6469: P3 acceptable, but narrow instead of close. **#3987: P3 is acceptable only if the residual is fixed or filed as a small Bug.** The live residual is user-facing: `verify_enhanced.py:371` tells operators "run spec-kitty init --here to restore" managed skills, but no `--here` flag exists (the only other hit is the `__init__.py:19` docstring). That is a remedy that cannot work, the same tool-surface-honesty class, and a trivial fix.

#### P2→P3 sample (15 of 70)
Checked: #3936, #7880, #4230, #5331, #7824, #5260, #5706, #7811, #3947, #4680, #7524, #2964, #4563, #6899, #7310. No operator-facing defect here is badly under-called. Two to watch:
- **#4230** (acceptance records anchor SHAs that a rebase orphans): an evidence-durability defect in the audit trail. "Loud on audit" holds only if someone audits. P3 is defensible; P2 if the Operator values the audit trail as release evidence.
- **#4680** (specify buries the deferred-questions notice in a trailing dim line): it is the one operator journey in the sample where an operator can miss that questions were deferred. It is small and ready, so do it opportunistically rather than raise it.

### 4. Cloud Kitty
The rule (flag, give current values, do not re-prioritise) is broken in these rows of combined.json:
- **#957 P1→P3** and **#2819 P2→P3**: both flagged `cloud-kitty`, and both had their priority changed. Revert both to the current value.
- **#8470 and #8427 (none→P3)**: flagged `cloud-kitty`, and an initial priority was set. Lower-stakes, but under the rule leave them unset and note the proposal for Cloud Kitty.
- #8567 / #8568 (none→P2/P3) are "found by" Cloud Kitty, not owned. Acceptable.
- #3420 (supersede now) and #8379 (supersede by #8538 now) close Cloud-Kitty-flagged issues. That is a disposition, not a priority change, and both rest on landed work (#8565) or on the umbrella itself. Acceptable, but tell Cloud Kitty before applying.
- **#2849 (P2→P3)** is not flagged, though the squad's own evidence ties item 2 to the WP-metadata machinery #8538 rebuilds, and the first pass marked it `cloud-kitty: S1b`. Treat it as Cloud-Kitty-linked and leave the priority.
- `gh api …/issues/{8538,8524,8529}/sub_issues` returns no native sub-issues, so linkage depends on body references and the umbrella's text. I found no other #8538/#8524/#8529-referencing issue with an unflagged priority change in the bodies cached in data/issues.json. That check is limited: comment references were not scanned for all 662 issues.

### 5. Other things the squad got wrong or should tighten
1. **#5841 kept as "Live on main". It is not.** `runtime_bridge_composition` is gone and the io↔engine edge is one-way. Close it.
2. **#2093 kept, resting on S5 (unlanded).** Its question was answered in July and its execution shipped (#2684/#2816). This also makes the #2400 → #2093 supersession circular.
3. **#7884 vs #8282**: the squad calls #7884 "same class", but the 21 Dec triage on #8282 says one fix closes both. Supersede it.
4. **#5553 proposed "not planned" with "no positive record".** The record exists in the Actions history (see table). The lesson: before resting a close on absence, look where the evidence lives.
5. **#5052 and #5053 proposed as completed / not planned on the wrong ground.** For #5052, nothing was fixed: it is "no longer reproduces", and the root-cause clause is unmet. For #5053, the issue's own acceptance is met by the documented REFUSE, so it is completed, not "not planned".
6. **#3047 and #3959**: the conclusions are right but rest on weaker grounds than are available (channel.py delivered the update checker; the shared venv is an editable install of the checkout). Use the stronger evidence in the closing comments, so a reader can check them.
7. **#3926**: the closing comment must address the 1 Oct recurrence report and the three un-verified residuals named at the 15 Sep de-escalation. Otherwise the close is contestable.
8. **#5075**: "campsite work" with no issue home leaves two dead mutation plugins (`scripts/mutants/*_3115.py`, whose targets were deleted) untracked. Split off a deletion Task.
9. **#5351, #135, #5093, #3047**: these close on a decision the squad itself proposes. Mark each as a recommendation for the Operator's ruling, not as a ruling that already exists. (#5351's last comment explicitly leaves the PT018 choice open.)
10. **M12 residue the squad found but did not file**: `_events_tail_logs.py:115` (the `glossary` tail kind reads a log nothing writes; its comment cites the deleted `src/glossary/events.py`), and `state/contract.py:422`. File one M12 Task, or add them to an existing one.
11. **#3987 residual hint** (`init --here`): see Priority. It is a broken remedy text, not just a docstring.
12. Limits of this review: open-packs and charter claims (#8512 "fixed at 17607db", charter#107/#768) could not be verified. Repros the squad ran (#3048, #5225, #6835) were not re-run; I accepted them on the cited commands. No product code was executed.


---
_Generated by [Claude Code](https://claude.ai/code)_
