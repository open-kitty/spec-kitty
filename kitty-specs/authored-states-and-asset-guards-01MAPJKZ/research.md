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
| D-7 | The guard interface is Charter `contract-packs-v0.1.0-rc.6`, no longer provisional. | The tags exist ✔. The packs CHANGELOG lists the guard/1 input under rc.6 "Breaking". The ADR-0054 amendment was accepted on 25 Dec. | — |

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
- **Legality and terminals.** Core decides at the move, against the recorded lifecycle (S1). A terminal is left only by an authored edge. This is unchanged.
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
| `openkitty-charter-client` 0.2.0rc11 | core's release index, from `contract-charter-v0.2.0-rc.11` (the wheel and its `.sha256` were published 25 Dec) | Lock hash = the release's `.sha256` | At about 18:52 UTC the index served up to rc10; the hourly `release-index-refresh` picks it up |
| Charter service `service-v0.1.0-rc.11` | `pins/charter-service.source.yaml` via `spec-kitty service vendor` | `SHA256SUMS` (jar `585c1083…`) | Released 25 Dec; main pins rc.10 |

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
