# Implementation Plan: Authored states and asset guards (S1b-α)

**Branch**: `kitty/mission-authored-states-and-asset-guards-01MAPJKZ`, landing on `feat/authored-states-and-asset-guards`, then a PR to `main` | **Date**: 2026-12-25 | **Spec**: [spec.md](spec.md)
**Input**: Mission specification from `kitty-specs/authored-states-and-asset-guards-01MAPJKZ/spec.md`

## Summary

S1b-α lets Core run a work-package lifecycle it did not know in advance, under the state names its author chose, and the pack guard code the project allowed to run:
- Status rows move to Events 13's forms (`TransitionRow` and `AnnotationRow` with `kind` and `definition`; one Mission envelope). They are written and read only through the Events services, via their generated clients; Core keeps no reducer and reads the projections Events serves (Events 13 full cut, Option C).
- Missions with Events 12 rows are refused by name, closed and kept.
- Core's built-in incumbent lifecycle is deleted, because a definition without a lifecycle has none.
- Any authored step can create Work Packages.
- `asset:` guards run under Charter's released guard/1 interface, only where the project has granted their pack execution. Each guard outcome is reported as one of four, kept apart.

Two releases on 26 Dec widened α (Operator rulings, 26 Dec 2026):
- `on_transition` actions on a lifecycle edge are recorded, not executed (FR-016); execution is S4's.
- Charter rc.12: an edge's `authority` and a step's `role` are applied at the move, against the activation's authority source through a resolver port with no resolver shipped (FR-017, FR-018). The record on transition rows is written by the work-package cut-over, WP06, on Events 13 (spec-kitty-events #429; FR-019).

The demonstration target is research-inquiry (Open Packs `packs/analysis-research`). S1b-β, a second Mission, follows with generic step execution, independent progression and Work Package cancellation (spec, "Moved to S1b-β").

Planning rulings (Operator, 25 Dec 2026), each recorded as a Decision Moment:

