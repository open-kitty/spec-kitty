# Operation Unshackled Kitty — Delegate E (explicitly opposed lens)

Read-only. Core `/home/user/spec-kitty` at `dfb06b81` (2026-12-19), Wayfinder read-only clone. No tracked file modified; no GitHub writes.

**Profile applied.** `reviewer-renata` (built-in, rc9): quality gate, not implementer; structured findings; charter review context — single canonical authority (DIRECTIVE_044), Purpose before proxy, ATDD, honest evidence labelling. Applied as: every claim labelled **[C]** corroborated first-hand (code/ADR/issue read this session), **[I]** inferred, **[U]** unverified/relayed.

**Hypothesis under attack.** "The consolidation/acceptance axes chiefly generate complexity and defects; removing a few generating constraints (acceptance bound to mutable heads, mixed lanes, duplicated entry points, multiple strategies) lets much of it go."

---

## 1. Each axis traces to a concrete incident (provenance)

| Axis | Incident | Reporter / label | Failure mode |
|---|---|---|---|
| Gate-then-mutate + rollback authority (ADR 2026-09-19-1) | #4764 | Ivan-Melck, P0 | warn-mode merge consolidated unapproved lanes, baked mission_number, no rollback, WP wedged forever [C] |
| CAS ref advance | #4996 | Ivan-Melck, P0, from:qa | second Mission's merge rewound off main by non-CAS `update-ref`; B's code only in unreachable objects; both exit 0 [C] |
| Status ordering lift | #4941 | Ivan-Melck, P0, from:qa | clock-ahead writer → later rejection silent no-op → rejected implementation squash-merged onto main [C] |
| Squash content axis (blob attribution) | #5013 | owner, P0 | squash early-returned PASS before content checks [C] |
| Canceled content / closed world (ADR 2026-09-29-1) | #5046 | owner, from:squad | canceled WP content shipped at exit 0 on mixed lane [C] |
| Line attribution | #6309 (after #5932) | owner, P1 | line-subset test: survivor keeps L1,L2 drops L3 → "reviewer-rejected content" ships at exit 0 [C] |
| Approval-stamp bound (ADR 2026-10-04-5) | #5668 | Ivan-Melck, P1, from:qa | post-approval commits landed with "Reconciliation verified", all four topology×strategy combos [C] |
| WP windows (ADR 2026-11-08-2) | #5721 | owner | commit between two approvals exempted by the second stamp [C] |
| Merge-resolution review / attribute guard | #5604, #8083 | owner | (a) 3-way merge result authored by no lane; (b) `merge=ours` driver made unabsorbed work read as absorbed → **data loss reproduced through real CLI** (Switchyard SO-13) [C via Wayfinder, R-labelled there] |
| Origin freshness (ADR 2026-10-06-3) | #5780 | Ivan-Melck, P0 | teammate's pushed rejection ignored; rejected WP landed and pushed, exit 0 [C] |
| Owned-file evidence / review independence | #6715 | **robertDouglass (external)**, P0 | claimed-but-never-implemented WP self-approved by same agent, accepted, consolidated as done, exit 0; reproduced by Claude and Codex replays [C] |
| Coord/mission branch deletion | #7300, #7940 | owner, from:squad | commit made during run deleted at exit 0 (CLI, then again on API path) [C] |

Every axis was built for a fail-open at exit 0 that landed wrong, unreviewed, or lost content. None is speculative ornamentation. Several were found by QA reproducers or adversarial squads rather than field users [C: labels `from:qa`, `from:squad`] — see §5 for what that does and doesn't imply.

## 2. Counterexamples to the proposed simplifications

