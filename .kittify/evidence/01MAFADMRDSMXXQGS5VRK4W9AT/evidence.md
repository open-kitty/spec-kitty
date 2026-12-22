# Core post-Saving Grace stabilisation: scoping recommendation

Op `01MAFADMRDSMXXQGS5VRK4W9AT` (RC9 dispatch, architect-alphonso). Read-only, against Core main `4be28dbb`. Evidence: nightly 51031473158 at `e854dca1`, the first scheduled nightly after Saving Grace. None of the failing test files or workflows changed between `e854dca1` and main.

**The squad and its independence.**
- Three profile-loaded, read-only subagents:
  - debugger-debbie: the nightly reds;
  - architect-alphonso: acceptance, RC10 and #8410;
  - reviewer-renata: an opposed lens that tried to refute 13 claims from the other two.
- All three run on the same model. I briefed all three, and I briefed Renata after reading the other two reports. This is cross-checking, not independent review.
- Renata confirmed 7 claims, amended 4 and confirmed 2 in part. Where she amended a claim, this document uses her amended version.

## 1. Defects still reproducible on main

| Item | Reproduced on main? | Classification |
|---|---|---|
| **#8431**: 3 cloud-setup tests | Yes, 3 fail | **Obsolete test of a retired capability.** Pack sync went with Saving Grace (`76775a11`). One guarantee survives: a failed mandatory setup step fails the script. |
| **#8432**: `test_fr020_valid_p_control[setup-plan]` | Yes, deterministic | **The test observes more than it guarantees.** `25a1de6d` made setup-plan commit in P, as the spec intends (US1-AS2, FR-005). The real guarantee is that R stays unchanged. |
| **#8433**: upgrade-floor gate, 3 tests | Yes, 3 fail | `[charter status]` tests a retired command. Two negative controls fail on `MISSION_DEFINITION_NOT_FOUND`: their fixture needs updating, but the guarantee they test is live. Without the fix, both controls are blind. |
| **#8391 (i)**: lane-tip p95 50 ms | No: 5 serial runs pass, and it passed on 22 Dec | **The measurement is not reliable.** A `timing` test in a file marked `unit` runs under `-n auto` in the interpreter shards. No CI lane selects `timing` at all. Section 3 covers the threshold. |
| **#8391 (ii)**: `check_prerequisites_reports_primary_not_coord` | Yes, deterministic | **Outdated fixture** (no recorded Mission Type), live guarantee (#2087). The test's `.get("feature_dir","")` hid the error. |
| **JVM Acceptance BDD** (not reported: 45 of 72 red on ubuntu, plus windows) | The fixture sequence was reproduced through the CLI. The Java run was not. | **Outdated fixture.** `acceptance-jvm` never supplies a Mission Type. The root cause is inferred; the log does not print stderr. |
| **Nightly escalation crash** (not reported) | Read in the log and the code | **Real defect in the CI machinery.** GitHub gave `needs.acceptance-bdd.result = abandoned`, and `nightly_escalation.py --job-result` rejects any value it does not know (exit 2). The BDD red therefore never got a P0. |
| **#5458, #5464** | Yes, both still red in the p0 lane | Real, open, deferred. See section 5. |
| 8 other p0 repros (#7862, #8386, #5465, #5756, #5764, #7734, #8392, #5723) | Closed 22 Dec, markers removed. 15 tests pass without the p0 filter. | Fixed. No nightly has yet confirmed them at main. |

**Pattern.** Six of the seven reds follow from one cause. Saving Grace changed behaviour on purpose, and the suites that only run nightly were never brought along with it. No consumer journey is broken. A fresh rc10 project works: `init --mission-type <open-packs software-dev>`, then `agent mission create`, then `next` returns `discovery`. That was checked by running it.

## 2. Verification that can legitimately be retired

- Two pack-specific tests in `test_cloud_session_setup.py`. Re-target the third, `test_failed_pack_sync_fails_the_script`, to a step that is still mandatory (`uv sync` or `pip install -e`).
- The `[charter status]` row in `test_upgrade_floor_gate_8132.py`, together with its dead allow-list entry `("charter","status")` at `src/specify_cli/compat/safety.py:154`. Do not put `charter context` in its place: it consults an external provider, so making it floor-safe would be a new product decision.
- The P-HEAD part of #8432's snapshot. Keep R's and the sibling's entries and the branch list byte-exact. Assert that P's new commit touches only P's mission directory.

No assertion is weakened, no threshold widened, no exemption added.

## 3. #8391: is the threshold legitimate, and is the signal reliable?

**The threshold is legitimate.** It is NFR-001 of `single-branch-topology-honesty-01M3M22V`, the #5115 P0 remediation: the hook must start no interpreter, and a Python hook would cost about 1.3 s.

**The signal is not reliable in CI.**
- The hook really costs single-digit ms.
- The p95 gap compares two p95 values measured one after the other. Run serially, it swung from −1 to 35 ms.
- The 130 ms reading is load noise from `-n auto`.

**Remedy.**
- Add `and not timing` to the interpreter-shard selection (and the shard roster).
- Interleave the with-hook and without-hook samples.

**Consequence.** After that change NFR-001 has no CI evidence: no lane selects `timing`. The test's docstring places it in a run at mission end, by Operator rule. A serial nightly `timing` lane would be a new mechanism, not a restoration: one did exist once, and why it was removed is not recorded. **This is a decision for the Operator (D3).**

## 4. Proposed slices

**Op A: bring the nightly-only suites up to date after Saving Grace.** One Op, test and fixture changes only, python-pedro.
- #8431: retire 2 tests, re-target 1, record them in `removed_tests.json`.
- #8433: drop the retired row and the `safety.py` entry; supply a Mission Type in `_initialized`.
- #8391 (ii): record a Mission Type; assert the exit code first.
- #8432: narrow the snapshot as described in section 2.
- JVM BDD: `ensureProject()` and the lifecycle fixture run `mission-type add` from the pinned Open Packs copy.
- Sweep the remaining nightly-only suites for create or init fixtures that supply no Mission Type.

Exit criterion: a green nightly for those suites. That also lets the P0 automation close #8431, #8432 and #8433.

**Op B: CI escalation and timing selection.** One Op, small.
- `nightly_escalation.py`: treat any `--job-result` other than success as red, name it, and add a regression test.
- `and not timing` plus interleaved samples (#8391 (i)).
- A serial timing lane only if D3 says so.

**Op C: correct false disclosures.** Docs and messages only; no mechanism changes.
- `docs/guides/how-to/missions/accept-and-merge.md:189-197` says accept re-runs live and hand edits do not stick. Both are false today.
- `src/specify_cli/acceptance/gates_core.py:627-635` promises a post-consolidation op that is not wired.
- The `init` hint advertises a `/spec-kitty.charter` command that does not exist (`init.py:1725`).
- `connect-to-a-charter-service.md:44` says "qualified"; it should say technical evidence.
- CLAUDE.md names Charter pin rc.6; the pin is rc.7.
- Name the Open Packs release that pairs with rc10.

**Op D: harness, not an rc10 blocker.**
- `tests/conftest.py:1117` builds the pinned test environment with no `--extra-index-url`. It fails every time on `spec-kitty-events==12.0.0` and silently falls back to the offline seeded environment, so the "pinned" environment is fictional.
- Hand this to the lock and install session (`session_01E5wJUChoNLS5HDemCez9rs`), which owns that ground, rather than opening a new Op.

The four can run in parallel, and none touches the in-flight branches.

## 5. Related issues and referrals

**Shared root of #5458, #5464 and #8427.** Incumbent code decides legality or a verdict by fixed name and never consults the definition:
- #5458: the guard is keyed on the target lane `FOR_REVIEW` (`tasks_move_task.py:2007,2036`), so `--to in_review` walks past it.
- #5464: `enforce_negative_invariants` keeps a terminal verdict on purpose (#1834, `matrix.py:1167-1194`).
- #8427: the other half of the same #1834 design, with a dead verifier and a script nothing runs.
- #8447: type and kind keyings (`_substantive.py:377`, `mission_setup_plan.py:430`, `retention.py:71`).

**Risk.**
- The harm is false acceptance or approval, not data loss.
- Consolidation never reads the acceptance verdict to delete or clean up.
- One fact lowered the risk: #5465 is fixed.
- **No new integrity or data-loss risk was found, so no case for revisiting the deferral.**

**Referrals.**
- **Clockwork follow-up** (evidence corrections):
  - `execution-traces.md:781` says implementation evidence refuses a move toward review. That is inaccurate for the owned arm (#5458).
  - Record the #1834 rule that keeps terminal verdicts as an observed fact.
- **Crossroads, then Undertaking II:**
  - #5458: its missing `for_review → in_review` guard is already Crossroads capital-inventory §29.
  - #5464 and #8427 together: the line between fulfilment and authorised acceptance.
  - #8447: already routed by #8446 (Q3).
  - Closed #5939 (single_branch hollow WP) is the sibling of #5458 and should be considered with it.

**#8427 options.** Retiring it removes machinery but turns a silent pass into a refusal, and pre-empts #5464's design. Wiring it adds machinery. **Recommendation:** change no mechanism now (only Op C's disclosure fixes) and refer #8427 to Undertaking II with #5464. That is D2.

## 6. Dependencies and order

- **#8446** (rc10 minimum): 74 checks green, waiting for review and merge. It has no file overlap with Ops A to D.
- **#8434**: shows merge conflicts. Saving Grace needs to rebase it.
- **Shattered Glass (#8399)**: the discrepancy about gates failing on stale entries is still open on the issue, with no update since 21 Dec. No overlap found.
- **Order:**
  1. Ops A, B and C, in parallel.
  2. #8446 merges.
  3. A nightly at the merged SHA. That run is the first evidence for the 8 fixed P0s too.
  4. The release decision (D1).
- **#8410 is M2 (4.0.0), not rc10.** It is blocked outside Core:
  - a Charter RC carrying S1+S2 (the latest is `service-v0.1.0-rc.7`);
  - the following Open Packs release (the latest is `v0.3.0`);
  - Charter's documented pack-registration journey (Core's guide still describes the config-root route, which does not qualify).

  Core can prepare now:
  - the standalone qualification run on the rc10 wheel;
  - the docs fixes in Op C;
  - a client-adoption change ready to land;
  - moving the test fixture's Open Packs pin (`138e917`) to `v0.3.0`.

  The governed run waits for the released Charter and Open Packs.

## 7. Stays deferred

- #5458 and #5464: Undertaking II.
- #8427: with #5464 (if D2 is accepted).
- #8447: Undertaking II.
- Any serial timing lane: unless D3 says otherwise.
- The governed half of #8410: waits for external releases.
- The M1 issues with no owner (#8087, #7958, #4221): the Operator to re-home or confirm.
- #8326 (rc9 tag and SHA256SUMS): still needs a decision. It is release mechanics, outside this scope.

## 8. Minimum for a usable RC10

1. Merge #8446.
2. Ops A and B, so the nightly can be judged.
3. Op C, at least the `init` hint and the false acceptance promises: these are the instrument we will be using.
4. A green nightly except for the deferred P0s, then D1.
5. Assemble the changelog (81 fragments under [Unreleased] - 4.0.0rc10) and follow RELEASE_CHECKLIST.

## 9. Decisions for the Operator

**D1: rc10 cannot publish while #5458 and #5464 are open P0s.**
- ADR 2026-07-17-1 (Amendment 2026-10-04, line 75) says an open P0 reproduction blocks every release. The release gate needs a green nightly, and the p0-repro job fails.
- The documents contradict each other: the ADR allows a `skip_nightly` bypass, while `RELEASE_CHECKLIST.md:64-68` says it "is not a release route".
- The Operator raised both issues to P0 on 21 Dec. I could not find the 22 Dec deferral written on either issue. Please put it on record there.
- Options, with what each costs in honesty:
  - (a) A disclosed waiver. This first needs the contradiction between ADR and checklist reconciled.
  - (b) An explicit ruling that lowers both from P0 to deferred, with strict `xfail` residuals. There is precedent: `test_canceled_content_residuals.py`.
  - (c) Fix them now. That contradicts the deferral.
- Recommendation: (b). It matches the decision already taken and keeps the record honest.

**D2: #8427.** Change no mechanism, correct the disclosures, and refer it to Undertaking II with #5464 (recommended)? The alternatives are retiring it now or wiring it.

**D3: NFR-001 evidence.** Once the `timing` test leaves the parallel shards, accept that it runs only at mission end (as its docstring says), or add a serial nightly `timing` lane?

**D4: #8410's milestone.** Confirm it gates 4.0.0 final, not rc10. Confirm the docs should downgrade the claim about rc.7 being "qualified".

## Disclosure

- **Session-local side effect:** one subagent's temporary `spec-kitty init` overwrote this container's global `~/.claude/commands/spec-kitty.*` with rc10 copies. Nothing was pushed and the repository is unaffected.
- **Nothing filed:** no issues were opened, closed or commented on, and no product files changed.
- **Branch:** the Op record lives on a local branch only, because this session cannot push.