| Decision | Ruling | Decision Moment |
|---|---|---|
| Asset trust | Granted in the project for every pack, Charter-served included; four outcomes kept apart (Architect ruling 21 Dec §3) | 01MAQ8GM7J4SYNS2RZWYRC04YZ |
| Work Package creation | Generic `finalize-tasks` from any authored step; the pack's guidance names it (Open Packs #507) | 01MAQ8GQ5DNTMH7QM6CN9CBEGG |
| Slice shape | Split: this Mission is S1b-α; S1b-β follows; the release candidate waits for both | 01MAQ8GS5EB8686Q97H7MN4SK3 |
| Write route | Through the Events write service via its released client; Core's direct writes retired | 01MAQ8GV65419AA7GFK3SQ01Q4 |
| Read route | Through the Events read service via its released client, in this Mission; Core parses no status log | 01MAQ93ANZXV38N132XNQ5M67K |
| Transition actions (26 Dec) | Record, don't execute: `on_transition` accepted and recorded; execution is S4 (WP16) | 01MARNKGS9YAJR4JMPRTN23ZGD |
| Charter rc.12 (26 Dec) | Take rc.12 now: client 0.2.0rc12, packs contract rc.7, service rc.12; authority applied per ADR-0097 d5 (WP17) | 01MARNKS01TWY42JTRY1GEGD1V |
| Authority source (26 Dec) | Port, no resolver: a named source with no resolver for its URI scheme is unavailable | 01MARNKWJJGMX9DCW8A5HH0S5V |
| Unavailable authority (26 Dec) | Never block for now: an unqueryable source or a down provider is reported, the move goes through as asserted; `AUTHORITY_NOT_HELD` only from a resolver, live with the first real one (transitional departure from ADR-0097 d5 / Keystone D7) | 01MARP9T6N420K2ANDKEMJ41ED |
| Force and authority (26 Dec) | Force doesn't bypass authority (WP17 T082) | 01MARP9XKE14B02Z3YSTZFY29G |
| Authority record (26 Dec) | Ask Events for a field (spec-kitty-events #429, in 13.0.0); enforced by WP17, recorded by WP05 when it adopts 13.0.0 | 01MARNM05GCCZFW2KV7F85Q561 |
| Events 13 sequencing (26 Dec) | Prep WP now + fold into WP05: WP18 (T038, T041, the zeitgeist bound) lands on Events 12 (done). Under Option C there is no pin bump of a Python package: T039 and T040 go with the cut-over (WP06), the payload builders (T087) with the Mission rows (WP15) | 01MASGBG66E2PQ8TDJQJJKMH5D |
| Read-service launcher (26 Dec) | Ask Events for 13.0.0: spec-kitty-events #434, a launcher contract mirroring the write service's; an external gate item | 01MASGBMSBMAQ1QH8EZ0ZQ6K70 |
| Served actor basis (26 Dec) | Use the one Events offers. Its premise (no model served) is overtaken by the full cut, which serves the actor as written; the separation rule below is unchanged (FR-020, revised) | 01MASGBS5MJAZFXC1VDHY892CD |
| Served-actor separation (26 Dec) | role + profile / tool: independent when the roles differ and the profile or the tool differs; a role difference alone never separates | 01MASHG67RP3Y482Z5EJ4J2HHD |
| ~~Closed-Mission discriminator (26 Dec)~~ | **Superseded** by 01MASHVV1J2M2XNFXT3SX6YT70: ~~`meta.json` marker `status_ledger: "events-13"`; `MISSION_CLOSED_EVENTS_12` / `MISSION_LEDGER_MISSING`~~ | 01MASGBXV8RNGBYRT2MYCZR486 |
| Closed Missions, one code (26 Dec) | Adopt one-code design: before any status read or write, no ledger in the service (`404`), `EVENTS_12_LOG` or `ledger: events_12` → `MISSION_LEDGER_NOT_FOUND`, nothing written, message names both routes; only `agent mission create` starts a ledger; a `404` never reads as empty; the refusal lands with or after WP15's create-time write (WP07 depends on WP15). No marker, no discriminator | 01MASHVV1J2M2XNFXT3SX6YT70 |
| `MissionNextInvoked` (26 Dec) | Retire it (WP15) | 01MASGC2E0CR4T75DPBNMESCCK |
| `ProjectInitialized` (26 Dec) | Retire it, with its `.kittify/canonical-events.jsonl` write and that file's readers (WP15) | 01MASGC7MC7G20RYWWD1AMAYW4 |
| **Events 13 full cut, Option C (26 Dec)** | Yes, re-plan around clients. Core consumes Events only through the OpenAPI contracts with the generated clients (custom clients permitted); no Python `spec-kitty-events` dependency; Core does not re-fold the ledger: Events serves the factual projections and Core interprets them, its per-event walks included; no compatibility adapters, fallbacks, duplicate writers or migration machinery; launching kept apart from the ledger; breaks documented honestly; reconcile with Wayfinder, the Events charter and ADR-0011. First given in the Events implementer's session, relayed verbatim, confirmed first-hand in S1b-α. Re-plans WP05–WP10, WP12, WP13, WP15 | 01MASP5FVGR4QYDJE07CQVRAE1 |
| Guarantee review (26 Dec) | Yes: guarantee review first. Removing a methodological rule from Events does not commission it in Core; keep a mechanism only for a legitimate guarantee, realised through a definition-driven capability; retire what merely preserves incumbent methodology; port nothing mechanically. Relayed from the Events implementer, confirmed first-hand | 01MASSAXYSRYH01CRHPMT1Q9T5 |
| Retire and keep (26 Dec) | Adopt as proposed: retire the incumbent methodology listed under "Guarantee review"; keep one generic Core invariant, only content covered by a recorded acceptance lands, re-keyed onto the authored accepting edge and the execution grant, a Core check until S4 executes `land` (FR-021, FR-024; WP06 T105, T106) | 01MASSBTG68SMCEZDNRXAV42TP |
| Review independence (26 Dec) | Guard upstream; Core keeps until then: `REVIEW_NOT_INDEPENDENT` stays as an interim check (DM 01MASHG67's rule), reading every implementer actor of the review cycle (hand-off gap closed); retired once a definition declares the guard (Charter #897, Open Packs #531; FR-020, FR-025) | 01MASSCCSRCQKT99VHETGTQFJZ |
| Implementation evidence (26 Dec) | Guard upstream; Core keeps until then: `IMPLEMENTATION_MISSING` / `OWNERSHIP_UNRESOLVED` stay as an interim check until a definition guards accepting edges with `implementation-ready` (Open Packs #531); no planning-window port beyond what the interim check needs (FR-025; WP07 T097) | 01MASSCKJV0A08JZZH0FJP28R1 |
| ~~Canceled content (26 Dec)~~ | **Superseded** by 01MASV9YAKVJ52D6WBXNSCMFQV: ~~Reduce to acceptance coverage: `wp_attribution`'s canceled-content and line attribution (#5046, #6309) and the canceled-superseded attestation retire; uncovered content, a canceled Work Package's included, refuses through FR-024 (WP06 T105)~~ | 01MASSD87T65KYFAC7CHP35E02 |
| Force (26 Dec) | No: force bridges guards only. Force (actor and reason recorded, never bypassing authority) overrides the guards of a declared edge; a forced move across an undeclared edge is refused; an escape route is an authored edge (FR-009; WP06 T104) | 01MASSDEFA844XX33R5JWQA7AR |
| Upstream guards (26 Dec) | File upstream issues: Charter #897 (built-in independence guard) and Open Packs #531 (`implementation-ready` and independence on approving edges; `dependency-ready` and `review-approved` made name-free); issue matrix `deferred-with-followup` | 01MASSDN0Q7VZ1BD3S90NTC0B6 |
| Canceled dependency refusal (26 Dec) | Keep the canceled refusal: reverses planner application (d). `CANCELED_REACHABLE_VIA_DEPENDENCY` (#5569, #5613) is kept, narrowly: a fully canceled dependency lane's content reachable from an accepted lane is refused even when it sits inside the accepted package's reviewed tip; "fully canceled" is re-keyed off state names onto the definition's declared terminal outcome or its canceled state (WP06 T105, T106). Canceled-content and line attribution and the canceled-superseded attestation still retire (01MASSD87T65KYFAC7CHP35E02); for this one refusal this ruling supersedes that one. Widened to shared lanes by 01MASV9YAKVJ52D6WBXNSCMFQV, which keeps the attribution too | 01MASTTDMKW2N6WMJKJYDT6YP7 |
| No declared acceptance (26 Dec) | Yes, refuse by name: confirms planner application (a). Accepting edges are the edges into the state the `land`-carrying edge leaves (Open Packs v0.5.0: the edges into `approved`); a lifecycle that declares no `land` has no accepting edge, and consolidate refuses its code-lane content `ACCEPTANCE_NOT_DECLARED` (FR-024; WP06 T106) | 01MASTTH4ZTWK1D8WMW98P6M1H |
| Canceled refusal scope (26 Dec) | Both, keep attribution: resolves the conflict between 01MASSD87T65KYFAC7CHP35E02 and 01MASTTDMKW2N6WMJKJYDT6YP7. A canceled Work Package's content is refused even inside an accepted tip, (1) through a fully canceled dependency lane (`CANCELED_REACHABLE_VIA_DEPENDENCY`) and (2) on a lane an accepted and a canceled Work Package share (`Divergence.canceled_content`, the mixed-lane attribution refusals). The per-WP and line attribution (`consolidation/wp_attribution.py`, `line_attribution.py`, the closed world for mixed lanes) is kept, re-keyed off state names ("canceled" is the definition's declared terminal outcome, otherwise a terminal state the `land` edge does not enter), reading the served history, a Core check until S4 executes `land` (WP06 T105, T106). Supersedes 01MASSD87T65KYFAC7CHP35E02 entirely. The canceled-superseded attestation was left open; decided by 01MASX80TY8X3N49VD3BSHH2XX (row below) | 01MASV9YAKVJ52D6WBXNSCMFQV |
| Authored escape routes (26 Dec) | Author them in Open Packs: resolves analysis G2. `for_review -> in_progress` (withdraw from review) ~~, `done -> planned` (reopen) and an exit from `canceled`~~ are authored as foundation lifecycle edges within Open Packs #531's scope, with `authority` where they are overrides. Until they ship, these moves are refused under the force ruling; Core invents no edge (FR-009; WP06 T104, WP12 T058, WP13 T063). **Narrowed** by 01MASVE6ABTG14NRCDNFDK1V94: no route leaves `done` or `canceled`; the reopen runs from `approved` | 01MASTTMMYDYFRQFSMWGHN0QE3 |
| Terminal reopen (26 Dec) | "terminal means terminal, a reopen can go from "accepted" to planned if there is good reason to, and on operator authority" (verbatim). `done` and `canceled` are terminal: no move leaves them, forced or authored, self-edges included. The only reopen is an authored edge from the accepting state to `planned` (foundation: `approved -> planned`), on `operator` authority, with a reason. Open Packs #531 carries two edges: the withdrawal (`for_review -> in_progress`, event `withdraw`, `authority: operator`, guard `review-ref`; commit 184c4c2c) and this reopen. Narrows 01MASTTMMYDYFRQFSMWGHN0QE3 (FR-009; WP06 T104, WP12 T058, WP13 T063) | 01MASVE6ABTG14NRCDNFDK1V94 |
| Canceled-superseded attestation (26 Dec) | Keep as an authorised annotation: resolves the open question. `consolidate --attest-canceled-superseded <WP> --attest-reason ...` is kept, recorded as an **annotation** on the canceled Work Package, not a transition (so no move leaves `canceled`). It is admitted only on `operator` authority (WP17's resolver port; asserted while no resolver answers) and always carries a reason. `consolidate` reads it from the served history; as before it lifts only the attribution-evidence refusals, never a FAIL and never unreadable history, and exempts lane commits up to the `lane_head` stamped on the annotation (FR-019, FR-021; WP06 T105 step 7, WP12 T058). Events dependency: Events 13's annotation form has no room for it yet (interface proposal at `1b457fd4`: `AnnotationDelta` is closed, its only open member is the `review` slot, and `policy_metadata` and `authority` are transition-only); the Events rc of C-001 must add both to annotations (C-001 below) | 01MASX80TY8X3N49VD3BSHH2XX |

### Core-owner positions on the Events proposal's §9 (applied)

The interface is spec-kitty-events `kitty-specs/events-13-full-cut-01MASNQX/research/interface-proposal.md`, revision 2 (`f1ce85ae`). Its §9 lists 16 items for the Core owner. Positions taken (Core owner, 26 Dec 2026):

| §9 item | Position | Where |
|---|---|---|
| 1 Claims as annotations, released with `null` | Accepted | WP06 T093 |
| 2 `lane_head` on every transition | Accepted (planning moves included) | WP06 T026; WP06 T106 keys the acceptance-coverage invariant, the review range and the interim evidence window on it |
| 3 `implementer` recorded at claim | Accepted; replaces the `implementer_of_record` seed-rule fold | WP06 T093, T030 |
| 4 `kind` on every row; no `mission_slug`; `shell_pid` an int | Accepted | WP06 T025, T093 |
| 5 Retrospective rows on the Mission route; no `lamport`, no `retrospective.*` block | Accepted | WP15 T095; WP06 T030 |
| 6 Drop `tracker_refs` and `release_runtime_claim` | Accepted | WP06 T093 |
| 7 `MissionNextInvoked` | Stays retired, with its display, audit and merge-union readers; no 33rd variant | WP15 T090 |
| 8 Session timestamps | No Core writer sends them; the sanitizer's rewrite goes with the direct-write path | WP06 T093 |
| 9 `profile_source` invariants | Stay Core-side | WP06 T025 |
| 10 Row-set guards | **Core-owner decision, confirmed 26 Dec**: see below | WP07 T097, T036 |
| 11 History in `event_id` record order, paged `after=` | Accepted | WP05 T029; WP06 T032 |
| 12 Decision index and run replay fold over §4.3 | Accepted (Core interprets) | WP15 T072 |
| 13 Seed Missions in flight | **Overridden: Core does not seed.** Only `agent mission create` starts a ledger; a Mission with no ledger is refused `MISSION_LEDGER_NOT_FOUND` (01MASHVV1J2M2XNFXT3SX6YT70); re-logging is consumer guidance only. Events was asked to change item 13 | WP07 T035; WP12 T058b |
| 14 Delete `dossier/events.py` | Accepted | WP08 T100 |
| 15 `status-log-repairs` in the doctor | Accepted | WP07 T098 |
| 16 Launch client | **Core-owner decision, confirmed 26 Dec**: see below | WP05 T092 |

Also applied: `ProjectInitialized` retired (Core S1b's decision, 01MASGC7MC7G20RYWWD1AMAYW4); no Python `spec-kitty-events` dependency (WP08); the read-service launcher follows #434 (sibling state dirs, a token per service, the same storage, `endpoint.json` keys `contract` and `storage_dir`; WP05 T024); the generated clients come from core's release index (`EXTERNAL_SOURCES`, WP05 T023). JCS does not affect Core.

### Core-owner decisions (confirmed by the Core owner, 26 Dec 2026)

**§9 item 10, the row-set guards: retire them, and delete the claim-commit lookup (the guarantee review removed the need to re-point it).**
- *Retire* the status-log-loss guards (`status_surface_guard`'s committed-log check, the commit door's `_refuse_status_log_loss`), the status-log merge driver (`spec-kitty-event-log` for `status.events.jsonl` and `decisions.events.jsonl`) and the landing union of status logs (`bookkeeping_projection._union_event_logs`). Each protected `kitty-specs/<m>/status.events.jsonl` while Core kept it in git. Under services-only that file is never written: the ledger is Events' storage (ADR-0010), Core knows no ledger path, and the git hazards of `kitty-events/` are Events' (ADR-0010 D-7's standing rule). Record order by `event_id` survives a merge, pull or reset that reorders lines, and a disagreeing duplicate is served as an anomaly Core reports by name. Re-pointing the guards at `kitty-events/` would make Core read the ledger's storage and the row format, which the cut forbids (a duplicate reader in all but name).
- *Delete* `commit_introducing_status_event`. Review range and the planning evidence window (#7860) found a planning Work Package's start as the git commit that introduced its claim row. With `lane_head` stamped on every transition (item 2), both read the work window from the execution grant's stamp (FR-024). No planning-specific window is ported beyond what the interim evidence check needs (Decision Moment 01MASSCKJV0A08JZZH0FJP28R1).
- Installed registrations: supersede the installing migration and add one migration that removes Core's own `spec-kitty-event-log` lines from `.gitattributes` and unsets the clone-local driver config. This is ordinary upgrade hygiene for a driver Core stops shipping, not migration of ledgers; if the Core owner reads it as migration machinery under Option C, the alternative is to leave the registrations and document that git then merges the kept old logs as text (WP12).
- Trade-off stated: nothing in Core then detects a ledger line lost by a git operation on `kitty-events/`; that hazard is Events' D-7 standing rule, and Events' anomalies surface a broken continuity.

**§9 item 16, the launch client: hand-written (Core's existing stdlib client), tested against `contracts/service-launch`.**
- Core already has it: `services/client.py` speaks `/handshake`, `/health` and `/shutdown` over loopback HTTP with the standard library, so the launcher's warm path pays no third-party import cost (NFR-001 in that module's rationale).
- Three routes, a small and stable surface, common to both services; the ruling permits custom clients, and the proposal names exactly this option (§5).
- It keeps launching apart from the ledger (Option C): the generated ledger clients are used only by the two seams.
- Drift is caught by testing it against the released contract's examples and the real pinned services (WP05 T091, T092), not by generation.
- Cost of the alternative: a third hash-locked wheel and its index entry for three routes. If the Core owner prefers the generated `openkitty-events-service-launch-client` (the ruling's default), WP05 T092 swaps it in and T023 pins it; nothing else changes.

**Idempotency of service writes (Core owner, 26 Dec 2026, after the Events idempotency spike).** The spike settled that the `Idempotency-Key` is optional on Events' write routes and that the generated clients are strict within a major. Core sends one `Idempotency-Key` per logical write from every generated-client write call (transition units, batches, annotations, Mission rows), builds the rows once, and resends the same rows under the same key on a retry; a retry test covers a lost response and a prefix append (WP05 T029, WP06 T026, WP15). Core pins the generated clients and both services at the same Events 13.x version (WP05 T023, WP13 T103).

**Consequence of the one-code ruling under Events 13 (an application, confirmed by the Core owner, 26 Dec 2026).** Events 13 has no `EVENTS_12_LOG`; a ledger line that is not a valid row is `LEDGER_UNPARSEABLE` on every route. Core keeps `MISSION_LEDGER_NOT_FOUND` for "no ledger" (`404`) and refuses an unparseable ledger with its own code, `STATUS_LEDGER_UNPARSEABLE`, naming the line and the repair by hand: the 12.x route would be wrong advice for a corrupted ledger of a Mission made on this Core.

## Guarantee review (Operator rulings, 26 Dec 2026)

The Operator clarified that Events dropping a methodological rule does not commission Core to reproduce it (Decision Moment 01MASSAXYSRYH01CRHPMT1Q9T5). Charter provides authored definitions, governance and authorisation semantics; Core executes definitions, evaluates declared guards and interprets recorded facts; Events records and serves facts and factual projections. A guarantee-review squad (architect-alphonso, analyst-annie, reviewer-renata as the opposed lens) reviewed each incumbent mechanism Core's inventory lists (`research/core-projection-needs.md` §0, §4), and the Operator ruled on each, first-hand. The rows below replace the earlier instruction to keep every per-event walk with its rules unchanged.

| Mechanism | Legitimate guarantee | Disposition | Realisation | Where |
|---|---|---|---|---|
| #4941 approved-departure lift | None beyond record order: the write service refuses a stale `from_lane` (R-3) | Retire | Events' record order | WP06 T105 |
| "An unforced `in_review -> done` counts as approval" | None: incumbent methodology | Retire | An acceptance is an authored accepting edge (FR-024) | WP06 T105, T106 |
| Forced-exit verdict clear (`review_result` cleared on a forced exit from `in_review`) | A verdict speaks only for its own review cycle | Retire the clear | A reader compares the verdict's `eventId` with the start of the current cycle (the latest execution grant) | WP06 T105 |
| Forced-rewind sentinel (`force-override` review_ref) | None | Retire | The authored `review-ref` guard, which force bridges on a declared edge (FR-009) | WP06 T105; WP09 T047 |
| Hollow-review and force-count warning | None: incumbent methodology | Retire | Force is recorded with actor, reason and authority (FR-019) | WP06 T105; WP15 T072 |
| Arbiter-override classification; forced-approval heuristics (#5721, `_is_forced_review_approval`); approved-reviewed attestation | Who may take an accepting decision | Retire | Authority on the edge (WP17), recorded on the row (T085) | WP06 T105 |
| Keying of the history walkers on incumbent state names | None | Retire in the walkers | The authored accepting edge and the execution grant. Move-time checks stay S1b-β's; the membership checks that decide which Work Packages a landing claims stay S4's (C-005) | WP06 T106 |
| Later-claim guard (#7794) | None in Core: it was an Events fold rule | Retire, not re-created | A claim is an annotation in its transition's unit (§9 item 1) | WP06 T093 |
| Claim sidecar (`planned -> claimed` `policy_metadata`) | None | Retire | The claim annotation | WP06 T093 |
| #6093 implementer seed rule | The implementer of record is known | Retire the rule, keep the fact | `implementer` recorded at the execution grant | WP06 T093 |
| `doing` alias | None | Retire | — | WP06 T040 |
| `ALLOWED_TRANSITIONS` | Legality | Retire the table | The recorded lifecycle's edges | WP06 T039 |
| Commit-to-target stamp stripping (#7578) | None | Retire | Stamps are read as recorded; the invariant holds on every topology | WP06 T105 |
| Approval bound (`LANE_MOVED_AFTER_APPROVAL`, fail-closed `APPROVAL_STAMP_MISSING`) | Only content covered by a recorded acceptance lands | Keep as a generic Core invariant, re-keyed | Acceptance coverage (FR-024), sourced from the served history, until S4 executes `land` | WP06 T106 |
| `RESOLUTION_MERGE_UNREVIEWED` | The same | Keep, re-keyed | The same | WP06 T106 |
| Work windows (#7403) | The same | Keep, re-keyed | From the execution grant's stamp to the newest acceptance's stamp | WP06 T106 |
| Review range | A reviewer sees what they accept | Keep as presentation | From the execution grant's stamp to the latest stamp: the whole window, without the owned-path filter | WP06 T106; WP07 T097 |
| Review independence (`REVIEW_NOT_INDEPENDENT`, DM 01MASHG67's rule) | The acceptance is independent of the implementation (governance) | Interim in Core; guard upstream | A built-in guard (Charter #897) on every accepting edge (Open Packs #531). Interim: every implementer actor of the review cycle (hand-off gap closed) | WP06 T032, T106 |
| Owned-file evidence (`IMPLEMENTATION_MISSING`, `OWNERSHIP_UNRESOLVED`) | Accepted work exists | Interim in Core; guard upstream | `implementation-ready` on every accepting edge (Open Packs #531). Interim: over the work window; no planning-window port | WP06 T106; WP07 T097 |
| Canceled-content and line attribution on a shared lane (#5046, #6309): `consolidation/wp_attribution.py`, `line_attribution.py`, `Divergence.canceled_content`, the mixed-lane attribution refusals and the closed world for mixed lanes | Canceled work does not land, even inside a reviewed tip | Keep, re-keyed (Operator ruling "Both, keep attribution", DM 01MASV9YAKVJ52D6WBXNSCMFQV, superseding 01MASSD87T65KYFAC7CHP35E02) | "Canceled" is the definition's canceled outcome (row below); a Work Package's window opens at its execution grant and its acceptance is an accepting edge, as for FR-024; read from the served history (`wp_history`); a Core check until S4 executes `land` | WP06 T105, T106 |
| Canceled-superseded attestation (`consolidate --attest-canceled-superseded`) | A recorded operator override of an attribution-evidence refusal | Keep, re-recorded as an authorised annotation (Operator ruling "Keep as an authorised annotation", DM 01MASX80TY8X3N49VD3BSHH2XX); its forced `canceled -> canceled` self-transition is refused (T104) | An annotation on the canceled Work Package, written through the write seam, admitted on `operator` authority with a reason, carrying `attestation: canceled_superseded` and the `lane_head` stamp; read from the served history. Lifts only the attribution-evidence refusals, never a FAIL or unreadable history; scoped to its stamp. Needs annotation room in Events 13 (C-001) | WP06 T105 step 7 |
| A fully canceled dependency lane's content reachable from an accepted lane (`CANCELED_REACHABLE_VIA_DEPENDENCY`, #5569, #5613) | Canceled work does not land, even inside a reviewed tip | Keep, re-keyed (Operator rulings "Keep the canceled refusal", DM 01MASTTDMKW2N6WMJKJYDT6YP7, and "Both, keep attribution", DM 01MASV9YAKVJ52D6WBXNSCMFQV) | "Fully canceled" is read from the definition: its declared terminal outcome (Open Packs #531, item 3) where one is declared, otherwise its canceled state, a terminal state the `land`-carrying edge does not enter (v0.5.0: `canceled`, the target of the `cancel` event); never the name `canceled`. The subtraction of commits every carrier lane fully superseded keeps its line attribution | WP06 T105, T106 |
| Cancellation provenance | Whether an ending is acceptable | Keep as a served fact | `lastTransition.reason` / `.reasonSource` (T030); operator cancellation is S1b-β's | WP06 T030 |
| "Canceled is terminal; force to leave"; force across any edge | A terminal is not left | Force bridges guards only; terminal means terminal | Lifecycle edges, usually with authority (FR-009). `done` and `canceled` are terminal: no move leaves them, forced or authored, a self-edge included; the only reopen is an authored edge from the accepting state to `planned` (foundation: `approved -> planned`), on `operator` authority, with a reason (Operator ruling "terminal means terminal", Decision Moment 01MASVE6ABTG14NRCDNFDK1V94). The withdrawal (`for_review -> in_progress`) and the reopen (`approved -> planned`) are authored in Open Packs #531 (DMs 01MASTTMMYDYFRQFSMWGHN0QE3, 01MASVE6ABTG14NRCDNFDK1V94); refused until a pinned definition carries them | WP06 T104 |
| No-implementation attestation (a forced self-transition) | A recorded override of the interim evidence check | Moved onto the accepting transition | See "Planner applications" below | WP06 T104 |
| Dependency gating ("`approved` satisfies") | Dependency readiness | Unchanged in this slice | The `dependency-ready` built-in is name-keyed upstream (Open Packs #531, item 3) | none |

**Planner applications of the rulings** (WP06 records each in its history; an implementer who finds one does not hold escalates with AskUserQuestion). Status, 26 Dec 2026: (a) confirmed by the Operator ("Yes, refuse by name", DM 01MASTTH4ZTWK1D8WMW98P6M1H); (b) and (c) confirmed by the Core owner; (d) reversed by the Operator ("Keep the canceled refusal", DM 01MASTTDMKW2N6WMJKJYDT6YP7; widened to shared lanes, "Both, keep attribution", DM 01MASV9YAKVJ52D6WBXNSCMFQV).
- **Which edges accept** (confirmed by the Operator, DM 01MASTTH4ZTWK1D8WMW98P6M1H). The definition says it, not a state name: an accepting edge is an edge into the state that the edge carrying the `land` action leaves. In Open Packs v0.5.0, `approved -> done` carries `executor_action: land`, so the edges into `approved` accept. A definition that authors no `land` declares no acceptance; Core then lands none of its code-lane content and refuses by name (`ACCEPTANCE_NOT_DECLARED`). It does not infer an acceptance from a state name. If Charter's declared outcomes (Open Packs #531, item 3) give a better declaration before WP06 runs, WP06 reads that instead.
- **The execution grant** (confirmed by the Core owner, 26 Dec 2026) is the claim unit of §9 item 1: the transition plus the annotation that records `implementer`. It is not FR-007's pack execution grant. A Work Package's work window opens at that transition's `lane_head`. The next execution grant opens a new window.
- **The no-implementation attestation** (confirmed by the Core owner, 26 Dec 2026). It was recorded as a forced self-transition, which ruling 5 refuses as an undeclared edge. It moves onto the accepting move itself, as `policy_metadata.attestation: no_implementation` with actor and reason (`move-task ... --attest-no-implementation --reason ...`). The `accept` / `consolidate --attest-no-implementation` flag retires. For an already accepted Work Package that has not yet landed, the route is the authored reopen edge (`approved -> planned`, operator authority), then an accepting move with the attestation; a `done` Work Package is terminal and is not reopened (DM 01MASVE6ABTG14NRCDNFDK1V94).
- ~~**Canceled content carried by an accepted lane.** An acceptance stamp that reaches a canceled Work Package's commit covers it; it lands; `CANCELED_REACHABLE_VIA_DEPENDENCY` retires; WP12 states this as a break.~~ **Reversed** by the Operator ("Keep the canceled refusal", DM 01MASTTDMKW2N6WMJKJYDT6YP7). `CANCELED_REACHABLE_VIA_DEPENDENCY` is kept: a fully canceled dependency lane's content that an accepted lane carries is refused even inside the accepted package's reviewed tip. ~~Only that narrow mechanism is kept; canceled-content and line attribution still retire; on a shared lane, a canceled Work Package's commit that an acceptance reached still lands.~~ **Widened** by the Operator ("Both, keep attribution", DM 01MASV9YAKVJ52D6WBXNSCMFQV, superseding DM 01MASSD87T65KYFAC7CHP35E02): on a shared lane a canceled Work Package's surviving content is refused even when an acceptance reached it (`Divergence.canceled_content`), and the per-WP and line attribution that decides it is kept, re-keyed off state names (table above). WP12 states no break for either refusal.

**Decided: the canceled-superseded attestation** (Operator, first-hand via AskUserQuestion, 26 Dec 2026, "Keep as an authorised annotation"; Decision Moment 01MASX80TY8X3N49VD3BSHH2XX). `consolidate --attest-canceled-superseded <WP> --attest-reason ...` lifts the attribution-evidence refusals (`OVERRIDABLE_REASONS`: no stamp, open window, stamp not on the lane, contested commit; the verify-time "merged with an independent change" refusal, by Work Package; the mixed-lane closed world up to its own `lane_head`; and, per attested Work Package, the refusal of an unstamped canceled Work Package on a fully canceled dependency lane). It never lifts a FAIL and never lifts unreadable history. It was recorded as a forced `canceled -> canceled` self-transition, which "terminal means terminal" (DM 01MASVE6ABTG14NRCDNFDK1V94) and "force bridges guards only" (DM 01MASSDEFA844XX33R5JWQA7AR) rule out; that record stays refused (T104). The attestation is kept and re-recorded:
- **Record.** An annotation on the canceled Work Package, written through the write seam (WP05), never a transition. It carries `attestation: canceled_superseded`, the reason, and the `lane_head` stamped when it is written.
- **Authority.** Admitted only on `operator` authority, through WP17's resolver port: with no resolver answering, the authority is asserted by the actor (`basis: asserted`); once one answers, an actor that does not hold it is refused `AUTHORITY_NOT_HELD`. The authority record is on the annotation. A request without a reason is refused with nothing written.
- **Reading.** `consolidate` reads the newest such annotation of each canceled Work Package from the served history (`read_client.wp_history`); a history it cannot read refuses as before. Its scope is unchanged: it exempts lane commits up to the `lane_head` on the annotation; later stragglers still refuse.
- **Events dependency** (C-001). Events 13's annotation form, as proposed (interface proposal at `1b457fd4`, §3.2, §3.6), accepts an annotation on a Work Package in a terminal state (the write checks of §3.3 judge continuity on transitions only, and annotations fold whatever the state, F7 to F10), but it cannot carry this record: `AnnotationDelta` is closed (§3.0) and its only open member is the `review` slot, which is the Work Package's projected review (F9: the latest wins, `null` clears) and is not this; `note` is a bare string; `policy_metadata` is a `TransitionRow` member only, and so is `authority` (§3.6: "carried in `TransitionRow.authority`"). The Events rc must add, on annotations, an open writer-vocabulary object (for example `policy_metadata`) and the `authority` record, both served as written in history. Until it does, WP06 does not give the attestation a record route: the flag is refused by name and the rendered remedies do not offer it. Core does not borrow the `review` slot, a `note` string or an operational fact for it. **Settled 26 Dec:** Events accepted it into 13.0.0 (Events Mission `events-13-full-cut-01MASNQX`, FR-003, WP03 T080): `AnnotationRow` gains optional `policy_metadata` (open, Core's vocabulary) and `authority` (`AuthorityRecord`), stored and served as written in history, projecting into no slot; a malformed `authority` is refused 400. The interim refusal applies only if the pinned rc lacks them.

## Technical Context

**Language/Version**: Python 3.11+ (Core). The Events write and read services run as their pinned builds: a native binary where Events builds one for the host, otherwise the jar on Java 25 (CLAUDE.md, "Events services").
**Primary Dependencies**:
- The generated Events clients `openkitty-events-mission-write-client` and `openkitty-events-mission-status-client`, from core's release index (`EXTERNAL_SOURCES`), hash-locked: `>=13.0.0rc1,<14` while integrating on Events `v13.0.0-rc.N`, then `>=13,<14` on `v13.0.0` (WP13 T103).
- The service pins `pins/write-service.source.yaml` and `pins/read-service.source.yaml`, through `spec-kitty service vendor`, at the same Events tag (one `v*` line; Events ends `service-v*`).
- **No** `spec-kitty-events` Python dependency: Events retires its Python domain package (Option C). Core keeps its 12.x pin only until WP08 removes it; no new code imports it. Core's index keeps serving `spec-kitty-events` for earlier Core releases.
- The launch client: Core's hand-written stdlib client, tested against `contracts/service-launch` (Core-owner decision on §9 item 16, pending).
- `openkitty-charter-client==0.2.0rc12` and `pins/charter-service.source.yaml` at `service-v0.1.0-rc.12` (main pins rc10). Both were released on 26 Dec at 96419b4, and the client wheel is on core's release index. They are pinned in IC-11 (WP17), which needs no Events gate.
- Charter's released guard/1 interface and the lifecycle schema (`contract-packs-v0.1.0-rc.7`; its interfaces are byte-identical to rc.6), vendored as test fixtures, not as a runtime dependency.
- typer, rich and ruamel.yaml, as today.

**Storage**:
- Files.
- Status and Mission ledgers are the Events services' storage, by default `<main working tree>/kitty-events/` (the user commits it; Core never stages, commits or reads it). Core addresses ledgers by `mission_id` only. `kitty-specs/<mission>/status.events.jsonl` and `mission-events.jsonl` are no longer written; old ones keep their bytes.
- The recorded definition `kitty-specs/<mission>/mission-type/`, which gains `assets/` and the execution grant in `provenance.yaml` under its fingerprint.

**Testing**:
- pytest, with acceptance-first where it gives feedback, at the public entry points (`move-task`, `mission-type add`, `init`, `finalize-tasks`, `next`).
- Contract tests against the vendored guard/1 schemas; the Events seams tested against the real pinned services (WP05's harness), with canned client responses only for refusal mapping. No test double folds rows.
- The research-inquiry specimen matrix (FR-011) re-run at each work package.
- Blast radius per CLAUDE.md test policy, never the whole suite.

**Target Platform**: Linux and macOS. Windows only for the guard runner's process-group handling (`ci-windows.yml`, enrolled path-filtered tests).
**Project Type**: single. The `src/` packages `runtime`, `mission_runtime`, `specify_cli` and `kernel`.
**Performance Goals**: an asset guard is stopped within `limits.timeout_seconds + 2 s` (NFR-002); the default limit is 30 s.
**Constraints**:
- C-001: the Events work (WP05 onward) is gated on an Events `v13.0.0-rc.N` carrying the complete full-cut interface (services, three contract bundles, generated clients, #429, #432, #434, the launch split, and room on annotations for an open writer-vocabulary object and the `authority` record, which the canceled-superseded attestation needs: DM 01MASX80TY8X3N49VD3BSHH2XX, WP06 T105 step 7); the final pins on `v13.0.0` (WP13 T103). Sequence: Events rc → Core integrates → Events final → Core's final pins; no circular release dependency.
- C-010: no compatibility machinery; breaks documented (WP12).
- C-003: the packs contract is Charter `contract-packs-v0.1.0-rc.7`; the client and service pins are rc.12.
- C-009: executing `on_transition` actions and the undertaking-cancellation authority rule are S4's.
- C-004: no Mission-Type-specific rule.
- C-007: no compatibility reader for closed Missions.
- The layer rule `kernel <- {runtime, mission_runtime} <- specify_cli`.
- ruff, mypy and `ruff format` must be clean.
- Complexity ≤ 15.

**Scale/Scope**: the change cuts across status writing and reading.
- About 50 Events import lines (all go: WP06, WP15, WP08) and about 545 `Lane.X` uses (Core-local constants since WP18; most stay until S4/S1b-β).
- About 116 fold call sites and 90 test files move to the served projections and history (Events plan, risk 6; WP06).
- About 740 test files touch status logs, and about 265 of them write raw rows (IC-01 handles this through one row factory).
- All 866 status logs in this repository's `kitty-specs/` are Events 12. This Mission is itself driven by the released rc9 instrument, not by the product under test.

## Charter Check

Charter: `.kittify/charter/charter.md`. It is read directly; no Charter provider is established in this repository.

| Gate | Status |
|---|---|
| Single canonical authority | Pass. The recorded lifecycle is the only lifecycle (FR-005 deletes the incumbent). Events records; Core decides legality; there is no second writer (the service is the one writer, FR-001). |
| Architectural alignment / Wayfinder | Pass. ADR-0007, the Architect rulings of 21 Dec (§3 trust) and the 25 Dec direction (§3.2, §3.7) are applied. §3.1, §3.3 and §3.4 are scheduled in S1b-β (spec). |
| ATDD-first, purpose before proxy (DIRECTIVE_056) | Pass. Acceptance at public entry points; no coverage-only tests; the negative cases listed in NFR-001 are kept. |
| Terminology (Mission, not feature; name the sense of primary/merge/routing) | Pass. To watch: `feature_slug` fields stay only where the Events schema names them. |
| Supply-chain (DIRECTIVE_051) | Pending. The dependency changes are the two generated Events clients (new wheels; their runtime dependencies are recorded at pin time), both service pins and the Charter client rc.12; `spec-kitty-events` is removed. Each is resolved from core's release index or a pinned, digest-verified release. The checks are recorded in research R-6, and the adversarial pass is deferred to WP05 T023, when the artifacts exist. |
| NO_FULL_HEAVY_SUITES_IN_MISSION | Pass. The targeted architectural gates are named per concern. |
| Operator merges; draft PR first | Pass. One PR from `feat/authored-states-and-asset-guards` to `main`. |

No violations need justification.

## Project Structure

### Documentation (this mission)

```
kitty-specs/authored-states-and-asset-guards-01MAPJKZ/
├── spec.md
├── plan.md              # this file
├── research.md          # R-1..R-8, decisions and open items
├── data-model.md        # row, grant, guard outcome, execution facts
├── quickstart.md        # the research-inquiry journey on this Core
├── contracts/           # guard-runner.md, status-row.md, cli.md
├── decisions/           # Decision Moments (specify and plan)
└── tasks.md             # /spec-kitty.tasks (not yet)
```

### Source Code (repository root)

```
src/runtime/next/
  lifecycle_definition.py      # remove Events-12 recordability, LegacyLifecycle, legacy_*; asset guard loading
  mission_definition.py        # carry assets/ and the execution grant under the fingerprint
  decision.py, runtime_bridge*.py, prompt_builder.py   # callers of the deleted legacy reading: refuse by name
src/specify_cli/status/
  write_client.py, read_client.py [new]   # the only callers of the generated Events clients (WP05)
  models.py, emit.py, transition_pipeline.py, store.py, reducer.py, wire_payload.py
                                # Events 13 forms through the seam; the reducer's fold deleted (WP06)
  ledger_guard.py [new]         # MISSION_LEDGER_NOT_FOUND / STATUS_LEDGER_UNPARSEABLE (WP07)
  guards/ (evaluation.py, context.py, builtins.py, asset_runner.py [new])
  status_lanes.py, transitions.py  # drop Events vocabulary imports
src/specify_cli/services/       # launchers for both services (#434) and the stdlib launch client
src/specify_cli/cli/commands/
  mission_type.py, init.py     # --trust-assets; grant for Charter-served packs; supply notices
  agent/tasks*.py, mission finalize-tasks   # generic Work Package creation
src/specify_cli/decisions/index_fold.py      # the reopen pair, local (FR-009)
src/kernel/ (process helper)   # the process-group timeout helper, hoisted from review/pre_review_gate.py
pins/write-service.source.yaml, pins/read-service.source.yaml, pyproject.toml, uv.lock, scripts/release/build_simple_index.py
docs/guides/how-to/installation/upgrade-to-4-0.md, docs/architecture/definition-driven-execution.md
docs/changelog/unreleased/
tests/_support/mission_definition.py + fixtures/open_packs/<new sha>/   # re-pin
```

**Structure Decision**: single project. The changes follow the existing packages: no new top-level package, and no new layer edge. The asset runner lives under `status/guards/`, and the process helper in `kernel/`.

## Complexity Tracking

None. The Charter Check has no violations.

## Implementation Concern Map

### IC-01: Fixture re-pin and the row factory

- **Purpose**: give the test suite definitions that author lifecycles, and one way to make Events 13 rows, before anything is deleted.
- **Relevant requirements**: FR-011, FR-005 (prerequisite), FR-001.
- **Affected surfaces**:
  - `tests/_support/mission_definition.py` and `tests/_support/fixtures/open_packs/<sha>`: the released Open Packs 0.5.0 (not released as of 25 Dec; it must carry #511 with the generic parameter names), whose foundation software-dev authors `work-package`, plus `packs/analysis-research`.
  - A shared test factory for definition-bearing rows.
  - Tests that write raw rows move to it.
- **Sequencing/depends-on**: the Open Packs 0.5.0 release. It can start before C-001 lifts, because it is a test-only change against the 12 package. Under the full cut the factory is rewritten by WP06 (T027) to seed through the write seam against the real services; WP01's Events 12 switch point goes.
- **Risks**:
  - The size of the raw-row rewrite.
  - The pinned research-inquiry guards don't speak guard/1 until #507. The matrix then records them as unavailable, not as a pass.

### IC-02: Events 13 clients, launchers and the seams

- **Purpose**: Core reaches both Events services and talks to the ledger only through two seams over the generated clients; launching stays apart (Option C).
- **Relevant requirements**: FR-001, FR-010, C-001, C-010.
- **Affected surfaces**:
  - Pins: the two generated clients (release index, `EXTERNAL_SOURCES`, hash-locked), both service pins through `spec-kitty service vendor`; no `spec-kitty-events` 13.
  - `services/` launchers for both services under #434 (sibling state dirs, a token per service, the same storage, `endpoint.json` `contract` and `storage_dir`); the stdlib launch client re-pointed to `contracts/service-launch` (§9 item 16, pending).
  - `status/write_client.py` and `status/read_client.py`: the refusal map of proposal §3.5 (open enums; `stale_from_lane`, `at_regressed`, `stale_from_step`, `stale_previous_event`, `LEDGER_UNPARSEABLE`, `SERVICE_FAULT`), read errors (a `404` is a typed not-found, never empty), the anomaly map (`discontinuous` → `STATUS_LOG_DISCONTINUOUS`; the others by name), F2 duplicates, history paging by `after=<event_id>`.
  - The `kitty-events/` storage in Core's dirty, evidence and sparse guards (T089).
  - The service test harness: real pinned services; no folding double.
- **Sequencing/depends-on**: C-001 (an Events rc); WP14, WP17, WP18. WP05.
- **Risks**: the generated `oneOf` models (Events' WP01 spike settles them); Java 25 or a native build on user machines.

### IC-08: The work-package ledger through the services

- **Purpose**: Core writes and reads work-package rows only through the seams, in Events 13's forms, and keeps no reducer (FR-021): the snapshot is the served `WorkPackageState` / `MissionOverview`; the per-event walks read the served history.
- **Relevant requirements**: FR-001, FR-002, FR-004, FR-009, FR-019, FR-020, FR-021, FR-022, FR-024, FR-025, research R-3, R-11.
- **Affected surfaces**:
  - Writers: `StatusEvent` and `build_status_event` (`definition`, `kind`, open names, `from_lane: null`, `reason_source`, no `mission_slug`, `lane_head` on every transition, `authority`); claims as annotations in the transition's unit with `implementer`, released with `null`; `tracker_refs` and `release_runtime_claim` dropped; the session-timestamp rewrite removed; appends and `_unsafe` primitives deleted; `BookkeepingTransaction` stops committing the status log; the EventBridge bound to the write seam (#6195).
  - Readers: `status/reducer.py`'s fold deleted (with the implementer, cancellation-provenance and retrospective projections); `materialize*`, `read_surface.resolve_status_read`, `lane_reader`, the board, `validate.py` (form and continuity are Events'; legality and done-evidence stay). Each walker in the inventory (`research/core-projection-needs.md` §1(b), §4) takes its guarantee-review disposition ("Guarantee review"): retired walkers are deleted, not re-sourced; the acceptance-coverage invariant is re-keyed (FR-024); the interim checks read the served history (FR-025).
  - Force bridges guards only, on declared edges (FR-009); the approved tests that asserted otherwise are corrected (WP06 T104).
  - The Events 12 checks and the `doing` alias; the raw-row migrations.
  - Review independence: the served actor under the Operator's separation rule (FR-020).
- **Sequencing/depends-on**: IC-02 and IC-01. One atomic cut-over (WP06): with no reducer in Core, writes and reads move together.
- **Risks**:
  - The largest blast radius in the Mission (about 116 fold sites, 90 test files).
  - Walkers that leaned on an Events 12 fold rule (the approval lift, the verdict clear on a forced exit, the claim sidecar): the guarantee review decided each ("Guarantee review"); none is re-created in Core.
  - Latency on hot paths: one read per operation.

### IC-09: Mission-level rows through the services

- **Purpose**: a Mission's own rows (creation, lifecycle, decisions, `mission_next`, retrospective) go through the seams in Events 13's one envelope; Core folds the decision index and run replay over the served Mission history (§9 item 12).
- **Relevant requirements**: FR-001, FR-004, FR-019, FR-021, FR-022, C-008.
- **Affected surfaces**: `progression_record.py`, `lifecycle_events.py`, `decisions/emit.py`, `core/mission_payload.py`, the Mission-created writer, `retrospective/lifecycle_events.py` and `summary.py`, the replay source, `decisions/index_fold.py` and its tools, every Mission-row reader (inventory §1(c)); `MissionNextInvoked` and `ProjectInitialized` retired with their readers.
- **Sequencing/depends-on**: IC-02 and IC-08 (WP15). WP07's refusal lands with or after its create-time write.
- **Risks**: keeping record-before-journal under every seam outcome; 32 generated variants.

### IC-03: The one-code refusal, the row-set guards, status-log repair, and no Events package

- **Purpose**: a Mission the services hold no ledger for is refused by name before anything is written (FR-004); the guards that protected a git-held status log are retired (§9 item 10, pending); the doctor repairs a torn tail through Events (FR-023); Core imports nothing from `spec_kitty_events` and drops the dependency (FR-003, SC-004).
- **Relevant requirements**: FR-003, FR-004, FR-023, C-007, C-008, C-010, SC-002, SC-004.
- **Affected surfaces**:
  - `status/ledger_guard.py` at every status door and in the write seam: `404` → `MISSION_LEDGER_NOT_FOUND` (both routes); `ledger_unparseable` → `STATUS_LEDGER_UNPARSEABLE`. No marker, no file stat.
  - Retired: `status_surface_guard`'s status checks, the commit door's lost-events check, `event_log_merge`, the status-log merge driver and its registration, `bookkeeping_projection`'s union, the store's text parser. Deleted: `commit_introducing_status_event` (review range and the evidence window read the work window from the execution grant's stamp, FR-024).
  - `status/doctor.py`: each Mission's ledger reported by name; `--fix` calls `status-log-repairs`.
  - The remaining `spec_kitty_events` imports; `dossier/events.py`; the dependency and its shared-package entries; an architectural gate.
- **Sequencing/depends-on**: IC-08, IC-09 (WP07 after WP15); then the package removal (WP08).
- **Risks**:
  - Consolidation and acceptance keep comparing the strings `approved`, `done` and `canceled` until S4, as Core-local constants, except in the walkers WP06 T106 re-keys (the acceptance-coverage invariant and the canceled-content attribution read the definition).
  - Tests that read this repository's real `kitty-specs/`.
  - Nothing in Core detects a ledger line lost by a git operation on `kitty-events/` once the guards go; that is Events' D-7 standing rule (item 10's stated trade-off).

### Note: Events owns persistence (spec C-008)

The service owns where ledgers live and how history persists, including to a fresh clone. Core retires its git handling of status (WP06, WP07; §9 item 10, confirmed by the Core owner 26 Dec 2026):
- the commit of `status.events.jsonl` after each move;
- the committed-log guard (`status_surface_guard`, the commit door's lost-events check);
- the status-log merge driver and the landing union;
- placement on the coordination branch;
- the git lookup of the commit that introduced a status row (replaced by the transition's `lane_head` stamp).

Core identifies a ledger by `mission_id`. The Events 13.0.0 follow-up to #416 addresses both contracts by `mission_id` (write `RequestContext {actor}`, Mission in the path; reads with no location parameter), and `--storage-dir` defaults to a service-owned folder under the root. Owned checkouts anywhere then need nothing special. Continuity is required. A separate ledger worktree is opt-in and documented by Events (#419); Core neither selects nor requires it. Portability depends on the arrangement: the 13.0.0 default keeps the ledgers in the repository, and the user's own commits may carry them. That is a property of the arrangement: Core never stages or commits them, and S6 claims no portability from it. Owned checkouts write through the clients by `mission_id`, independent of any location check. Demonstrated in S6: recovery through the clients from a fresh clone against the same history, including an independently located owned checkout.

The coordination branch keeps its other lifecycle surfaces (notes, trace, issue matrix). Whether it is still needed once status leaves git is S1b-β/S4's question.

### Note: ADR 2026-10-29-1 D-6 is retired

`services/policies.py` scopes both services to the git common dir and refuses to launch the read service. The charter (about line 427) and AGENTS.md say the same. The 25 Dec rulings supersede this: a configured root, no git, and services-only reads.
- WP05 changes the launch policies.
- WP14 (approved) amended the charter, AGENTS.md and ADR 2026-10-29-1 for services-only status. The full cut needs a further reconciliation (one `v*` release line, no Python package, generated clients, launching apart from the ledger) with Wayfinder `612f2bf`, the Events charter and Events ADR-0011: WP12 T102 drafts it; the charter wording is confirmed by the Operator.
- Issue dispositions:
  - #6195: closed by S1b-α (WP06);
  - #6608 and #3893: commented on and retargeted;
  - #6609 and #6676: already closed as overtaken (Operator, 25 Dec).

### IC-13: Events 12 vocabulary prep, ahead of the pin bump

- **Purpose**: let IC-02's pin bump land green. On Events 13 `status.Lane`, `diary.Lane`, `validate_transition`, `DECISION_POINT_TERMINAL_REOPEN` and `zeitgeist_attrs` are gone, and Core imports them, some at module level (readiness audit B1, verified against the #428 package). The parts that are behaviour-preserving on Events 12 land first, in WP18.
- **Relevant requirements**: FR-003, FR-009.
- **Affected surfaces**:
  - `status_lanes.py`: Core-local state constants replace `spec_kitty_events.status.Lane` (T038);
  - `decisions/index_fold.py`: a Core-local reopen pair replaces `DECISION_POINT_TERMINAL_REOPEN` (T041), with `decisions/service.py` and the merge driver pointed at it;
  - `status/lifecycle_events.py`: the zeitgeist byte bound and the email-length degrade are retired (#8581 item 1; T086).
- **Sequencing/depends-on**: none beyond approved work (WP18 depends on WP17, whose lane carries every approved lane). No external gate. IC-02 (WP05) depends on it.
- **Moved under Option C**: `validate_transition` and the Events 12 recordability (T039) and the `doing` alias (T040) go with the work-package cut-over (IC-08, WP06); the Mission-row builders (T087: `mission_id` and `definition` on every payload, decision rows one form) with the Mission rows (IC-09, WP15). There is no Python pin bump any more.

### IC-04: Absence means none

- **Purpose**: delete Core's incumbent lifecycle.
  - A definition without a `work_package_lifecycle` has no Work Packages.
  - A definition that declares moves without one is refused at supply.
  - Every caller that assumed a lifecycle refuses with a named "this Mission has no Work Packages" code.
- **Relevant requirements**: FR-005, SC-005.
- **Affected surfaces**:
  - In `lifecycle_definition.py`: `LegacyLifecycle`, `legacy_interpretation`, `_incumbent_lifecycle`, `legacy_step_work`, `INCUMBENT_STEP_IDS`, `mission_work(None)` and the incumbent fallbacks in `decision.mission_work_for/at`.
  - The callers that need a lifecycle (research list Q4): `transitions.validate_transition`, `emit._resolve_work_package_lifecycle`, `transition_pipeline`, `tasks_transition_core._decided_by`, `lanes/recovery`, `_refuse_undeclared_withdrawal`, `decision_mapping._legacy_work`, `runtime_bridge_guards._no_definition_work`, `code_producing()`.
  - `status/wp_state.py`'s incumbent machine.
- **Sequencing/depends-on**: IC-01 (fixtures author lifecycles); IC-03 (vocabulary).
- **Risks**:
  - A Mission that recorded no definition at all loses its reading. It is refused, consistent with FR-004.
  - Open Packs `cave-dev` and `qa` declare `implement`/`review` steps without a lifecycle or moves. They become Missions without Work Packages; raise this upstream.
  - The `MissionWork.verb` split stays (S1b-β).

### IC-05: Work Packages from any authored step

- **Purpose**: `tasks/WP##.md` plus `finalize-tasks` work for any Mission whose definition authors a lifecycle, at whatever step it is on. Work Packages start in the lifecycle's initial state.
- **Relevant requirements**: FR-015.
- **Affected surfaces**:
  - `finalize-tasks` and its step or phase checks.
  - `lanes.json` and topology settlement.
  - The `next` refusal that holds a moving step with zero Work Packages (#8454), which stays an authored `completes_when`.
  - Status seeding at the initial state.
- **Sequencing/depends-on**: IC-02, IC-04.
- **Risks**:
  - Hidden `tasks`-step assumptions in finalize and its prompts.
  - Lanes and topology for non-code work. A Work Package that owns no code files gets a planning lane.

### IC-06: Asset guards under a project grant

- **Purpose**: run `asset:` guards under guard/1 only where the project granted execution, and report passed, failed, unavailable or unauthorised.
- **Relevant requirements**: FR-006, FR-007, NFR-001, NFR-002, C-003.
- **Affected surfaces**:
  - `lifecycle_definition._check_implementation`: the asset reference and sidecar `executable` are checked well-formed.
  - Staging and freezing copy `assets/` under the fingerprint.
  - `--trust-assets` on `mission-type add` and `init --mission-type`.
  - A project-recorded grant for a Charter-served pack and revision, plus fetching its asset payload.
  - `status/guards/asset_runner.py`: input built to `guard-1.input`, output read against `guard-1.output`, exit 0/1/2, caps, minimal env, `cwd` the recorded `assets/`.
  - `kernel` process-group timeout helper.
  - `GuardInputs` gains the generic execution facts.
- **Sequencing/depends-on**: built and approved (WP02–WP04) before the Events cut; the work-package cut-over (IC-08, WP06) depends on it, because both touch the four status doors. Independent of IC-04 and IC-05.
- **Risks**:
  - Running pack code with the user's privileges. There is no read-only or network sandbox; the grant is the barrier, and the fingerprinted assets are the integrity.
  - A subprocess inside the transition path while the write is pending: evaluate before the write, outside any lock (R-5).
  - The parameter names have to be agreed with the Lab (#507), R-1.

### IC-07: Notices and release notes

- **Purpose**: say what is recorded but not acted on, and what the upgrade refuses.
- **Relevant requirements**: FR-008, FR-010, US4.
- **Affected surfaces**:
  - The supply output of `mission-type add` and `init` gains a `notices` list (human and JSON): WP-edge events, terminal outcomes, `limits.network`, and read-only repository access not enforced.
  - The `move-task` forced-rollback output names the skipped guards.
  - `upgrade-to-4-0.md`, the changelog fragment and `definition-driven-execution.md`, including each retirement of the guarantee review stated as a break (WP12).
- **Sequencing/depends-on**: IC-03, IC-06.
- **Risks**: none beyond keeping the wording true.

### IC-10: Transition actions are recorded, not executed

- **Purpose**: Core supplies a lifecycle whose edges carry `on_transition` actions, as the released Open Packs v0.5.0 software-dev does, and executes none of them (FR-016; Decision Moment 01MARNKGS9YAJR4JMPRTN23ZGD).
- **Relevant requirements**: FR-016, FR-008, SC-006.
- **Affected surfaces**:
  - `lifecycle_definition.LIFECYCLE_TRANSITION_FIELDS` gains `on_transition`; each entry is read as exactly one of `executor_action` (with optional `config`), `run {asset, config?}` or `emit`, in authored order, and kept on the edge. A `"*"` or list `from` carries them onto every edge it expands to.
  - The Charter-served path re-emits `MissionLifecycleTransition.actions` as `on_transition` (`charter_provider.py`), so both paths record the same thing.
  - `definition_notices.notices_for` gains `TRANSITION_ACTION_RECORDED`, which WP11 planned but did not build (it waited on this ruling).
  - No move path reads the actions.
- **Sequencing/depends-on**: WP11 (the notices module). WP01's re-pin depends on it.
- **Risks**: an action naming another pack's asset (`<pack>::asset:<id>`) is recorded as authored; nothing runs it, so no grant is checked here. S4 checks the grant when it executes.

### IC-11: Authority on edges and steps (Charter rc.12)

- **Purpose**: a decision that requires an authority is taken only as ADR-0097 decision 5 and Keystone D7 allow (FR-017, FR-018; Decision Moments 01MARNKS01TWY42JTRY1GEGD1V and 01MARNKWJJGMX9DCW8A5HH0S5V).
- **Relevant requirements**: FR-017, FR-018, FR-019 (the gap), C-003, NFR-001, SC-006.
- **Affected surfaces**:
  - Pins: `openkitty-charter-client==0.2.0rc12` (pyproject `charter` extra, `uv.lock`, the compatibility record) and `pins/charter-service.source.yaml` at `service-v0.1.0-rc.12` (T015, moved here from WP05).
  - The vendored packs fixtures move to rc.7 and add `lifecycle.schema.json`.
  - `lifecycle_definition`: `authority` on a transition, a role token (the step `role` pattern; `generic` refused), carried onto every expanded edge.
  - The provider seam (`charter_provider`, `governance_provider`): read `authoritySource` from the activation within the operation's one consultation.
  - A new `specify_cli/core/authority.py`: the resolver port (`AuthorityResolver`, keyed by URI scheme), an empty registry, and one decision function with three answers: asserted (possibly with the reported notice `AUTHORITY_SOURCE_UNAVAILABLE` when a named source cannot be queried), verified, refused (`AUTHORITY_NOT_HELD`, produced only by a resolver that answers "does not hold").
  - The four status doors WP04 built (flat single, flat batch, transactional single, transactional batch), which serve `move-task`, `agent status emit` and the `agent action` moves: decide authority next to `_asset_guard_verdicts`, before any lock.
  - Step `role`: where Core performs a step, at `next`'s step transitions (`runtime_bridge_engine`) and at the moves `agent action implement/review` make for a step's `work_package_moves`. `move-task` and `agent status emit` are not step acts, so only the edge's authority applies there.
  - Output: the move's human and JSON output names the kind and basis, because the row cannot carry it yet.
- **Sequencing/depends-on**: IC-10 (both edit the transition reader and the served path). No Events gate. WP05 depends on it, because both edit `pyproject.toml` and `uv.lock`.
- **Risks**:
  - Every named source is unavailable until someone writes a resolver. Under the "Never block for now" ruling (Decision Moment 01MARP9T6N420K2ANDKEMJ41ED) the move goes through as asserted and the notice says the source could not be queried; refusals become live with the first real resolver, outside S1b-α. This departs from ADR-0097 d5 and Keystone D7 transitionally, like the provider's `report`.
  - A provider that is unavailable is not a named source that is unavailable. It keeps the seam's existing `on_unavailable` handling, and an authority move goes through as asserted with the gap stated; Core adds no new refusal. The notice names which case applies.
  - Force does not bypass authority (Decision Moment 01MARP9XKE14B02Z3YSTZFY29G); today that bites only under a test-registered resolver.
  - The actor passed to a resolver is the move's actor as stated. Core never treats that label as authority (ADR-0097 context).

### IC-12: Authority recorded on rows

- **Purpose**: record `{kind, basis, source}` on transition rows through Events 13's `authority` member (spec-kitty-events #429; proposal §3.6; FR-019; Decision Moment 01MARNM05GCCZFW2KV7F85Q561).
- **Relevant requirements**: FR-019.
- **Affected surfaces**: the row builder and the write seam (WP06 T085). Events 13's Mission rows carry no authority member: a step's `role` authority stays enforced and shown, not recorded (the DM's fallback; WP15, WP12).
- **Sequencing/depends-on**: within IC-08 (WP06), after IC-11 (WP17).
- **Risks**: none beyond IC-08's.

### Sequencing

```mermaid
flowchart LR
  EVrc[Events v13.0.0-rc.N] -.gate.-> IC02
  IC01[IC-01 fixtures + row factory] --> IC08
  IC02[IC-02 clients, launchers, seams] --> IC08[IC-08 WP ledger cut-over]
  IC08 --> IC09[IC-09 Mission rows]
  IC09 --> IC03[IC-03 refusal, guards, repair, no package]
  IC08 --> IC03
  IC01 --> IC04[IC-04 absence means none]
  IC03 --> IC04
  IC04 --> IC05[IC-05 WPs from any step]
  IC09 --> IC05
  IC06[IC-06 asset guards + grant] --> IC08
  IC03 --> IC07[IC-07 notices + release notes]
  IC06 --> IC07
  IC06 --> IC10[IC-10 transition actions recorded]
  IC10 --> IC01
  IC10 --> IC11[IC-11 authority, Charter rc.12]
  IC11 --> IC02
  IC08 --- IC12[IC-12 authority on rows, within IC-08]
  IC11 --> IC13[IC-13 Events 12 vocabulary prep, done]
  IC13 --> IC02
  EVfinal[Events v13.0.0] -.gate.-> FINAL[final pins, WP13 T103]
```

**Release sequence (no circular dependency).** Events tags `v13.0.0-rc.N` → Core integrates on it (WP05 → WP06 → WP15 → WP07 → WP08 → WP09 → WP10 → WP12, WP13) → Core's rc feedback reaches Events → Events tags `v13.0.0` → Core's final pins (WP13 T103). Events never depends on a Core release; Core depends only on published Events artefacts. A late Core finding delays Events' final tag, a schedule dependency, not a cycle.

IC-10 needs IC-07's supply notices (WP11), which follow IC-06; it does not wait for IC-07's release notes.

The specimen matrix (FR-011) is re-run after each concern lands and its first refusal is reported.

Branch contract, restated:
- **Current branch:** `kitty/mission-authored-states-and-asset-guards-01MAPJKZ`.
- **Planning base and merge target:** `feat/authored-states-and-asset-guards`, which then goes to `main` by PR (the Operator merges).