### CE-1 "Accept a content-addressed contribution (an immutable SHA), not a branch head"
- **Partly already true, and insufficient.** The approval stamp *is* a content address (`policy_metadata.lane_head` on the approval event) [C]. Landing exactly the stamped SHA would retire `LANE_MOVED_AFTER_APPROVAL` — a genuine win [I]. But it does not retire:
  - **Integration of N contributions.** Several stamped SHAs must still be combined. The combined tree is authored by nobody (#5604, `RESOLUTION_MERGE_UNREVIEWED`) and a merge driver can forge it (#8083, `merge=ours`). Blob attribution and the merge-attribute guard move to the integration step; they do not vanish [C/I].
  - **Contribution ≠ reviewed scope.** A stamped SHA on a mixed lane contains a canceled WP's commits *before* the approval. The reviewer's range is filtered to the approved WP's owned pathspecs (`review/wp_range.py`: `git log base..tip -- <owned pathspecs>`) [C], so "inside the stamp" ≠ "reviewed". Canceled-content attribution is still needed unless the reviewed scope equals the whole SHA.
  - **Dependency carriage.** Lane B's stamped SHA carries lane A's content; if A is canceled, B's SHA still ships it (`CANCELED_REACHABLE_VIA_DEPENDENCY`, #5569) [C from CLAUDE.md/ADR].
  - **Which stamp is current.** "Is this approval still the latest verdict?" needs ordered status (#4941) and origin freshness (#5780). Content addressing answers *what*, not *whether still approved* [C].
- **Verdict:** removes one axis (post-approval movement) and some resume anchoring; the rest relocate [I].

### CE-2 "Forbid mixed lanes"
- Mixed lanes are produced at **runtime** by cancellation, not at planning: lanes are computed from file overlap at `finalize-tasks`, and a WP canceled after committing to a shared lane creates the mix [C, ADR 2026-09-29-1 Context]. "Forbid" therefore means one of: forbid canceling a WP that committed; force cancel to revert (an unreviewed revert commit — itself post-approval content); or cancel the whole lane (destroying approved work). Each either loses a capability or relocates the attribution problem to the revert's review [I].
- Honest version that *would* work: "a canceled WP's commits must be reverted on the lane *before* the surviving WP's approval, and that revert is in the reviewed range" — then the approval-stamp bound + windows cover it and line attribution can go [I, untested].

### CE-3 "Single strategy only"
- Concede the doubling (squash vs merge ⇒ SHA/patch-id axes **and** blob axes) [C]. But the choice of which to keep matters: squash is default and destroys commit identity, so it **requires** blob attribution (#5013 existed precisely because squash skipped content checks). Keeping only squash keeps the harder axis; keeping only merge drops it but imposes merge-commit history users may reject (#6464 external user wanted a PR flow, which typically squashes) [C/I].

### CE-4 "Let orchestrator-api call the CLI pipeline"
- **No guarantee is lost; this is where the incumbent is weakest** (see §4). The API path "merges lanes with no claim and no gate behind it (and no rollback)" (`orchestrator_api/consolidation.py:692`, `:766`, `:1034`) [C]; #7940 re-opened #7300 on that path [C]. Unifying strengthens guarantees. Must preserve the envelope contract codes (`PREFLIGHT_FAILED`, `data.preflight_error_code[s]`, contract 1.31.0) [C].

### CE-5 "Drop line attribution"
- Reintroduces #6309's exact fail-open: partial survival of canceled lines ships at exit 0 [C]. The predecessor line-subset test was itself a fix for #5932's whole-append fail-open [C]. Dropping it regresses two fixed fail-opens *unless* CE-2's revert-before-approval rule removes the precondition (canceled content on an approved lane) [I].
- Concede: it is the most expensive axis per unit of real-world demand (no field report; owner-found; two strict-xfail residuals in `test_canceled_line_attribution_6309.py`) [C/I].

### CE-6 "Trust GitHub PR review as acceptance"
- PR review sees the aggregate Mission diff; it cannot see that WP03 was **self-approved without implementation** (#6715, external user, reproduced by two agents) [C], nor the per-WP rejection that #4941/#5780 lost [C].
- Agents keep committing to lanes after a human approves; GitHub's "dismiss stale approvals" is an optional repo setting, not a guarantee the CLI can rely on [I].
- The CLI is local-first; GitHub review does not exist on a local `consolidate` path or on non-GitHub hosts [C: consolidate is local-only per CLAUDE.md].
- Concede: for PR-mode missions with required review + dismiss-stale enabled, Mission-granular acceptance *is* largely duplicated by GitHub. Whether per-WP governance is a product promise is an Architect question, not a mechanism one [I].

## 3. Does agentic multi-actor execution raise the need?

Evidence that agents produce shapes humans rarely do:
- Same-agent claim→approve with no implementation, replayed identically by Claude and Codex (#6715) [C].
- 21 forced transitions on one WP (WP06) in a real mission review, hidden by the gate's under-counting (#7572, reporter hedinfaok) [C].
- Clock skew across containers/VMs as a routine condition (#4941) [C].
- Unattended post-approval commits to lanes (#5668 repro is agent-shaped) [C].
- Multiple clones / writers racing a consolidation (#7300, #7940, #5780) [C].

In a human git workflow these are rare and socially policed; with unattended agents the reviewer cannot rely on the author's restraint. This raises the value of **knowing what review approved** and **never losing work** [I]. It does *not* by itself justify every axis (e.g. line-level authorship) [I].

## 4. Where the incumbent is indefensible (concessions)

- [C] **Duplicated entry point.** orchestrator-api consolidate lands with no claim, gate or rollback; every guarantee re-implemented as "up-front check only" (residuals listed in CLAUDE.md). This is a generator of defects (#7940), not a guarantee.
- [C] **Forecast/real/resume disagree.** #7296 (dry-run passes what real run refuses), #7244 (reverse), #7267, ADR 2026-11-08-2 problem 2. Three modes, three inputs.
- [C] **Over-refusal and unrecoverable remedies.** Of 270 consolidation-labelled issues, ~40 titles are refusals/unrecoverable vs ~31 fail-open-ish (title grep, crude) — #7755 (P0 unrecoverable stale-lane refusal), #7754 (remedy names a command that refuses), #5604, #5937, #5938, #7855, #7854, #8051. Independent Lives: "In several of these the refusal named a recovery that did not work."
- [C] **Churn.** 43 of 57 commits to `reconciliation.py` were `fix` (ADR 2026-11-08-2); consolidation package ≈40k lines over 67 modules now; [U] relayed 22.5k→38.6k growth and 28 fix chains.
- [C] **Still fail-open at the head.** #8241 (2026-12-14): consolidate lands a never-accepted Mission at exit 0. The axes are not composing into a complete invariant; acceptance and consolidation still disagree on what "ready" means.
- [I] **Nine window/base notions** (ADR 2026-11-08-2) is the clearest symptom of reading mutable heads after the fact; the hypothesis is right that recording at the transition (windows) beat inferring.
- [C] **Multiple-meaning residuals documented in prose** (approved-bound residual list is a paragraph of open holes): the guarantee is "strong except where listed", which operators cannot reason about.

## 5. Is the demand real?

- [C] Field/external reports exist and are severe: #6715 (P0, external), #6464 (external: wants PR gate, i.e. wants *more* gating on protected targets), #7572, #3688, #6429, #4985. Most axes, however, were found by internal QA (`from:qa`, 7 of first page) and adversarial squads (`from:squad`) — i.e. demand is mostly *anticipated*, verified by reproducer, not field-observed loss [C/I].
- [U, relayed in Independent Lives] Highest-severity consolidation intake fell 31 (Sep) → 14 (Oct) → 2 (Nov). If true, the axes are *working*; removal reverses that trend.
- [C/R] Switchyard: of 34 sampled special cases, 20 genuine defects, 10 legitimate variation, **none clearly disproportionate**; a simplification check found a **real data-loss defect** (#8083). Pawl-and-Claw: no significant ratchet friction observed.
- [C] Charter GA gate includes "never losing work" (Switchyard quotes it).

## 6. Findings

- **[HIGH] ADR 2026-09-19-1, #4764/#4996/#7300/#7940 — rollback authority + CAS are load-bearing data-loss guards.** Recommendation: preserve unconditionally; any remediation must keep "gate before mutate, CAS every ref move, one rollback door".
- **[HIGH] #8083 / Switchyard SO-13 — merge-attribute guard + pinned env are load-bearing.** A removal-motivated check found data loss. Recommendation: keep; extend to every merge-tree proof (already the fix).
- **[HIGH] #5668/#5721/#6715 — "knowing what review approved" is load-bearing.** Recommendation: preserve the guarantee; the *mechanism* may change (land the stamped SHA instead of re-deriving from mutable heads) — that is the hypothesis's best idea.
- **[HIGH] #4941/#5780 — approval currency (ordering + origin freshness) is load-bearing** and independent of content addressing. Recommendation: keep.
- **[HIGH] orchestrator_api/consolidation.py — duplicated entry point is indefensible.** Recommendation: route it through the CLI pipeline; concede to the hypothesis.
- **[MEDIUM] #5013 squash blob attribution — load-bearing *while* squash is supported.** Recommendation: if strategies are cut, cut `merge`, not the blob axis.
- **[MEDIUM] #5046/ADR 2026-09-29-1 closed world + canceled content — load-bearing given owned-pathspec review ranges; removable only if a revert-before-approval rule makes canceled content impossible on approved lanes.** Recommendation: test that rule first (ATDD) before deleting.
- **[LOW-MEDIUM] #6309 line attribution — weakly justified** (owner-found, no field incident, residual xfails). Recommendation: candidate for removal *conditional on* CE-2's rule; not independently.
- **[MEDIUM] Forecast/resume/real divergence and unrecoverable remedies — genuine complexity cost.** Recommendation: one claim-input constructor (started, `claim_inputs.py`) and remedies verified executable by test.
- **[MEDIUM] #8241 — the axes still don't form one readiness predicate.** Recommendation: a single terminal-readiness authority shared by accept/consolidate (ADR 2026-09-19-1 D4 already intends this).

## 7. What any remediation MUST preserve

1. No exit 0 that lands content no approval covers (unreviewed, canceled, post-approval, merge-resolution, self-approved-hollow).
2. No exit 0 that loses a committed commit (CAS, single rollback door, merge-env pinned proofs).
3. A rejection, wherever written (other clone, skewed clock), defeats a stale approval.
4. Gate before mutate; refusals that name a recovery that actually works.
5. Same verdict on forecast, fresh run, resume and API path.

## Verdict

**The hypothesis is half right about mechanism and wrong about guarantees.** Every axis examined maps to a reproduced exit-0 fail-open or data loss; none is ornamental, and agentic execution demonstrably produces the triggering shapes. The removable complexity is in *how* the guarantees are computed — re-deriving from mutable heads, duplicated entry points, two strategies, three claim-input modes — not in *which* guarantees exist. The proposed simplifications that remove constraints (land the stamped SHA; one entry point; one strategy) are sound; those that drop checks (line attribution, canceled content, trusting PR review) are safe only after a replacing constraint is proven by a reproduction test. Load-bearing: rollback/CAS, merge-attribute guard, approval-stamp/windows, status ordering, origin freshness, review independence, blob attribution (under squash). Weakly justified: line attribution, multiple strategies, the API's parallel pipeline. Simplify by removing generators, then delete the axes they made necessary — never the reverse.
