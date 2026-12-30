---
title: Four follow-up directions, weighed against the CI evidence
description: Assessment of verification distribution, a local build server, CLI cost and a persistent execution service, 30 December 2026.
doc_status: active
kind: Explanation
updated: '2026-12-30T00:00:00Z'
---

# Four follow-up directions, weighed against the CI evidence

Assessment of 30 December 2026, for the Operator and the Kira Architect assistant. It builds on the [CI speed investigation](ci-speed-investigation-2026-12-29.md). Nothing was implemented.

**Revised the same day.** Section 3 gained the start-up trial. Section 4 was rewritten after the reply from the Architect and Custodian: the first version judged an architectural direction by its speed and prescribed a sequence. The measurements are unchanged.

## Conclusions

| Direction | Verdict |
|---|---|
| Verification distribution | Worth doing in one small step: full tests only when a pull request is ready. Hold the rest until a busy day has been measured |
| Local build server | A useful convenience, not a CI fix. Try it with one script |
| The CLI repeats expensive work | Confirmed, but the main cost is loading Python modules, not reading or parsing files |
| Persistent execution service | The intended direction, for architectural reasons. Performance is a modest extra benefit, and most of the start-up gain does not depend on it |

## 1. Verification distribution

### Observed

All workflows on 29 December, 08:00 to 20:00 UTC, before the fixes: 701 runs, 10,385 runner-minutes.

- **By trigger:** pull requests 75%, pushes to `main` 20%, nightly 4%.
- **By workflow:** `CI Modules` 72%, `CI Router` 18%.
- **Drafts:** 29% of pull-request minutes were spent while the pull request was a draft, about 22% of everything.
- **Superseded runs:** cancelled ones used 19% of pull-request minutes. Another 35% went to runs that finished before a newer push.
- **Pushes:** 6 of 20 branches had six or more tested commits, 51 of 78 in all.
- **Queue since the fixes:** the median wait was 0.1 minutes for most of the night and early morning, against 2 to 40 minutes on 29 December. The load was much lighter too, about 1,750 runner-minutes in 6.5 hours.

### Already in place

Module selection by changed files, cancellation of superseded pull-request runs, skipping a ready run whose tested key is already green, and the `pr:pause-ci` label. Pushes to `main` already drop superseded pending runs. No workflow treats a draft differently.

### Contrary evidence

- **The queue may already be mostly solved.** Full runs now cost about half as much. On the same workload, demand would fall from about 72% of the 20 slots to roughly 45 to 50% (estimate).
- **Nightly is a weak safety net today.** 9 of the last 12 nightly runs were red. The causes were not examined.
- **Expensive modules do catch things.** From 24 to 29 December, 20 of 335 runs had a failed shard: `cli` 7, `execution_context` 4, `consolidation` 3, `core_misc` 2, `status` 2, `agent` 1, `ci` 1. `upgrade`, `next` and `lanes` had none in 82 to 93 runs each. Pull-request runs stop at the first failure, so these counts are a minimum.

### Recommendations

1. **Run module shards and the heavy architectural tests only when a pull request is ready.** Drafts keep lint, layer rules, terminology and the fast gates. This saves at most the 22% above; a run moved to the ready moment is not saved.
2. **Push when a result is wanted, not per commit.** An instruction, not a mechanism.
3. **Do not build a limit on concurrent expensive runs.** GitHub's default concurrency group keeps one running and one pending run and cancels the others, so a shared group would drop other people's checks. The 20 slots are already a limit.
4. **Do not add a manual "request expensive checks" step.** Module selection already decides that, and a forgotten request looks like a green result.

### Candidates to move from pull requests to `main`

| Tests | Seconds per full run | Proposal |
|---|---|---|
| `tests/upgrade/test_mission_corpus_recovery.py` | 464 to 530 | `main`, and pull requests that touch upgrade or Mission reading |
| `tests/terminus/test_approved_lane_resolution_route.py` and `..._three_lane.py` | 443 to 489 | Keep one journey per distinct route; the rest on `main` |
| `tests/lanes/test_incorporate_sibling_lane.py` | 137 to 179 | `main`, and pull requests that touch lanes or consolidation |
| `tests/terminus/test_canceled_dependency_fast_forward_verdicts.py` | 135 to 150 | `main`, and pull requests that touch consolidation |

Together about 12% of the test time that could be measured. The remainder is spread over nearly 500 files, so moving files cannot gain much more. Rollback, "no branch moved" and approval-bound tests should stay on pull requests that touch consolidation: a miss there damages users' repositories.

**Main risk:** a red `main` blocks every branch. Moving tests there only works if someone owns a red `main` the same day.

## 2. Local build server on Catlena

**Would it address the bottleneck?** The bottleneck was slots, and that has eased. A local server helps by preventing pushes that only exist to get a result. Its size depends on how many sessions can reach Catlena; cloud sessions such as this one could not, so far.

