# Operation Forward Bearings: Spec Kitty Core (open-kitty/spec-kitty)

**Unit of work.** A governed research Op, `01MA96TGHGQ11Q5DGT9D61MCE0` (profile `architect-alphonso`), opened with the released RC9 instrument on branch `ops/forward-bearings-core`. The Custodian Lab dispatcher commissioned it under Operation Forward Bearings (dispatcher Op `01MA96N88CATPBWYS4QZTM3R8W`). It is research only: no implementation, no issue or PR changes, nothing written to the Saving Grace branches.

**Revisions read.**
- Core `main` at `0a610f50` (20 Dec 2026).
- Mission `core-consumes-only-01MA3P9W`: planning branch `kitty/mission-core-consumes-only-01MA3P9W` and lane `...-lane-a` at `e2443af9`.
- Open PR #8334 (SG-3).
- Draft research PR #8372 (Unshackled Kitty, `origin/research/unshackled-kitty`).
- Wayfinder `main` at `01ab24c`, plus the `research/open-reach-2026-12` branch (#97).
- open-packs at `89c55035` for the procedures.

**The answer in one line.** Core does not need a new undertaking. It needs to finish and **qualify** what is already in flight against the 4.0.0 boundary as the Architect ruled it on 19 Dec (A1–C8), close four preservation gaps inside Saving Grace, have one 4.0.0 bar decided for the execution-integrity defects that survive the cut, and retire governing text that now contradicts that boundary.

---

## Recommendations

These are the narrowed set left after the opposed review (§ "Opposed review" below). Each was **kept** only where it is neither covered by work in flight nor a 4.0.0 prerequisite added by implication.

### R1. Land and state the qualified Charter combination (qualification, immediate)

- **Need.** A2 makes successful Charter integration a 4.0.0 release gate. On `main` it has no code yet:
  - no `[charter]` extra in `pyproject.toml`;
  - nothing in `src/` that uses `openkitty-charter-client`;
  - yet `RELEASE_CHECKLIST.md` and ADR `2026-12-15-1` Amendment (b) already describe that extra.

  The gate's substance is open PR #8334 (SG-3) plus stacked draft #8373 (rc.6 client and Charter service pin, both Operator-ruled 20 Dec). Their evidence is a 12/12 run against the released `service-v0.1.0-rc.6` jar on linux-x64, with the client from the index (PR body; #8363 comments of 20 Dec).
- **Intended outcome.**
  - #8334 and #8373 land, and #8363's remaining install check of `spec-kitty-cli[charter]` from the index is added.
  - The release notes state once the combination that was qualified: Core version, client, Charter service release, Open Packs release.
  - The gaps the PR itself names are closed or stated as unverified at release: the uv install route, `CHARTER_CONTRACT_MISMATCH` against a real service, implement/review prompts on rc.6, and platforms other than linux-x64.
- **Not added.** No new end-to-end release-pipeline journey. Recorded evidence such as #8334's meets "qualified" (A2/B4).
- **Already covered elsewhere.**
  - #8353 (a step-level refusal after `next` advanced): routed to Saving Grace WP08/T043, closes when T043 lands. T043 has to land before 4.0.0 for "governed execution" to mean refuse-before-advance.
  - The service pin: Operator ruling "both", made with A3 in view; the consumer need is recording the qualified release.
- **Rationale.** ADR-0011 A2/A3 (Proposed; rulings quoted in #8363). ADR-0007 §3.
- **Dependencies.** Charter contract 0.2.0-rc.6. Open Packs v0.2.1. ADR-0007 condition 1: the A2 run used that pair, so it appears satisfied for it.
- **If deferred.** 4.0.0 cannot meet its own gate.

### R2. One quick-start line that reaches a released Mission Type (documentation input to WP11, immediate)

- **Need.** After Saving Grace, Core bundles no Mission Type, and an ungoverned `create` refuses until the user supplies a definition (WP06). The spec leaves the artefact's publisher to product composition (C-007). WP06/T026 runs the journey against a pinned fixture, which meets A2's "standalone" mechanically. Nothing tells a new user which released artefact to supply.
- **Intended outcome.** The ungoverned quick start (WP11) names a released Open Packs artefact (for example the v0.2.1 `foundation` tarball, with its checksum) and the exact `init --mission-type` line.
- **Not added.** No release gate that makes Core depend on Open Packs publishing.
- **Rationale.** ADR-0007 §2 (D-1a). The Wayfinder register reads R-2 as Core's, within ADR-0007 §2 (unratified).
- **Related.** open-packs#427 and spec-kitty-charter#810: until they are fixed, the research Mission Type scaffolds no templates.
- **If deferred.** A new user's first command is a refusal that points at nothing concrete.

### R3. Preservation inputs to Saving Grace (qualification within the Mission, immediate)

Checked against the Mission's planning text on `kitty/mission-core-consumes-only-01MA3P9W`:

1. **Add `.kittify/doctrine/**` to the incumbent-paths notice list** (`data-model.md` "Incumbent governance paths"). It is absent today. On `main` only the rc6 cutover migration references the path, so a 3.2.7–rc5 project upgrading straight to 4.0.0 gets no notice for overrides kept there. That they are silently lost is inferred; there is no fixture.
2. **Harden the new supply reader (WP06/T024).** Today it rejects only traversal and absolute members. It should also refuse symlink, hardlink and device archive members (the #7299 class) and place the copy into `.kittify/mission-types/<id>/` atomically (the #7584 class). This is a write surface Saving Grace adds, so it belongs to 4.0.0.
3. **Name org packs from `.kittify/config.yaml` in the upgrade notice**, alongside the other incumbent paths.
4. **Projected pack-skill and agent-profile files already in consumer repositories** (`.claude/agents/*.md`, pack `SKILL.md` copies). They are covered only by a WP10 note ("retire with recorded-hash proof, else keep with warning"). Make that a stated outcome in WP10/WP11. #7964 and #8243 describe governance behaviour the cut deletes; they need no new owner.
5. **#4893.** Saving Grace removes profile deployment and activation provisioning, so its fingerprint window may already be unreachable. WP10 should confirm that before writing `config.yaml` in the upgrade finalizer. Treat this as a check, not a new task.

- **Rationale.** ADR-0007 §5. Wayfinder `proposal.md` §9.3 G-2 ("authored governance is never silently dropped"). The charter's "never report success while losing local work".
- **If deferred.** Silent-loss defects introduced by the very release that retires the machinery.

### R4. One question to the Architect: which surviving execution defects gate 4.0.0 (decision, immediate)

The execution core stays, and Saving Grace leaves its fail-open defects untouched. Six on the critical journey report success while losing or altering work:

| Issue | Defect | Milestone |
|---|---|---|
| #4963 | `backfill-runtime-state` turns done WPs into claimed, exit 0 | "CLI 4.x stable" |
| #5905 | implement auto-commits the operator's in-progress edits | "CLI 4.x stable" |
| #7830 | a rejected scaffold deletes the start branch | "CLI 4.x stable" |
| #8238 | the landing target is not checked against `lanes.json` | "CLI 4.x stable" |
| #3926 | teardown strands the coordination worktree | "4.x Work" |
| #7121 | a late coordination commit is deleted at exit 0 | none |

The 4.0.0 GA checklist (`docs/changelog/4.0.0.md`) says "no success while losing work", and milestone 11 holds only #5335, which the cut likely makes moot. Read literally at release time, that checklist either fails silently or adds prerequisites nobody decided. The Architect should say which of these, if any, gate 4.0.0. This record does not propose rebuilding the milestone.

The structural direction for consolidation, including the cheap no-ADR steps E1–E3, is Unshackled Kitty's (#8372). It is not repeated here.

### R5. Retire agent-governing text that contradicts the 19 Dec boundary (retirement, after Saving Grace merges)

- **Need.** `CLAUDE.md` still says two things the 19 Dec rulings contradict:
  - the Python charter "stays in core until it is retired";
  - the Legacy line gates "on local CLI integrity and the release-process controls only".

  A2 adds the Charter gate, and the R-8(b) rejection puts the demolition into 4.0.0. The 4.0.0 definition in `docs/changelog/4.0.0.md` and `docs/plans/4-0-0-milestone-roadmap.md` (2026-12-10) predates A1–C8. Charter line 508 still lists the Charter service pin as pending; #8373 flags that one to the Operator.
- **Intended outcome.** After Saving Grace merges, these texts are rewritten once to the A1–C8 boundary, as ordinary campsite work. Saving Grace WP11 covers user documentation, not these agent-governing texts.
- **Separately, for Wayfinder.** `proposal.md` §2.1 lists the glossary pipeline as staying with Core, while Saving Grace (rounds 7 and 9) removes it. That is Wayfinder's record to correct.
- **If deferred.** Agents keep planning against the superseded definition of 4.0.0.

## The nine "Core:" issues in Charter's tracker (#332, #334, #337–#343)

These were assessed from Core's side and checked against `main`, lane-a and the Saving Grace spec. They were not moved or edited.

| Issue | Still a need for Core? | Fits Core's backlog without implying a 4.0.0 prerequisite? |
|---|---|---|
| #332: retire the dead glossary learning pipeline | **No, overtaken.** Saving Grace removes `src/glossary` and `spec-kitty glossary` entirely (spec "Round 7"; already deleted on lane-a). | Close as superseded by the Mission once it merges; do not move. |
| #334: banned terminology lists from glossary `avoid` | **Not Core's.** The terminology check leaves Core with the glossary. If Charter or Open Packs keep a terminology check, it is theirs. | Do not move. |
| #337: read mission types from `mission_types/<type>/` bundles | **Largely absorbed.** Core now reads only *recorded* definitions in the packs-contract layout, and the readers of `missions/` / `mission.yaml` go with the built-in pack (FR-003/004, FR-013). What remains: following a packs-contract layout change, which is a contract-version adaptation, not an issue of its own. | Do not move. Treat a future layout change as a packs-contract version bump that Core adopts. |
| #338: load the WP lane machine from a declared lifecycle | **Yes, but later.** R-1 (Operator, 18 Dec): no lifecycle transfer in 4.0. FR-013 now *refuses* a declared lifecycle, and C-005 leaves it untouched. Wayfinder roadmap §8 makes it a separate undertaking. ADR-0008 (Proposed) puts decision authority in coordination. Charter ADR-0089 is Proposed. | Move only as a successor-milestone item, linked to Wayfinder roadmap §8 and ADR-0008, with the dependency stated. |
| #339: guards on transitions replace `GateBinding` | **Yes, later.** It depends on #338 and #340. FR-016 keeps today's one binding as an interim constant. | Same as #338: successor milestone, after the lifecycle undertaking. |
| #340: guard runner (guard/1, fail-closed, sandbox) | **Yes, later, and it needs a ruling.** Running executable pack assets is a trust surface. Its establishment half (#2536) went to Charter (spec-kitty-charter#815). | Successor milestone. It needs an Architect ruling on who establishes trust before Core executes anything. |
| #341: send declared `emit` actions; generic step events | **Later.** It depends on Events integration, which A3 makes successor work with no version set. | Successor milestone, linked to the Events integration undertaking. Not before. |
| #342: remove `software-dev` special-casing from the runtime | **Mostly absorbed** by FR-014 (capabilities derived from the definition, no table of type ids). There are 28 `"software-dev"` literals in `src/runtime` and `src/specify_cli/runtime` on `main`, and 9 on lane-a. | Lane-a already has 9 left. Check at Mission close and file a small Core ratchet only if any survive; otherwise close as delivered. |
| #343: render activated anti-patterns in review prompts | **Yes.** `review/antipattern_checklist.py` survives on lane-a. A hardcoded, Core-authored checklist is governance content held by Core, against ADR-0007. With a provider, the review prompt should carry what Charter puts in force. Ungoverned, Core should carry none, or what the definition supplies. | Fits Core's backlog as **post-4.0.0**. Whether a clean cut fits the running Mission is the WP owner's call; it is not added to its scope from here. |

**Moving them back without the old confusion.**
- **Labelling.** Give every moved issue the "5.0 successor architecture" milestone (or none), never "4.0.0 release scope" or "CLI 4.x stable". Add an explicit `Depends on:` line naming the Wayfinder record that gates it (roadmap §8 lifecycle undertaking, ADR-0008, the Events integration undertaking). No extra disclaimer text: the milestone carries that meaning.
- **Wayfinder linkage.** The original confusion came from Charter ADRs (0049–0054) prescribing Core's implementation and timing. Moved issues should cite Wayfinder as the authority for *whether and when*, and the Charter ADR only for the *contract shape*. ADR-0006 §1: a component owns its technical contract, the domain owns the meaning.
- **Close or keep in Charter.** #332, #334 and #337 should not move at all. #342 moves only if residue remains.

---

## Capabilities and guarantees to preserve through Saving Grace

| Capability / guarantee | Class | Where it stands |
|---|---|---|
| Execution engine: status fold, the one status read door, lanes, consolidation's gate-before-mutate, the CAS rollback door, the approval stamp, origin freshness, the refusal vocabulary | Stays (Core) | Untouched by Saving Grace. Unshackled Kitty §3 and §6 list the guarantees and capital. |
| `charter context` / governance delivery to harnesses | Stays; implementation goes | Answered by the provider only (`CHARTER_PROVIDER_NOT_ESTABLISHED` ungoverned). #8334 supplies the client. Qualify with R1. |
| Mission Type definitions | Stays; implementation goes | Recorded definition only (I-1). Supply via WP06. Qualify with R2. |
| Harness command delivery and startup refresh | Stays; implementation goes | Core-owned shells (WP09). Broken on the lane until WP09: the attributed reds `test_twelve_agent_parity` and the startup-refresh tests. |
| Pre-review gate binding | Stays, adapted (interim constant, FR-016) | It moves to the declared lifecycle only in the successor lifecycle undertaking (#338/#339). |
| Dispatch with no provider; profile recorded as `profile_verified: false` | Stays, adapted (G-8) | WP08. |
| Review independence, actor attribution, evidence checks | Stays (ruling (c)) | Ambiguous cases go to the Operator before deletion. |
| Upgrade from 3.2.7, migration ledger history | Stays, adapted (G-1, FR-008–010) | Closes the R3 gaps. Open decision D-7/R-4 (one consolidated 3.2.7 → current migration) is still unconfirmed. |
| Charter authoring, activation, DRG, profiles catalogue, interview/synthesis, pack registration | Moves to Charter. The interview's owner is unnamed (D-6/R-6). | Stated loss in WP11. |
| Glossary pipeline, SPDD guidance | Moves to Charter / Open Packs | Stated loss. Fix Wayfinder §2.1 (R5). |
| Runtime decision inputs (`next --answer`, `answer-decision`, RACI) | Disappears (ruling (c)) | The need is recorded as open-packs#433. Bump the orchestrator-api major version. |
| Template override tier, built-in pack, `regen`, `profiles *` | Disappears | Recorded in `removed_commands*.json`. |
| Service vendoring and pins (`spec-kitty service`) | Stays as maintainer/CI tooling (#8370). The Charter service pin is Operator-ruled (#8373). Core never launches Charter (A3) | No action proposed. |

## Cross-repository dependencies

- **spec-kitty-charter.**
  - The released service and client contract (rc.6 now).
  - A Charter release that reads current Open Packs (ADR-0007 condition 1).
  - #810 (research templates) and #815 (relocated needs).
  - ADR-0089, Proposed, which names the fields FR-013 refuses.
  - The nine "Core:" issues above.
- **open-packs.**
  - A release whose Mission Types load in Core's reader (R2).
  - #427 (research templates).
  - #164 (the `analyze` prompt reads `.kittify/charter/charter.md` directly).
  - #433 (decision inputs).
  - #434 (relocated needs).
  - 84 files naming `spec-kitty charter …`.
  - Issue 412 (lifecycle representation).
- **spec-kitty-events.** None for 4.0.0 (A3). The 13.x line reopens the deferred reconciliation of diverging progression records.
- **Wayfinder.**
  - ADR-0011 and ADR-0008 are still Proposed; the 4.0.0 boundary rests on relayed answers.
  - Open decisions R-2, D-7/R-4, D-9/R-7, D-6/R-6, D-3a/R-3.
  - Unshackled Kitty's §8 questions gate R4's structural steps.
- **doc-kitty / Open Reach (#97).** Nothing gates 4.0.0. Open Reach's step-0 Core fixes are owned there; not duplicated here.

## Questions for the Architect

1. **The integrity bar (R4).** Which of #4963, #5905, #7830, #8238, #3926 and #7121, if any, gate 4.0.0? Is "no success while losing work" in the GA checklist to be read as covering them? Also: which list is the "24 RC9 data-loss/integrity defects" the commission refers to?
2. **#8353 timing.** Must Saving Grace WP08/T043 land before 4.0.0 for A2's "governed execution" to count as qualified?
3. **Authority.** When do ADR-0011, ADR-0008 and the Operator rulings recorded in the Saving Grace spec become Accepted in Wayfinder's sense? R1–R5 all lean on them.
4. **R-2.** Confirm the register's reading that an ungoverned project's Mission Type source is Core's (explicit supply), within ADR-0007 §2.

## Limits of this evidence and of the review's independence

- **The commission's "24 defects" list was not found.** Nothing in this repository, the readable traces or the dispatcher's relayed summary (whose four groups list 22 issues) is a list of 24.
- **The Clear Bearings triage report text was not available.** Its groups (G4–G11) are known only through Unshackled Kitty's addendum.
- **Several sources were not readable.** The GitHub API for open-packs and wayfinder returned 403, so open-packs#434 and wayfinder#98 were not read. Op `01MA792Y` was not found on any remote branch. Spec-kitty-charter#815 and doc-kitty#514 were read.
- **The Mission was read from a shallow clone.** Lane-a was measured against the Mission's recorded base, not current `main`. Lane test results were not run.
- **Nothing was executed against product behaviour.** Defect states and PR evidence are as recorded on GitHub. Survivor claims 2–5 were checked against plan text, not reproduced.
- **Independence is limited.** Four delegates (Saving Grace inventory, backlog/defects, Wayfinder digest, and an opposed reviewer) were subagents of this session: same model, same brief author. Their divergence comes from the lens each was given, not independent judgement. The opposed review is summarised in the section below.

## Opposed review (reviewer-renata lens, subagent)

The reviewer spot-checked 10 claims against `main`, lane-a, the planning branch, `gh api` and Wayfinder.

**Confirmed:**
- no `[charter]` extra on `main`;
- `.kittify/doctrine` is absent from the incumbent list;
- T024's wording;
- 28 `"software-dev"` literals on `main`;
- `antipattern_checklist.py` survives on lane-a;
- `src/glossary` and `calibration` are gone on lane-a;
- milestone 11 holds only #5335;
- every cited issue is open.

**Corrections it made to the first draft.** Each was verified by the synthesiser and applied:
- **The Charter service pin.** It is Operator-ruled ("both", made with A3 in view, #8373), so the first draft's objection was dropped.
- **#8353.** It is already routed to WP08/T043.
- **Lane-a literals.** Lane-a has 9 `"software-dev"` literals.
- **#4893.** It may be unreachable after the cut, so it is now a check rather than a gap.
- **R4's defects.** Five of the six are already scheduled ("CLI 4.x stable" / "4.x Work"). R4 is therefore narrowed to a question, and the milestone rebuild is dropped as an implied prerequisite.
- **R1 and R2.** The release-pipeline journey runs were dropped as new obligations that A2/B4 do not require.
- **R5.** The service-machinery retirement decision was dropped.
- **The nine-issue table.** The boilerplate disclaimer was dropped.

**Its bottom line, which this record adopts.** "No new undertaking" holds. What survives is:
- the verified preservation inputs to Saving Grace;
- the release-notes qualification line;
- one quick-start line;
- the integrity-bar question;
- a later text clean-up.
