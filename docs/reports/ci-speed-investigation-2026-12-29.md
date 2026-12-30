---
title: Why pull-request CI became slow, and what fixed it
description: Findings, measurements and decisions of the CI speed investigation of 29 December 2026.
doc_status: active
kind: Explanation
updated: '2026-12-30T00:00:00Z'
---

# Why pull-request CI became slow, and what fixed it

Investigation of 29 December 2026, with results up to 30 December, 06:30 UTC.

## Summary

- **Most of the 90 to 100 minutes was waiting for a runner**, not testing. About 20 jobs could run at once, and each full run asked for about 30.
- **Each job used its runner poorly.** It ran its tests one at a time on a machine with four virtual CPUs.
- **One real slowdown came from product code.** Since #8681, every status write read the Mission's recorded definition three times with a slow parser. Real Missions paid this cost too.
- **Four pull requests landed.** The longest test job fell from about 30 minutes to between 9 and 13, and runner time from about 213 minutes per full run to between 97 and 126.

## Results

These figures cover the `CI Modules` workflow only. "Wall time" runs from the start of the run to the end of its last test job, so it includes waiting for runners.

| Full runs | Test jobs | Runner time | Longest job | Wall time |
|---|---|---|---|---|
| 26 December, median | 28 or more | 212 min | 25 min | 39 min |
| 28 December, median | 28 or more | 212 min | 29 min | 91 min |
| 29 December, median, before the fixes | 28 or more | 213 min | 30 min | 99 min |
| Four workers only (#8719), one run | 21 | 138 min | 18 min | 50 min |
| Three runs on 30 December, after all fixes | 20 or 21 | 97 to 126 min | 9 to 13 min | 15 to 28 min |

**Read the last row's wall time with care.** Those runs were at night, when few other jobs competed for runners. The longest job and the runner time are the fairer comparison. Wall time on a busy day has not been measured since the fixes.

Run ids: four workers only, 52631344639; after all fixes, 52648980388, 52649218261 and 52677558472. The branch of 52649218261 does not contain the fixes itself; it is counted because GitHub tests a pull request merged with `main`, and it ran the new 21 jobs.

## What made CI slow

### 1. Waiting for runners

The work per full run stayed flat at about 212 minutes from 26 to 29 December, while wall time more than doubled. Observed concurrency peaked at about 20 jobs for most of 29 December. Cancelled jobs used 903 of the 15,860 runner-minutes in the runs that could be listed.

### 2. Tests ran one at a time

Splitting the suite into about 30 jobs was not the main waste. Setup costs about 50 seconds per job, roughly 12% of runner time. The larger waste was that each job left most of its machine idle. A workflow comment said the suite was not safe to run in parallel within a job; no module showed that when tested.

### 3. Repeated reads of the Mission definition

#8681 made every status write load the recorded Mission Type three times. One load parsed about nine YAML files in about 47 ms. Two sample tests did 132 loads between them.

Combined test time of the two consolidation jobs:

| Period | Seconds |
|---|---|
| Before #8630 | 2760 to 3131 |
| After #8630 | 2252 to 2439 |
| After #8666 | 2299 to 3540 |
| After #8681 | 3695 to 4718 |

The first report of consolidation jobs going "from 24 to 48 minutes" mixed this increase with normal variation. Those jobs already took between 18 and 34 minutes from 25 December.

**Why YAML, when Charter answers in JSON?** Core writes Charter's answer to disk as YAML in `kitty-specs/<mission>/mission-type/`, then reads and verifies that copy. Changing the recorded format is a separate design question. The fix did not need it.

## What changed

| Pull request | Change | Effect |
|---|---|---|
| #8719 | Four workers per test job; 21 jobs instead of 32 | Runner time from about 213 to 138 min in one run |
| #8718 | One definition read before the lock instead of two, and a faster parser | Two sample tests from 35.7 s to 21.1 s, with coverage on |
| #8721 | Three redundant consolidation tests removed | About 25 s of test time per full run |
| #8717 | The stand-in for the Charter client is checked against the real client | No time saved; closes a gap |

- **#8718 keeps the read under the lock.** That read refuses an altered or unreadable record. A status write therefore does two reads, not one.
- **#8719 keeps the same test selection and coverage.** The three `timing` tests in these jobs stayed at least six times below their limits on an overloaded machine, so they need no separate step.
- **#8717 found one mismatch.** The stand-in carried a field that Charter's contract does not have. The rest matched.

## What the slow tests protect

Most slow consolidation tests protect rules that still apply. Their cost comes mainly from building a complete Mission for each case.

Each removal in #8721 was checked by breaking the rule on purpose and confirming that another test failed:

| Removed | Still caught by |
|---|---|
| `test_exempt_set_computed_once_per_lane` | `test_window_check_cost_is_independent_of_commit_count` |
| `test_own_lane_approval_stamp_does_not_exempt` | `test_stray_commit_between_two_approvals_refuses` |
| the `dependency_refs` / `bound` order case | the `dependency_refs` / `canceled_dependency` case |

- **One cover was given up.** Nothing now fails if the exempt set is computed twice per lane instead of once. That is a small fixed cost.
- **The check changed the plan.** The review had proposed removing the `canceled_dependency` case, but it is the only one that catches one of the reorderings.

Ideas that were examined and rejected:
- **Deleting `test_mission_corpus_recovery.py` (464 s).** Its replacement runs only at night, so pull requests would lose the cover.
- **Checking only a sample of the archived work packages.**
- **Retiring `TestRunOrderIsFrozen`** without a replacement.

## Open points

1. **Out-of-date documentation.** `docs/development/testing/ci-performance.md` still says module jobs gain no "unrestricted internal parallelism". #8719 did not update it.
2. **Busy-day wall time** needs measuring to show how much queueing remains.
3. **Consolidation is usually the slowest module.** Its three jobs took 7 to 13 minutes in the three runs after all fixes. In one of them `upgrade` was slowest, at 9 minutes.
4. **Sharing test setup** was postponed. Each file's tests are split across jobs, which limits what sharing can save.
5. **More trimming is possible, but not proven.** Candidates are `test_approved_lane_resolution_route.py`, `test_approved_content_presence.py` and parts of `test_mission_creation_family.py`. Each needs the same broken-rule check first.
6. **YAML or JSON** for the recorded definition is a decision for the Architect.

## How far to trust this

- **Before the fixes:** medians of full runs, taken from GitHub's job data. Reports with per-test times could not be downloaded, so those come from job logs and cover only tests longer than one second.
- **After the fixes:** four runs in total. The direction is clear; the exact figures will move.
- **Timing samples:** the 35.7 s and 21.1 s figures are one run each on one machine. Without coverage, two runs each gave about 22 s against 17 s.
- **Parallel safety:** every module passed at least once on four hosted workers. Rare failures that depend on test order could still appear.
- **Review of the slow tests:** one agent proposed removals and a second, using the same model, challenged them. That is not an independent review. The broken-rule checks are the evidence.