| Best on Catlena | Keep on GitHub |
|---|---|
| Consolidation, terminus, lanes and `next` tests before a push | The checks that decide a merge |
| Repeated runs while debugging, planted faults, profiling | Fork pull requests |
| Rehearsal of the nightly corpus and performance checks | Windows and other platforms, release builds |

- **Do not register it as a runner for this repository.** The repository is public, and pull requests could then run foreign code on the machine.
- **A local green should not replace a required check.** That needs a trust and evidence mechanism, which is the framework you do not want.
- **Start with one script:** a checkout of the exact commit, `uv sync --frozen --all-extras`, pytest with a fixed number of workers, and a lock that allows one or two runs. `uv` already caches dependencies.

**Unknown:** Catlena's processor, memory and operating system. It matters: these tests start thousands of git processes, and process start is slower on macOS than on Linux.

## 3. Where the CLI spends its time

### Method

One small Mission with one work package, driven from `init` to approval by 15 separate commands, each split into exclusive time categories. Run on `main` (`78cde250`) and on the Events write-flip branch, #8716 (`67083cec`). One journey each on a four-core cloud machine, so treat differences under about 15% as noise.

| Share of time | `main` (31.1 s) | #8716 (36.0 s) |
|---|---|---|
| Loading Python modules | 57% | 59% |
| Other Python work | 20% | 20% |
| Git and other subprocesses | 14% | 11% |
| YAML | 5% | 5% |
| File access | 3% | 3% |
| Calls to the Events services | under 1% | 2% |

### Findings

- **Start-up.** `spec-kitty --version` takes 1.5 to 1.8 s; bare Python takes 0.02 s. It loads 1,340 to 1,380 modules, about 670 of them Core's own. `import specify_cli.status` alone takes 0.7 s, because it pulls in packages such as `consolidation`. Python with Typer and Rich takes 0.08 s.
- **Repeated work across commands.** In one process, `agent tasks status` took 1.4 s the first time and 0.26 s after that. On #8716: 1.8 to 2.0 s, then 0.3 s.
- **Repeated work within a command.** A `move-task` to `approved` starts about 420 git processes; about 308 are `git worktree list`. The call goes through a read cache (`cached_git_read`) that is not switched on for this command. Reusing one answer cut a refused move from about 1.9 s to 1.4 s on `main`. It survives on #8716.
- **Repeated service reads.** On this repository, `agent tasks status` read the same Mission's history from Events 19 times, for one question: is it merged?
- **File access is cheap.** The same command opened 508 `meta.json` files among 871 Mission folders. All 1,618 file opens took about 0.01 s, with files already in the system cache. Cold disks were not measured.
- **YAML is no longer a main cost** since #8718.

### Tests behave differently

Most tests call Core inside one process, so start-up hardly counts. In three expensive test files, git and other subprocesses took 56%, 65% and 79% of the time; YAML took 4 to 7%. One file with 29 tests started 20,000 git processes. That includes git used by the test setup.

### Start-up trial

A throwaway copy of `main`, changed step by step. Each row includes the steps above it. The time is the median of 9 to 11 runs of `agent tasks status` on the small project; the output stayed byte-identical at every step.

| Step | Time |
|---|---|
| `main` as it is | 1.60 s |
| Core loads its own modules on first use | 1.26 s |
| The `spec_kitty_events` package loads on first use | 0.91 s |
| Only the `tasks` commands are registered, not every `agent` command | 0.78 s |
| Limit: without the check of globally installed agent skills | 0.70 s |
| Limit: also without the project version check | 0.53 s |

- **About half of the time can go without changing what the command does.** The last two rows remove real checks, so they only show the limit.
- **Deleting `spec_kitty_events` helps by itself:** 1.60 to 1.39 s on otherwise unchanged Core.
- **Every command checks all globally installed agent skills.** This costs about 0.08 s.
- **How it was done:** a script moved 8,457 imported names in 716 files into the functions that use them. That gives an estimate, not a change to land: the test suite was not run and only one command was compared.

### Verdict on the hypothesis

- **Right:** short-lived processes do repeat costly work.
- **Not supported:** file discovery, YAML, validation and context rebuilding are not the main cost. Module loading is.
- **Separate problem:** the repeated git and service calls happen within one command. A resident process would not remove them.

### Repeated service lookups, measured on #8716

One run of the 15-command journey on #8716 at `853e1dd1ae`, with the lookups timed separately.

- **How often:** `implement` read the Mission overview 29 times. It looked up the read or write service 34 times.
- **What one repeated read costs:** about 14 ms. About 11 ms of that finds and checks the service: the version pin 6 ms, the worktree list 2 ms, identity and health about 3 ms. Fetching the data takes 2 to 3 ms.
- **What follows:** remove the repeated discovery and keep every status read fresh. Caching the status would save 2 to 3 ms per read and risk stale answers just before a change is written.

Pull request #8731 does this. It opens Core's existing read cache for every command that goes through the root callback, reads the pin once per command, and still checks the service before each use.

| Same journey, median of three runs each | Before | After |
|---|---|---|
| Git processes, all 15 commands | 1,984 | 459 |
| Git processes, `move-task` to `approved` | 377 | 33 |
| Time inside the commands | 26.1 s (25.0 to 27.8) | 22.7 s (21.6 to 23.9) |

