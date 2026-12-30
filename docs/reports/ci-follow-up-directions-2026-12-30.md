---
title: Four follow-up directions, weighed against the CI evidence
description: Assessment of verification distribution, a local build server, CLI cost and a persistent execution service, 30 December 2026.
doc_status: active
kind: Explanation
updated: '2026-12-30T00:00:00Z'
---

# Four follow-up directions, weighed against the CI evidence

Assessment of 30 December 2026, for the Operator and the Kira Architect assistant. It builds on the [CI speed investigation](ci-speed-investigation-2026-12-29.md). Nothing was implemented.

## Conclusions

| Direction | Verdict |
|---|---|
| Verification distribution | Worth doing in one small step: full tests only when a pull request is ready. Hold the rest until a busy day has been measured |
| Local build server | A useful convenience, not a CI fix. Try it with one script |
| The CLI repeats expensive work | Confirmed, but the main cost is loading Python modules, not reading or parsing files |
| Persistent execution service | Performance does not justify it. The case has to rest on interoperability and custody |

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

### Verdict on the hypothesis

- **Right:** short-lived processes do repeat costly work.
- **Not supported:** file discovery, YAML, validation and context rebuilding are not the main cost. Module loading is.
- **Separate problem:** the repeated git and service calls happen within one command. A resident process would not remove them.

### Recommendations, with the cutover in mind

1. **Load modules only when a command needs them,** starting with `specify_cli.status`. Leave `spec_kitty_events` alone: it is about a fifth of import time, and the Python package is due to be deleted.
2. **Use one worktree listing per command,** cleared after a command changes worktrees.
3. **Read a Mission's history once per command.** This is new Events-side code that stays.
4. **Skip** the old status log, its reducer and the retired upgrade code.

## 4. A persistent execution service

### Do the measurements support it?

**They weaken the performance argument.**

- A resident process could save at most about 1.1 to 1.6 s per command. Loading fewer modules targets the same cost without a new process.
- A Python CLI that calls a service would still pay its own start-up. The gain only comes with a thin client, and that requires the module clean-up first.
- A service does not cure repeated calls. The 19 history reads already go to one.
- Fifteen commands cost about 31 s in a Mission whose agent work usually takes far longer. How many commands a real Mission runs was not measured.

**They support decomposition, not a process.** Asking for status loads the consolidation code. That is a boundary problem inside Core, and separating it is needed for fast start-up, for an API and for any later service.

**One point in favour of HTTP:** a viewer that opens documents interactively should not pay 1.5 s per click. This supports an HTTP adapter for that consumer.

### What Wayfinder already says

- The design is a candidate: "Each part is a responsibility, not a service, a process or a repository."
- Its research proposes a CLI verb with `--json` first, then an HTTP adapter over the same in-process code when the consumer integrates. It sees a gain from routing the CLI through a service only when that service is hosted and shared.
- The composition of the first slice is still open. Making the service the CLI's backend would go against the research's recommendation, so it needs a reason other than speed.

### Costs to weigh

Agents edit files and move branches directly, so a resident process must detect changes or serve stale answers. It also adds version mismatch between client and service, start and stop handling, and one more process per project. The two Events services already stay running after a command.

### Recommendation

1. Build the read-only slice, list and read by Mission identity, as one module inside Core with a clean import boundary.
2. Expose it as a CLI verb with `--json`; add the HTTP adapter when spec-kitty-events#455 integrates.
3. Make the CLI depend on a running service only when there is a shared host, or a write path that needs one owner for concurrent changes.

## Smallest useful experiments

| Question | Experiment | Decides |
|---|---|---|
| Is there still a queue? | Median wait on the next busy weekday | Whether section 1 goes beyond drafts |
| How far can start-up fall? | A trial limited to `agent tasks status` | Whether speed still argues for a service |
| Does Catlena beat GitHub? | The consolidation module once, with 4 and 8 workers | Whether section 2 is worth more than a script |
| Does CLI time matter? | Count commands and their time in one real Mission | The priority of section 3 |

## Limits

- The discussion page could not be opened from this session, so its comments are not considered. The design article and its research were read in the Wayfinder clone, at its state of 29 December.
- The CLI figures come from one machine and one small Mission, plus one large repository. The profiler adds some overhead.
- The branch measured for #8716 may still change before it lands.
- The 29 December load predates the fixes.
