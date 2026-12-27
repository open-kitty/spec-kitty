# #8614: does the nightly escalation's P0 re-add matter?

- **Op:** 01MAWKFYZPVEQ6NXP0M4A1J83A (`spec-kitty dispatch`), read-only research.
- **Base:** origin/main `01baae01`, 2026-12-27.
- **Squad:** a squad of four subagents, each loaded with an agent profile:
  - mechanism: debugger-debbie
  - purpose: researcher-robbie
  - related surfaces: analyst-annie
  - opposed reviewer: reviewer-renata

  All are the same model in the same session, so the opposed review was adversarial in framing. It was not independent. Its load-bearing claims were checked against code and the GitHub API. Nothing was changed: no issue, PR or code edit.

## The Operator's question

> "Why is that an issue? If there are stale tests, they need to go. Unless the script has the tests hardcoded."

**Short answer:** the Operator is right about the stale tests, and the script does **not** hardcode tests. #8614 is still partly valid, for a narrower reason than it states. The script re-adds `priority:P0` over a priority that a person already set. That contradicts the script's own contract ("a field a human already set is never overridden"), and it has never yet fired in practice. The rest of #8614 is either fixed already by #8607 or a policy question for the Operator.

## 1. What the script does

The script is `scripts/ci/nightly_escalation.py`, invoked from `.github/workflows/ci-nightly.yml`.

**Unit of escalation and matching**

- One standing issue per `--suite-key`, which means per nightly job or shard, never per test. There are 20 call sites. Examples: `ci-nightly.yml:208` performance, `:586` interpreter shards, `:1547` out-of-matrix, `:2164` acceptance-bdd, `:2242` mission-state-audit, `:2292` security-scans, `:2403` events-latest.
- An existing issue is matched by a hidden body marker, `<!-- nightly-escalation-key: <key> -->` (`:77`).
- The search covers **open issues only** (`:496-506`). A closed issue is never reopened: the next red creates a new issue.
- Escalation runs on `refs/heads/main` only (`:134`, `:414`).

**What happens on red**

- **No open issue:** it creates one with `priority:P0` and `from:ci` (`:429-434`), then runs triage (`:356-374`):
  - sets type `Bug` if no type is set (`:315-320`);
  - sets milestone "4.0.0 release scope" if no milestone is set (`:323-331`);
  - makes it a sub-issue of #5106 if it has no parent (`:334-342`).
- **Open issue exists:** it comments, rewrites the recorded failing-test ids from the xunit report, and runs the same triage again (`:419-427`).
- **`_ensure_labels` (`:305-312`):** adds `priority:P0` and `from:ci` whenever either is missing. It never looks at other `priority:*` labels.

**What happens on green**

- The first green run comments and closes the issue (`:447-451`). A job result other than success can never close it (`:182-190`).
- A suite exit of 0 or 5 (no tests collected) counts as green (`ci-nightly.yml:207`).
- So when a stale test is fixed or deleted, the suite turns green and the issue closes, but only if every other test in that suite or shard passes too.

**What is hardcoded**

- In the script:
  - the `priority:P0` and `from:ci` labels (`:78`, `:125`);
  - type `Bug` (`:123`);
  - the milestone title (`:127`);
  - parent #5106 (`:129`).
- In the workflow: the suite keys.
- **No test names or counts are hardcoded.** Failing test ids come from the xunit report (`scripts/ci/nightly_xunit.py:127-207`).

## 2. Is #8614 a real problem?

**Partly real, partly mis-framed, partly obsolete.**

| #8614 claim | Verdict |
|---|---|
| Re-adds P0 on every red run, over a human's triage | **Holds in code, latent in practice.** `_ensure_labels` re-adds P0 beside a human's P1 while a suite stays red. Type, milestone and parent defer to a human (`:316`, `:324`, `:335`), and the docstring (`:26`) says every field defers, so the label path breaks the script's own contract. No test covers it: `test_back_fill_never_overrides_a_human_triage_decision` (`tests/ci/test_nightly_escalation.py:897-909`) only covers an issue that still carries P0. It has **not** happened yet. For #8572, #8573, #8582 and #8488, the last bot bump came at 10:26–10:34Z, the human retype to Task/P1/M8 at 15:48Z, and the manual close at 19:27Z, seconds after #8607 merged. No bump came in between. |
| The four stale-test P0s distort the picture | **Obsolete.** #8607 (f6929e07) fixed those tests and the issues are closed. Whether those suites are now green is **unverified**: no nightly has run since the merge. The last five mainline nightlies, up to 52093787310 on 0544370f, were all red. |
| "A failed check is evidence, not a severity": file without type or priority | **A policy reversal, not a bug.** Auto-P0 on filing was chosen deliberately: FR-007 (mission ci-coverage-honesty-01M3CZVN, ADR `docs/adr/3.x/2026-09-26-1-ci-coverage-honesty.md:49-58`, so that a red mainline nightly self-surfaces) and #5517 (triage on file). Reversing it is the Operator's or Architect's ruling. |