The process counts were the same in every run. The times come from one machine. The issue for this work is #8725.

### Recommendations, with the cutover in mind

1. **Load modules only when a command needs them,** starting with `specify_cli.status`. Leave `spec_kitty_events` alone: it is about a fifth of import time, and the Python package is due to be deleted.
2. **Use one worktree listing per command,** cleared after a command changes worktrees.
3. **Read a Mission's history once per command.** This is new Events-side code that stays.
4. **Fix each cause where it arises.** No gate on process counts is needed.
5. **Skip** the old status log, its reducer and the retired upgrade code.

## 4. A persistent execution service

### Standing

The Architect's direction is a persistent operational execution service. Its reasons are separate responsibilities, custody of artefacts, published contracts, HTTP access for outside consumers, shared context between performers, and later orchestration. Performance is an extra benefit, not the test for admission. The measurements here cannot confirm or refute those reasons.

### What the measurements say about each cost

| Cost | Evidence | What removes it |
|---|---|---|
| Cold start-up | 1.60 s for `agent tasks status`, 0.78 s in the trial | Cleaner dependencies; a thin client goes further |
| Repeated work within one operation | About 308 worktree listings, 19 history reads | Fixing the operation. A service would inherit it |
| Context rebuilt across operations | At most the 0.26 s of a warm `status` call on the small project | State held safely between calls. The share that could be reused was not measured |
| Service communication | Under 2% of the journey; a few milliseconds per history read, without the launcher's own git call | Not a concern on one machine |
| Test setup | Git takes 56 to 79% of three expensive test files; setup and product were not separated | Unknown until separated |
| Mechanisms being retired | `spec_kitty_events`: 0.2 to 0.35 s per command | The cutover already under way |

### Would a thin client with a warm service help?

**Plausibly yes, by a moderate amount.** This is arithmetic, not a measurement:

| `agent tasks status` | Time |
|---|---|
| Today | 1.60 s |
| Cleaned-up CLI, from the trial | 0.78 s |
| Thin Python client with a warm service | about 0.45 s |

The last figure adds 0.18 s for Python with Typer, Rich, YAML, Pydantic and httpx to 0.26 s for the warm command.

- **One Mission:** the 15-command journey took 31 s. Saving about 1.1 s per command gives roughly 17 s. Whether that matters depends on how many commands a real Mission runs, which was not counted.
- **Repeated queries and viewers gain most.** They avoid start-up on every request.
- **Concurrent consumers were not measured.** Each cold command uses about a second of processor time, so several agents on one machine should benefit. That is a hypothesis.

Dependency clean-up, a thin client and a persistent service are therefore complementary. The clean-up gives the larger part of the start-up gain, and the thin client cannot exist without it.

### Corrections to the first version

- **"Performance weakens the argument" was too strong.** The measurements show that performance is not a sufficient reason. They do not count against the service.
- **The sequence is withdrawn:** first inside Core, then a CLI verb, then HTTP. The objection to it is sound, and this investigation supports it: importing `specify_cli.status` pulls in the consolidation code. A new capability placed inside Core would sit in the same tangle.

### Recommendation for the first increment

1. **Set the boundary first.** Start with listing and reading an undertaking's artefacts, read-only, behind a published contract.
2. **Let the implementation import nothing from Core's CLI package.** The CLI and spec-kitty-events#455 then use the same contract.
3. **Leave the language, repository and process layout to the Wayfinder design work.** Nothing measured here decides them.

### Contrary evidence and risks that remain

- **Wayfinder does not yet record this direction.** At its state of 29 December, the candidate design calls each part "a responsibility, not a service, a process or a repository". Its research recommends a CLI verb with `--json` first, and a service behind the CLI only when hosted and shared. The composition of the first slice is still listed as open. Recording the new disposition there would prevent the next reader from following the older advice.
- **Stale answers.** Agents edit files and move branches directly. A resident process must detect that or read again for each request.
- **Operating cost.** Start, stop and version mismatch between client and service, plus one more process per project. The two Events services already stay running after a command.

## Smallest useful experiments

| Question | Experiment | Decides |
|---|---|---|
| Is there still a queue? | Median wait on the next busy weekday | Whether section 1 goes beyond drafts |
| Does Catlena beat GitHub? | The consolidation module once, with 4 and 8 workers | Whether section 2 is worth more than a script |
| Does CLI time matter? | Count commands and their time in one real Mission | The priority of section 3, and the practical gain of a thin client |
| What does test setup cost? | Separate git calls made by fixtures from those made by Core, in the same three test files | Whether faster Core code would speed up CI |

## Limits

- The discussion page could not be opened from this session, so its comments are not considered. The design article and its research were read in the Wayfinder clone, at its state of 29 December.
- The CLI figures come from one machine and one small Mission, plus one large repository. The profiler adds some overhead.
- The branch measured for #8716 may still change before it lands.
- The 29 December load predates the fixes.
