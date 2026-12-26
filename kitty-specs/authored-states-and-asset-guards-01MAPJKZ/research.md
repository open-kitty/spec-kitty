# Research: Authored states and asset guards (S1b-α)

On 25 Dec 2026 a profile-loaded research squad ran four lenses: generic steps, Events 13 consumption, asset guards, and an opposed scope review. Each lens worked read-only against:
- Core: `main` 5b203a2e, the Mission branch at a1f342c3;
- Events: `origin/main` 8365615, plus the draft client PR #405 at f1752c1;
- Charter: 1f4775e, tagged `contract-charter-v0.2.0-rc.11`, `contract-packs-v0.1.0-rc.6` and `service-v0.1.0-rc.11`;
- Open Packs: `origin/main` 15ca9fc (0.5.0 prepared in the changelog but not released);
- Wayfinder: `origin/main` 8080602.

The planner checked first-hand the findings marked ✔.

## Decisions

| ID | Decision | Rationale | Alternatives considered |
|---|---|---|---|
| D-1 | Execution of pack code is granted in the project, Charter-served packs included. Guard outcomes are passed, failed, unavailable or unauthorised. | Architect ruling 21 Dec, §3 ✔: Charter "establishes applicable governance … this does not confer authority to execute an asset", and the four outcomes must stay apart. Operator ruling 25 Dec (DM 01MAQ8GM7J4SYNS2RZWYRC04YZ). | Activation as trust (the earlier spec): rejected, because it contradicts §3. |
| D-2 | `finalize-tasks` is generic: it works from any authored step. | Research-inquiry has no `tasks` step. `frame-question.prompt.md` ✔ asks for "one Work Package each" but names no mechanism. Operator ruling (DM 01MAQ8GQ5DNTMH7QM6CN9CBEGG). | An upstream Work Package creation contract first: rejected, because it would delay the run. |
| D-3 | Split S1b into α (this Mission) and β. | The opposed review rated the single slice too large and risky. Operator ruling (DM 01MAQ8GS5EB8686Q97H7MN4SK3). | One sequenced Mission. |
| D-4 | Rows are written through the Events write service and its released client. | The "services only" ruling. Events #404 makes the ledger lock Events-owned, so Core's direct writers would no longer exclude the service. Operator ruling (DM 01MAQ8GV65419AA7GFK3SQ01Q4). | The package in-process now, the service in S4. |
| D-5 | The incumbent lifecycle is deleted in α, not β. | An Events 13 row must cite the Mission's recorded `definition`. A Mission whose definition authors no lifecycle has none to cite, and citing a Core-invented one fabricates a definition (direction §3.5). | Keep it until β: not writable under Events 13. |
| D-6 | Closed Missions are refused on read as well as write. There is no compatibility reader. | Direction §3.7 ✔: access "through the appropriate older software"; build no compatibility system. Events 13's `parse_diary` and `reduce` raise `Events12LogError` anyway. | Read-only access in Core: rejected, because it means building a 12.x reader. |
| D-7 | The guard interface is Charter `contract-packs-v0.1.0-rc.6`, no longer provisional. Moved to rc.7 on 26 Dec (D-9); the interfaces did not change. | The tags exist ✔. The packs CHANGELOG lists the guard/1 input under rc.6 "Breaking". The ADR-0054 amendment was accepted on 25 Dec. | — |
| D-8 | `on_transition` is recorded, not executed (26 Dec). | Open Packs v0.5.0 needs it to load at all (R-9). Execution is S4's. Operator ruling (DM 01MARNKGS9YAJR4JMPRTN23ZGD). | Execute `land` now (S4 scope); an overlay that drops the key (the fixture would no longer be the release). |
| D-9 | Take Charter rc.12 in α: authority on edges and steps (26 Dec). | Released mid-Mission; its client is a breaking regenerate (R-10). Operator ruling (DM 01MARNKS01TWY42JTRY1GEGD1V). | Stay on rc.11 and leave authority to S1b-β. |
| D-10 | A resolver port, with no resolver shipped (26 Dec). | Nothing defines how a source is consulted (R-10). Operator ruling (DM 01MARNKWJJGMX9DCW8A5HH0S5V). | A `file:` resolver with a Core-invented format. |
| D-11 | The authority record goes on the row through an Events field (spec-kitty-events #429, in 13.0.0), written by WP06 since the Option C re-plan (26 Dec). | The row schema is Events'. Operator ruling (DM 01MARNM05GCCZFW2KV7F85Q561). | A Core-side annotation row. |
| D-12 | Authority never blocks for now; force does not bypass authority (26 Dec). | No resolver exists, and apart from Charter governance no authority retrieval exists. Operator rulings (DM 01MARP9T6N420K2ANDKEMJ41ED, "Never block for now"; DM 01MARP9XKE14B02Z3YSTZFY29G, "Force doesn't bypass"). Transitional departure from ADR-0097 d5 / Keystone D7, retired with the first real resolver. | Refuse an unavailable source (D7); force bypasses authority. |
| D-13 | Guarantee review (26 Dec): keep one generic Core invariant (only content covered by a recorded acceptance lands, re-keyed off state names); keep review independence and owned-file evidence as interim checks until a definition declares the guard; retire the rest as incumbent methodology; keep canceled-content and line attribution, re-keyed ("Both, keep attribution", DM 01MASV9YAKVJ52D6WBXNSCMFQV, superseding the retirement in 01MASSD87T65KYFAC7CHP35E02); force bridges guards only, on declared edges; terminal means terminal (DM 01MASVE6ABTG14NRCDNFDK1V94) (R-12). | Events dropping a rule does not commission Core to reproduce it (the Operator's clarification, DM 01MASSAXYSRYH01CRHPMT1Q9T5). Operator rulings (DMs 01MASSBTG68SMCEZDNRXAV42TP, 01MASSCCSRCQKT99VHETGTQFJZ, 01MASSCKJV0A08JZZH0FJP28R1, 01MASSD87T65KYFAC7CHP35E02, 01MASSDEFA844XX33R5JWQA7AR, 01MASSDN0Q7VZ1BD3S90NTC0B6). | Keep every per-event walk with its rules unchanged (the earlier re-plan); keep canceled-content attribution until S4 (the opposed lens). |

## R-1: Guard parameters (settled: generic names; Operator ruling 25 Dec, Decision Moment 01MAQAGA9YH0R5RM8AV8S597AN)

Ruling: Core publishes `repository_root`, `mission_directory`, `work_package_id` and `workspace`. The Lab renames the guards' `inquiry_workspace` to `mission_directory` before Open Packs 0.5.0 ships (open-packs#511, branch `op/guard1-input-parameters`). No Charter change.

Background:

- **The contract.** The released `guard-1.input` ✔ (`additionalProperties: false`) carries execution-time input only under `parameters`, in snake_case. It fixes no key, `repository_root` included.
- **The specimen.** The research-inquiry guards on Open Packs main ✔ read top-level `repository_root`, `work_package_id` and `details.inquiry_workspace` (`evidence_cited_guard.py:6-9, 71-96`), still marked provisional. Against a conformant Core they answer 2, which is unavailable.
- **Plan.**
  - Core publishes a generic set of execution facts as parameters: `repository_root`, `mission_directory`, `work_package_id`, `workspace`.
  - The pack reads those names, or its guidance maps its own name to one of them.
  - Core adds no Mission-Type key (C-004). The Root Dispatcher was asked to route this to #507's owner (25 Dec).
  - If Charter prefers a structured parameter declaration in `guard.schema`, that is upstream work. Core then reads it.
- **Workspace (opposed finding C).** The specimen keeps evidence in the Mission directory, while lane worktrees hold Work Package work. `mission_directory` resolves to the Mission's PRIMARY planning directory, the same path `frozen_definition` reads. The guard reads, so no lane is needed. This is to be confirmed with #507.

## R-2: The `definition` reference on rows

- **The schema.** Events 13 `DefinitionRef` ✔ (`diary.py:193-238`) takes three non-empty, printable strings with no leading or trailing whitespace: `{lifecycle_id, definition_ref, revision}`.
- **Mapping.** As agreed with the Events session for WP10:
  - `lifecycle_id` = the recorded lifecycle id;
  - `definition_ref` = the Mission Type id (`definition.id` in `provenance.yaml`);
  - `revision` = `sha256:<digest>` of the recorded definition, the fingerprint `frozen_definition` already verifies.
- **First row.** A Work Package's first row has `from_lane: null`.
- **Mission-level rows.** The 25 Dec ruling 2 says every row carries `definition`, Mission-level rows included. That waits on Events #402's Mission-level shape, so S1b-α covers work-package rows only (FR-001). When #402 lands, the Mission-level rows follow in S4, or in α if it lands first.

## R-3: What Events 13's fold no longer guarantees

Events 13 folds by continuity only ✔ (`diary._fold_continuity`; `COMPATIBILITY.md:27`). A row whose `from_lane` is not the held state is reported as an anomaly and not applied. There is no force exemption, terminal set, rollback family or #4941 approval lift.

What Core relied on, and how it is kept:
- **Legality and terminals.** Core decides at the move, against the recorded lifecycle (S1). A terminal is never left, forced or authored ("terminal means terminal", Decision Moment 01MASVE6ABTG14NRCDNFDK1V94); a reopen runs from the accepting state along an authored edge.
- **Force.** A forced move still writes `from_lane` equal to the held state, so it stays continuous. The force rule (actor plus reason) remains Core's integrity check (FR-009).
- **Concurrent writers and the #4941 class.** The single write service serialises appends under its ledger lock (D-4). Before it writes, a writer reads the held state, and a stale `from_lane` is refused (`stale_from_lane`). So a rejection minted against an earlier view is refused rather than silently reordered.
- **Rows that are not applied (a cross-branch union of status logs).** This is the residual risk. Core reads the anomalies the read service serves in a Work Package's history (IC-08), and any anomaly refuses the read by name (`STATUS_LOG_DISCONTINUOUS`) instead of showing a state the log does not support. Merge-driver behaviour on the coordination branch is to be checked in IC-02 (R-4).

## R-4: Placement and commit under the service (superseded 25 Dec: Events owns persistence, spec C-008)

Superseded by the Operator's rulings (Decision Moments 01MAQE78YVFPFHC1SV2XDPKB4P, 01MAQE7HSRH8VBEY1CEB12AAJY). The service owns its ledgers' location and persistence, and Core does no git work for status. What follows is kept as history.


- **Today.** Core writes the log, then commits it to the coordination or Mission branch (`BookkeepingTransaction`, the status-surface guard).
- **Under #404.**
  - The service is launched with a root directory and runs no git.
  - The lock is Events-owned, per ledger file.
  - `RequestContext` likely becomes `actor` plus `missionDirectory`, relative to the root.
- **Plan.**
  - Core resolves the status surface's checkout (the coordination worktree or the Mission branch checkout) as today.
  - It launches or reaches the service rooted there and appends through the client.
  - It then commits as today.
  - The commit door's lost-events guard stays.
- **Open.** One service per checkout root, or one per repository with `missionDirectory` relative to it: settled by the launcher contract the Events implementer will send (25 Dec message).
- **Settled since (26 Dec).** `RequestContext` is `{actor}` only and closed; the Mission is the path id, and no route takes `missionDirectory` (spec-kitty-events PR #419). The write service runs as `serve --root <main working tree> --state-dir <gcd>/spec-kitty-write-service`, one ledger per `mission_id` per root, and Core does no git work for status (C-008), so the commit steps above are retired. The read service's launcher contract is asked of Events for 13.0.0 (spec-kitty-events #434).

## R-5: Running guard code

- **Process.** Reuse `review/pre_review_gate.py`'s process-group launch, signal and reap (`:304-436`), hoisted to `kernel/` and shared. Run `runtime entry args…` with no shell.
  - Feed: input on stdin, size-capped. Read: stdout, capped. Environment: minimal, with no credentials. `cwd`: the recorded `assets/`.
  - Python is `sys.executable` if it meets `min_version`. Otherwise the outcome is unavailable.
  - TERM grace 1 s, then KILL, keeping inside timeout plus 2 s.
- **When.** Guards are evaluated before the status write, outside the ledger lock and the commit transaction, so a slow guard holds no lock.
- **Not enforced.** `limits.network: false` and a read-only repository can't be enforced portably. FR-008's notice says so; the Architect's §3 accepts reuse of established mechanisms over a bespoke sandbox.

## R-6: Supply chain (DIRECTIVE_051)

| Dependency | Source | Integrity | Notes |
|---|---|---|---|
| `spec-kitty-events` 13.x | core's release index | `uv.lock` hash = the release's `SHA256SUMS`; drift check | No v13 tag yet (C-001) |
| Write-service client | core's release index, published with `service-v*` (Events #405) | Same as above | The index must serve it; `build_simple_index.py` gains the project |
| Write-service build | `pins/write-service.source.yaml` (tag, commit, sha256 per asset), `spec-kitty service vendor` | Digest-verified on fetch | Java 25, or native where built |
| `openkitty-charter-client` 0.2.0rc12 | core's release index, from `contract-charter-v0.2.0-rc.12` (published 26 Dec 00:43 UTC) | Lock hash = the wheel's published sha256 | The index served rc12 when checked on 26 Dec. Replaces rc11 (D-9) |
| Charter service `service-v0.1.0-rc.12` | `pins/charter-service.source.yaml` via `spec-kitty service vendor` | `SHA256SUMS` (jar `55365a5570d5d6c989ffc358409a501e88aefda96205ee01333cc6b18c8844d9`) | Released 26 Dec 01:13 UTC at 96419b4; main pins rc.10. The attestation check needs GitHub API access to the Charter repository, which this planning session now has |

No new third-party dependency. The adversarial pass over these pins is deferred to the pin work package, when the artifacts exist. Its dispositions will be recorded here.

## R-7: Scope the opposed review raised, and where it goes

| Finding | Disposition |
|---|---|
| FR-014 cancels Work Packages, not the undertaking | Moved to S1b-β with §3.3. Undertaking cancellation stays in S4 (direction §2: available throughout an active undertaking). β states it as an operator act, not a Core-owned state. |
| FR-003 versus the 9-name `Lane` enum and C-005 | FR-003 is about *Events* vocabulary and rules. Core-local constants used by consolidation and acceptance stay until S4 and S1b-β. |
| `doing` → `in_progress` alias would rewrite an authored `doing` | IC-03 removes the alias from every input boundary for Missions with a recorded lifecycle. All Missions have one after IC-04. |
| Accept and consolidate never reach `accepted`/`rejected` | The S4 scope (C-005). The release candidate's research run demonstrates conclusion (`end`); it does not land through consolidate. This is to be stated in S6's journey. |
| Status display keyed to 9 names | `agent tasks status` and progress read the recorded lifecycle's states (IC-02/IC-03). |
| `cave-dev`/`qa` have WP steps without a lifecycle | Upstream (Lab): they run here as Missions without Work Packages. Raised with the Root Dispatcher. |
| SaaS reader gate (24 Dec) dropped from C-001 | Restored as "every maintained reader on 13"; the unmaintained SaaS is out of scope (Operator ruling, 25 Dec). |

## R-8: Specimen matrix baseline

At S1 (`5b203a2e`) with Open Packs c17bec1, research-inquiry stops at supply with `LIFECYCLE_NOT_RECORDABLE`. Each concern re-runs the matrix with:
- supply;
- create;
- Work Package creation;
- `proposed→investigating`;
- `investigating→challenged` (guard);
- the `challenged→investigating` back-edge;
- `challenged→accepted`/`rejected`;
- step transitions to `publish-findings` and `end`.

Each run reports the first refusal.

## R-9: `on_transition` in Open Packs v0.5.0 (26 Dec 2026)

- **What blocked WP01.** v0.5.0 (1db6950a43) puts `on_transition: [{executor_action: land}]` on the foundation work-package lifecycle's `approved -> done` edge ✔ (`packs/foundation/lifecycles/work-package.lifecycle.yaml:65`). Core's transition reader accepts only `from`, `to`, `event` and `guard` ✔ (`LIFECYCLE_TRANSITION_FIELDS`), so supply refuses software-dev with `MISSION_DEFINITION_UNSUPPORTED_FIELD`. The WP01 implementer found it before any edit (WP01 history, 26 Dec 02:52).
- **The contract.** Packs contract rc.6 ✔ added `on_transition`: an ordered list, each entry exactly one of `executor_action: <id>` (optional `config`), `run: {asset, config?}` or `emit`. Charter rc.11 serves them as `MissionLifecycleTransition.actions`. ADR-0096: Charter declares them, the executor performs them.
- **Ruling.** Record, don't execute (D-8). The action is kept on the edge, under the fingerprint; supply names it (`TRANSITION_ACTION_RECORDED`). WP04 and WP11 were approved without it (WP04 T017 accepted it only "if Charter rc.6 requires it"; WP11's notice was conditional on WP04), so a new WP16 adds both.
- **Pack layout at v0.5.0** ✔: `research` is in `packs/planning-analysis`, `qa` in `packs/quality-assurance`, `documentation` in `packs/writing`, `cave-dev` in `packs/cave-kitty`, and `research-inquiry` in `packs/analysis-research`. Only `software-dev` and `plan` stay in `packs/foundation`.
- **No `authority` yet.** v0.5.0 pins the packs contract rc.6 ✔ (`charter.lock.yaml`), so no edge declares `authority`.

## R-10: Charter rc.12 and ADR-0097 (26 Dec 2026)

Sources ✔: `docs/adr/0097-a-definition-declares-the-authority-a-decision-requires-and-an-activation-may-name-its-source.md` (Accepted and built 25 Dec); `contracts/charter/CHANGELOG.md` 0.2.0-rc.12; `contracts/packs/CHANGELOG.md` 0.1.0-rc.7. All three tags are at 96419b4.

- **What rc.12 brings.**
  - `authority: <role token>` on a lifecycle `Transition` (packs rc.7, additive), served as `MissionLifecycleTransition.authority`, absent when undeclared, carried onto every edge a `"*"` or list `from` expands to.
  - `ActivationConfig.authoritySource {uri}` (charter rc.12, breaking for a generated client): served by `getActivation`, not by `listActivations`. The `uri` is a scheme, a colon and no whitespace, at most 2048 characters. Charter never fetches or checks it.
  - A step's `role` is the authority kind its decisions require (decision 1), covering an explicit transition and the implicit move to the next step. A step that moves a Work Package across an edge is under both authorities (decision 2).
  - The packs interfaces (guard/1, action/1) and `guard.schema.json` are byte-identical to rc.6; only `lifecycle.schema.json` and `mission-type.schema.json` changed.
- **What Core must do (decision 5, Keystone D7).** No source: take the decision, recorded as asserted. Source answering: refuse an actor who does not hold the kind. Source unavailable: report it and refuse only the decisions that require an authority. Never infer authority from a step name, state, passed guard, capability or profile selection. Record who decided and under which authority.
- **What is missing: a source protocol.** ADR-0097 names the source but defines no protocol, file format or URI scheme; Charter "does not fetch, resolve, check or mediate what it names", and connection and credentials are consumer configuration. Anything Core built would be a Core-invented format. Hence D-10: a port keyed by URI scheme and no resolver. Every named source is unavailable until a resolver exists; D7 would refuse, but for now Core reports it and the move goes through as asserted (D-12).
- **The record.** The Events 13 row has no member for it. Core asked Events for one (spec-kitty-events #429, opened 26 Dec: optional `authority: {kind, basis, source}`, also on Mission-level step rows if #402's route carries them). #429 joins Events 13.0.0 (Operator via the Root Dispatcher, 26 Dec), so the record is written when Core adopts 13.0.0 (WP05); until then it is enforced and shown in output only (D-11).
- **Step-driven moves in α.** `next` performs step transitions, and `agent action implement/review` make the moves a step declares in `work_package_moves` (software-dev `implement`, role `implementer`). So step `role` authority applies in α at those two places; S1b-β's generic step execution inherits it. `move-task` and `agent status emit` are operator moves, not step acts: only the edge's authority applies.
- **Out of scope here.** Cancelling the undertaking always requires `operator` (open question 1). Undertaking cancellation is S4's, so the rule is built there (spec C-009). The foundation `cancel` edge declares `authority: operator` only once Open Packs moves its packs pin (decision 6).

## R-11: The Events 13.0.0 full cut (Option C, 26 Dec 2026)

- **Ruling.** Operator, Option C, first-hand in S1b-α ("Yes, re-plan around clients"; Decision Moment 01MASP5FVGR4QYDJE07CQVRAE1). Verbatim ruling: spec-kitty-events `kitty/mission-events-13-full-cut-01MASNQX` @ `f1ce85ae`, `kitty-specs/events-13-full-cut-01MASNQX/research/operator-ruling-full-cut.md`.
- **The interface Core plans against.** Same ref: `research/interface-proposal.md` (revision 2; §2 wire semantics, §3 write forms and refusals, §4 the one fold F0–F14 and the projections, §5 launching, §9 the 16 Core items) and `research/mission-plan.md` (Events WP01–WP07; one `v13.0.0` line; rc then final). Read them there; this file does not restate them.
- **Core's inventories it was built from.** `research/core-projection-needs.md` and `research/core-events-consumption-map.md` (this Mission, lane-q `8367022c05`, `spec-kitty-events==12.0.0`).
- **What changes for this Mission's research.**
  - R-3: Events 13's one fold already drops the #4941 lift, the claim sidecar and the verdict clear on a forced exit (proposal §0). Core does not re-create them: the guarantee review (R-12) retired each as incumbent methodology, and kept only the acceptance-coverage invariant and two interim checks (WP06 T104 to T106).
  - R-4: still superseded; under the cut Core also retires the guards that protected a git-held status log (plan, "Core-owner decisions": §9 item 10, confirmed by the Core owner 26 Dec 2026).
  - R-6: the supply-chain review covers the two generated client wheels and the service pins; `spec-kitty-events` leaves the dependency set (WP08).
- **Core-owner positions on §9** are tabled in plan.md; item 13 (seeding) is overridden: Core does not seed.
- **Verified first-hand by the planner (26 Dec):** the ref and its five files exist at `f1ce85ae`; `services/client.py` is a stdlib launch client (item 16); `build_simple_index.py` `EXTERNAL_SOURCES` serves `spec-kitty-events` today, and earlier Core releases still resolve it from that index (so WP05 adds the clients and keeps it); `commit_introducing_status_event` is used by `review/wp_range.py` and `consolidation/wp_evidence.py` (item 10); `events/sanitizer.py` holds the session-timestamp rewrite (item 8).

## R-12: Guarantee review (Operator rulings, 26 Dec 2026)

- **Clarification.** Events dropping a methodological rule does not commission Core to reproduce it. Each incumbent mechanism is kept only for a legitimate guarantee, through a definition-driven capability or a generic Core invariant, and retired otherwise. Relayed from the Events implementer through the Root Dispatcher, confirmed first-hand (Decision Moment 01MASSAXYSRYH01CRHPMT1Q9T5).
- **Method.** A profile-loaded squad reviewed the mechanisms in `research/core-projection-needs.md` §0 and §4. The lenses were architect-alphonso, analyst-annie, and reviewer-renata as the opposed lens. The squad was read-only, with no prototyping. The lenses agreed on the retire list and on the one invariant. The opposed lens dissented on canceled-content attribution (it preferred to keep it until S4) and found the hand-off gap in review independence.
- **Rulings** (each first-hand, Decision Moments in plan.md):
  - "Adopt as proposed" (01MASSBTG68SMCEZDNRXAV42TP);
  - "Guard upstream; Core keeps until then", twice (01MASSCCSRCQKT99VHETGTQFJZ, 01MASSCKJV0A08JZZH0FJP28R1);
  - ~~"Reduce to acceptance coverage" (01MASSD87T65KYFAC7CHP35E02)~~: superseded entirely by "Both, keep attribution" (01MASV9YAKVJ52D6WBXNSCMFQV, below);
  - "No: force bridges guards only" (01MASSDEFA844XX33R5JWQA7AR);
  - "File upstream issues" (01MASSDN0Q7VZ1BD3S90NTC0B6): Charter #897, Open Packs #531.
- **Verified first-hand by the planner (26 Dec):**
  - Open Packs v0.5.0 `packs/foundation/lifecycles/work-package.lifecycle.yaml` guards `in_progress -> approved` and `in_review -> approved` with `review-approved` only, declares no `done -> planned`, `for_review -> in_progress` or edge out of `canceled`, and carries `executor_action: land` on `approved -> done`.
  - On lane-r (`c9a289c4c4`), `status/transitions.py::_check_recorded_move` returns early on `force`, before the edge lookup, so force bridges a missing edge today.
  - `consolidation/no_implementation_attestation.py` records a forced self-transition.
  - Both upstream issues exist and are open.
- **Consequences recorded in the plan** ("Planner applications"):
  - how Core reads which edges accept;
  - what the execution grant is;
  - where the no-implementation attestation moves;
  - ~~that an acceptance covers a canceled Work Package's content it reached~~: reversed by the Operator ("Keep the canceled refusal", Decision Moment 01MASTTDMKW2N6WMJKJYDT6YP7); `CANCELED_REACHABLE_VIA_DEPENDENCY` is kept, re-keyed off state names.
- **Canceled refusal scope, decided** (Operator, first-hand via AskUserQuestion, 26 Dec 2026, "Both, keep attribution"; Decision Moment 01MASV9YAKVJ52D6WBXNSCMFQV). The two earlier rulings pulled against each other: "Reduce to acceptance coverage" retired the per-WP and line attribution, while "Keep the canceled refusal" kept a canceled Work Package's content refused inside an accepted tip. A canceled Work Package's content reaches an accepted tip (1) through a fully canceled dependency lane or (2) on a lane shared by an accepted and a canceled Work Package; refusing (2) needs the attribution. The ruling covers both and keeps the machinery: `consolidation/wp_attribution.py`, `line_attribution.py`, `Divergence.canceled_content` and the closed world for mixed lanes, re-keyed off state names ("canceled" is the definition's declared terminal outcome, otherwise a terminal state the `land` edge does not enter; windows open at the execution grant), reading the served history, a Core check until S4 executes `land`. It supersedes 01MASSD87T65KYFAC7CHP35E02 entirely and widens 01MASTTDMKW2N6WMJKJYDT6YP7 to shared lanes; the opposed lens's dissent above is thereby upheld. The canceled-superseded attestation was left open: its record, a forced `canceled -> canceled` self-transition, is ruled out by the terminal ruling below. Decided next (below).
  - The accepting-edge reading and `ACCEPTANCE_NOT_DECLARED` were confirmed by the Operator ("Yes, refuse by name", Decision Moment 01MASTTH4ZTWK1D8WMW98P6M1H); the execution grant as the claim unit and the attestation on the accepting move were confirmed by the Core owner (26 Dec 2026).
- **Upstream gap, decided.** Under "force bridges guards only", a forced operator withdrawal from review (`for_review -> in_progress`), a reopen from `done` (`done -> planned`) or leaving `canceled` needs an authored edge. Open Packs v0.5.0 declares none of them. The Operator ruled "Author them in Open Packs" (26 Dec 2026, Decision Moment 01MASTTMMYDYFRQFSMWGHN0QE3): they are authored as foundation lifecycle edges within Open Packs #531's scope, with `authority` where they are overrides; the #531 implementer has been asked. Until they ship, Core refuses these moves under the force ruling and invents no edge. WP06 T104 still reports every forced path whose outcome changes.
- **Terminal reopen, decided** (Operator, first-hand via AskUserQuestion, 26 Dec 2026, verbatim: "terminal means terminal, a reopen can go from "accepted" to planned if there is good reason to, and on operator authority"; Decision Moment 01MASVE6ABTG14NRCDNFDK1V94). The #531 implementer authored the withdrawal (`for_review -> in_progress`, event `withdraw`, `authority: operator`, guard `review-ref`; commit 184c4c2c) but not `done -> planned` or an exit from `canceled`: both are `terminal: true`, and the packs schema defines terminal as "no transition leaves it". The ruling narrows 01MASTTMMYDYFRQFSMWGHN0QE3: no move leaves `done` or `canceled`, forced or authored, self-edges included; the only reopen is an authored edge from the accepting state to `planned` (`approved -> planned`), on `operator` authority, with a reason. Open Packs #531 now carries both edges.
- **Canceled-superseded attestation, decided** (Operator, first-hand via AskUserQuestion, 26 Dec 2026, "Keep as an authorised annotation"; Decision Moment 01MASX80TY8X3N49VD3BSHH2XX). Kept, recorded as an annotation on the canceled Work Package rather than a transition, admitted only on `operator` authority (WP17's resolver port, asserted for now) and always with a reason. `consolidate` reads it from the served history; it lifts only the attribution-evidence refusals, never a FAIL or unreadable history, and exempts lane commits up to the `lane_head` stamped on it. Checked against the Events 13 interface proposal (`1b457fd4`): an annotation on a terminal Work Package is accepted (continuity is a transition check), but `AnnotationDelta` is closed, its one open member is the `review` slot, and `policy_metadata` and `authority` are transition-only, so the record has nowhere to go. Raised as an Events dependency in C-001 (plan) and WP06.
