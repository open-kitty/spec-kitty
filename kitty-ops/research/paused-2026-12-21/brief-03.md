### #8356 Op evidence_ref records the caller's absolute path
- **Status:** OPEN (no ruling in comments; triage 21 Dec asks what the committed `evidence_ref` holds)
- **Decision:** What the committed Op record's `evidence_ref` names, and whether the promoted copy under `.kittify/evidence/` is committed with the Op.
- **Who decides:** Architect (touches the trail model's Tier 2 design).
- **Options:** (a) Record the repo-relative path of the promoted copy and commit it in the Op commit. The evidence travels with the record, but Tier 2 stops being local-only.
  (b) Keep the caller's path verbatim and document that evidence is local-only. No change, but the committed record keeps pointing at another machine's path (same class as #7907).
  (c) Record the promoted copy's repo-relative path (or its id or hash) instead of the caller's path, and leave the copy uncommitted. The record no longer carries a foreign path; to read the evidence you still need the closing machine.
- **Recommendation:** (c). It fixes the #7907-class defect (a machine path in committed state) and needs no change to Tier 2 placement. Correction to the triage note: trail-model.md:257 says Tier 2 is local-only with respect to *SaaS upload*, not git, so (b) is not clearly the documented design.
- **Evidence:** src/specify_cli/invocation/executor.py:400,411,419@e7ad884e (raw `evidence_ref` is stored; promotion happens afterwards); docs/architecture/trail-model.md:253,257@e7ad884e.
- **If ruled:** remove the label and scope the issue to the chosen field semantics. If (a), the ADR-004 / trail-model text changes too.

### #8361 `next` has no place to run in a lanes_with_coord Mission on protected main
- **Status:** OPEN. R1 is adjacent but does not cover Op-record placement, and Wayfinder lists placement as open (triage 21 Dec).
- **Decision:** Where a coordination Mission's Op record is committed when the target branch is protected, so that `next` has at least one supported place to run.
- **Who decides:** Architect (Op-record placement seam).
- **Options:** (a) Admit `next` from the coordination worktree and commit the record on the coordination/mission branch. Records stay with the Mission, but this relaxes `next`'s worktree guard.
  (b) Core mints an Op topic branch for the record without switching the human's checkout, which extends R1's mechanism to Op records. Reuses an already-ruled pattern; adds topic branches that someone must land.
  (c) On a protected target, keep the Op record local and uncommitted (the #6410 skip path). Simplest, but the records are not durable.
- **Recommendation:** (b). It reuses R1's "mint without switching" mechanism instead of a new placement concept and keeps records durable. This needs an explicit Architect extension of R1; it is not implied by R1.
- **Evidence:** src/specify_cli/invocation/executor.py:702-745@e7ad884e (admission refuses protected branch); next_cmd.py:200-226@e7ad884e (worktree guard); #8367 item 4 is the same defect.
- **If ruled:** remove the label, narrow the issue to implementing the chosen placement, and close #8367 item 4 against it.

### #8375 Doc gap analysis reads `type` where the Doc Kitty contract uses `kind`
- **Status:** OPEN. Saving Grace did not remove `doc_analysis`, but it is now a declared transitional limitation (wired by Mission Type id `documentation`).
- **Decision:** Fix Core's documentation gap analyser now, or retire or move it with the documentation Mission Type.
- **Who decides:** Architect (ownership under D8 / ADR-0007).
- **Options:** (a) Fix in Core: read `kind` for the reading mode. Small change, but it extends type-id-keyed logic that D8 says to retire.
  (b) Move the analyser to Open Packs / Doc Kitty with the documentation Mission Type. Correct ownership, but no home or contract exists yet.
  (c) Delete it from Core now (R4: delete before improving), and leave gap analysis to Doc Kitty. This removes a hard-coded type-id branch, but documentation Missions lose the plan-time gap report.
- **Recommendation:** (c), falling back to (b) if a guarantee is identified. D8 and the 21 Dec handover forbid extending hard-coded Mission Type logic, and R4 prefers deletion. Fix the stale `type: tutorial` advice at AGENTS.md:808 whichever option is chosen.
- **Evidence:** src/specify_cli/doc_analysis/gap_analysis.py:240-241@e7ad884e; src/specify_cli/cli/commands/agent/mission_setup_plan.py:1139-1143@e7ad884e ("for the id `documentation`"); AGENTS.md:808@e7ad884e.
- **If ruled:** remove the label. If (a), it is a P3 fix. If (b) or (c), retitle it as retirement and link it to the transitional-limitations follow-up (Charter #838).

### #8387 No unforced route for a distinct reviewer when the implementer has no recorded profile
- **Status:** ANSWERED in principle (by R6, the proportionate-review ruling, 13 Dec, Wayfinder): independence is relational to the work and the evidence, not to identity segments. The implementation approach remains, and is already assessed in #8358.
- **Decision:** How move-task records an approval from a genuinely separate reviewer when identity segments cannot prove independence.
- **Who decides:** Architect (approach); the principle is already set.
- **Options:** (a) Replace the identity-segment test with R6's relational evidence (the reviewer's session or Op, and what was reviewed), so approval is unforced. Aligns with R6; reworks `actor_identities_independent`.
  (b) Keep the identity rule but add an attributed takeover (who, authority, scope, why; XR S20) that counts as a review approval. A smaller change, but it keeps a test that R6 rejects.
  (c) Allow `--model` on dispatch Ops (#7013) so that the identity segments differ. A narrow fix that leans further on identity.
- **Recommendation:** (a). R6 rules out identity-intrinsic independence, and the current rule treats "unknown" as "same" (models.py:476-482), which is the failure seen here.
- **Evidence:** src/specify_cli/status/models.py:466-484@e7ad884e; lanes/for_review_gate.py:271@e7ad884e (no claim base, shared with #8382); mission_runtime/owned_checkout.py:81@e7ad884e.
- **If ruled:** remove the label, fold the rule change into #8358, and keep this issue as the acceptance case for that change (or close it as a duplicate of #8358).

### #8390 Research: environment-induced compensation in Core (Common Ground)
- **Status:** OPEN (housekeeping call; triage 21 Dec put "keep deferred here or close as input to Wayfinder" to the Operator. The M12 note of 21 Dec commissions no work).
- **Decision:** Keep this as a deferred Core research Task, or close it as input to Crossroads / Wayfinder.
- **Who decides:** Operator.
- **Options:** (a) Keep it open and deferred in M12. Visible in Core, but it duplicates the Crossroads commission and adds backlog that the handover says not to create.
  (b) Close it as input to the Crossroads assessment of surviving Core (Wayfinder). One vehicle and no new backlog; the hypothesis is tracked outside Core.
  (c) Close it as not planned. Cleanest, but it drops an unconfirmed hypothesis that Crossroads could test cheaply.
- **Recommendation:** (b). Crossroads is the commissioned assessment of surviving Core, and R4 already applies the same lens ("challenge a mechanism before improving it").
- **Evidence:** M12 disposition comment of 21 Dec on the issue; XR commission.md (assessment adds no release prerequisite); handover §7 "reconciliation targets, not a new backlog".
- **If ruled:** remove the label and close the issue with a link to Wayfinder #124 / Crossroads. If (a), set it to deferred.

### #8400 Charter Standing Order #5 (architectural gate discipline): rewrite or drop
- **Status:** OPEN. The Operator ruled on 21 Dec that Purpose before proxy overrides #5 where they conflict (quoted in the body), and R4 points the same way, but the text is unchanged on main.
- **Decision:** Drop Standing Order #5 (and its tactics and ADR), or rewrite it around the guarantee; also where the text lives now that governance is consumed from Charter.
- **Who decides:** Operator (charter amendment).
- **Options:** (a) Drop #5. Purpose before proxy governs. Retire `frozen-baseline-shrink-only-ratchet` and the allowlist "keep failing" text; supersede ADR 2026-09-30-1. Least machinery, matching R4's "add no replacement enforcement by default".
  (b) Rewrite #5: a gate must name its guarantee, exist only where no other mechanism covers it, and prove non-vacuity without numeric floors. This keeps a gate norm, but invites new mechanisms.
  (c) Defer until the charter text moves to the Charter provider. Avoids editing text that is about to move, but the misleading order stays binding meanwhile.
- **Recommendation:** (a). R4 says to retire ratchets and preserve guarantees rather than their implementations, and counts are not completion criteria. The #8399/#8394 breakages show the order costs more than it protects.
- **Evidence:** .kittify/charter/charter.md:232-240@e7ad884e (order still present); issue body quotes the Operator on 21 Dec; R4.
- **If ruled:** remove the label and scope the issue to the charter edit plus retirement of the referenced tactics and ADR, decoupled from #8399.

### #8402 Docs site: what historical content to prune or archive
- **Status:** OPEN (no ruling; triage 21 Dec proposed a default per folder).
- **Decision:** For each history folder (`adr/`, `archive/`, `convergence/`, `plans/`, `reports/`, `changelog/`, `retrospective-learning-loop.md`), delete it, archive it (published, off the main path) or keep it on the main path. Also whether ADR status hygiene is in scope.
- **Who decides:** Operator.
- **Options:** (a) The triage default: archive ADRs and the changelog; delete superseded `plans/`/`reports/` unless something links to them; redirect deleted URLs via `site/legacy-redirects.json`. A balanced default that needs a link check.
  (b) Archive everything and delete nothing. Safe, but it keeps the debt; it only moves it.
  (c) Delete aggressively (everything except ADRs and the changelog). Smallest site; risks breaking links and losing rationale.
- **Recommendation:** (a), with ADR status hygiene filed separately. Wayfinder now holds the intended architecture, so Core's history needs to stay findable but not on the main path.
- **Evidence:** `git ls-tree origin/main docs/`@e7ad884e (all six history folders are present; 246 files under docs/adr); #7676 measurements; triage comment of 21 Dec.
- **If ruled:** remove the label, and #7676 implements the placement and #3891 continues on the living pages. File ADR status hygiene as its own issue.

### #8392 consolidate refuses the self-heal conflict-resolution commit (LANE_MOVED_AFTER_APPROVAL)
- **Status:** OPEN on the fix approach only. Escalated to P0 by the Operator on 21 Dec (R5), and the next step is a `p0_repro` PR. The PR merge route is a proven workaround (kentonium3, 21 Dec).
- **Decision:** How a resolution commit that the tool itself requested before a claim gets covered by review, so that consolidate accepts it.
- **Who decides:** Architect (review-window semantics).
- **Options:** (a) Open the claiming WP's review window at the pre-resolution base, so the WP's review diff includes the resolution commit. No new mechanism, and the guarantee (all content reviewed) is preserved.
  (b) Extend `--attest-approved-reviewed`-style attestation to pre-window commits. A quick fix, but it adds an attestation path and relies on assertion over evidence.
  (c) Make the allocator's self-heal produce the merge itself (or require a merge commit) inside the window. Removes the manual step, but collides with the #5721 merge-commit blind spot.
  (d) Retire the self-heal manual-merge instruction and send users to the PR route. Deletes a path, but it leaves consolidate-side bookkeeping by hand (#8395).
- **Recommendation:** (a). It keeps the guarantee and not just its incumbent implementation, and it adds no replacement enforcement (R4). The reviewer did review the content on that mission.
- **Evidence:** src/specify_cli/lanes/worktree_allocator.py:141,617@e7ad884e (asks for the commit); src/specify_cli/consolidation/write_branch_bound.py:62,161,411@e7ad884e (window and refusal).
- **If ruled:** keep P0 and remove the label. The `p0_repro` PR (Refs #8392) feeds a remediation Mission scoped to the chosen option; cross-link #5721 and #8395.