**Is P0 load-bearing?**

- **Not mechanically.** `scripts/ci/release_nightly_gate.py:172` reads the run's `conclusion` only, never labels. A red main nightly blocks a release whatever its label.
- **For people, yes.** `RELEASE_CHECKLIST.md:65-70` and ADR 2026-07-17-1 (P0 = accepted release-blocking defect) make each open P0 an Operator release decision and a release-notes line.
- So an auto-P0 that a person has already overruled puts a false item on the Operator's go/no-go list.
- #8614 also cites an A2 gate ("no open P0 Bug"). We did not find it in the repo.

**On "stale tests need to go"**

- The root fix is right: those reds were real reds of main, and the signal was honest.
- "Go" should mean updating the test to the current contract, or deleting it when its guarantee no longer exists. Deleting a test because it is red is retry-to-green by other means.
- The script cannot tell a stale-test red from a product red, because both are failing ids in an xunit report. Only a person reading the failure can tell. That is why a priority a person sets after reading it should win over the automation.

## 3. Recommended disposition

**Narrow #8614. Do not close it, and do not implement it as written.**

The smallest change (one PR, about 10 lines plus 2 tests):

1. In `_ensure_labels`, skip `priority:P0` when the issue already carries any `priority:*` label. `from:ci` stays enforced. This is the same "never override a human" rule that type and milestone already follow, and it makes the docstring true.
2. **Milestone fix.** Milestone #11 "4.0.0 release scope" has been **closed** since 2026-12-21, and the lookup reads only open milestones (`:524-528`). So the milestone step has failed with a `::warning::` on every filing since then. It degrades the filing but does not block it. Either point `MILESTONE_TITLE` at the current scope milestone, or drop the step. The Operator decides which milestone, if any, a nightly red belongs to.
3. **Behaviour tests:** a human-set `priority:P1` survives a red bump with no P0 added; a filing with no open milestone still files the issue.

**Separate decision for the Operator: severity and type on first filing.**

- Keep auto-P0 and Bug (status quo): a red main nightly is release-blocking until a person reads it.
- Or file as `from:ci` plus a needs-investigation state, with no priority or type until triaged.

The change above holds under either choice.

## 4. Related surfaces, ranked

1. **All tracker writes from CI go through this one script.** All 20 `issues: write` grants sit in `ci-nightly.yml` and feed `nightly_escalation.py`. There is no other auto-filer, re-labeller or auto-closer in Core.
   - `security-scans` (a new bandit or pip-audit finding), `mission-state-audit` and `events-latest` are also filed as P0 Bugs. A dependency advisory or an upstream-events drift is not obviously a P0 product Bug.
   - This is worth considering in the Operator's severity ruling. It is not part of the minimal fix.
2. **Quarantine hides three tests that nothing ever runs.**
   - `tests/conftest.py:337-362` skips `@pytest.mark.quarantine` unless `SPEC_KITTY_RUN_QUARANTINE=1`. No workflow, script or Makefile sets that variable, and `pytest.ini:75` says the visibility lane is gone.
   - The tests:
     - `tests/review/test_verdict_save_performance.py:55`, citing #901
     - `tests/specify_cli/acceptance/test_accept_gate_read_surface.py:48`, citing #1021
     - `tests/characterization/test_trio_transitions.py:41`, citing #1021
   - #901 and #1021 are both closed and unrelated, so these tests are tracked nowhere.
   - This is a test-name list with no feedback loop, and it is the closest thing here to what the Operator asked about. **It deserves its own issue**: fix or delete the three tests, or restore the visibility lane. It should not be folded into #8614.
3. **The p0_repro lane is empty today.**
   - `tests/_support/p0_repro.py:136-147` takes the marker as authority and never checks whether the pinned issue is still open.
   - The risk is latent: a marker pinned to a closed issue would stay hidden from PRs.
   - An optional nightly-only warning when a pinned issue is closed would cover it.
4. **`out_of_matrix_test_dirs`** (`.github/ci-module-registry.yml:774`, 51 entries, each with a reason and enforced by `tests/ci/test_gate_selection_out_of_matrix.py`). A red there is delayed to the nightly, not hidden.
5. **Clean:** no retry-to-green (no `--reruns`, no flaky plugin), no known-red ledger, and no `continue-on-error` around a gating pytest run. The xfails sampled are `strict=True` with a reason. All 20 were not each verified.

The bandit and pip-audit baselines hold findings, not tests, and are low risk.

## 5. Unverified

- Whether the suites behind #8572, #8573, #8582 and #8488 are green on main after #8607: no nightly has run since the merge.
- The "no open P0 Bug" A2 gate cited by #8614: we did not find it in the repo.
- Every xfail being strict: 20 hits, sampled only.
- Whether the `pull-requests: write` grant at `release-readiness.yml:47` is used by any action: inferred unused.
- Other repositories' CI: not scanned. GitHub access is limited to Core.
