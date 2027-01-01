---
title: CI performance and evidence boundaries
description: Explain how CI reuses immutable inputs without weakening test and coverage evidence.
doc_status: active
kind: Explanation
updated: '2027-01-01T00:00:00Z'
---

# CI performance and evidence boundaries

For maintainers changing the CI pipeline, a faster green is useful only when it still describes the tested revision. Measure time to required checks, aggregate active job time, and dispatch gaps separately. Parallel jobs overlap; their elapsed times cannot be added into a PR latency estimate.

## One owner for each check

CI Router owns Ruff lint/format (including import-boundary rules) and lock validation. Its stable `router gate` waits for both. CI Quality owns wheel construction and the stable `Clean install verification` check. Commit-subject output and advisory Markdown style run as steps rather than separate jobs; they are not represented as enforced commit-message validation.

The wheel optimization is deliberately conservative: only two kinds of change can omit construction and clean installation, documentation prose outside declared packaging inputs and files of another component (see below). Source, metadata, build hooks, pins, root readme/license, tests, CI configuration, uncertain diffs, merge-queue runs and manual runs still verify a real wheel. A push to `main` is judged like a pull request, by the paths changed since the last `main` commit whose CI Quality run was green (`scripts/ci/push_base.py --success-only`); with no such commit it builds. A red run is never the base: its changes stay in the diff, so a broken `main` does not read green after an unrelated push. The selector considers declared metadata/build paths and symlinked input targets. If packaging starts reading another documentation input, declare that input and extend its regression controls in the same change. The stable check still reports on a proven irrelevant change, and a paused PR still refuses.

## Checks follow component boundaries

This repository hosts more than one component. The custody service under `execution-service/` is a Gradle project (Java 25) that is built, tested and released on its own line; it is not part of the Python distribution. A change is verified by the component whose inputs it touches:

| Change | Runs | Does not run |
|---|---|---|
| Only `execution-service/**`, plainly named paths | `execution-service.yml` (Gradle build and tests, then Core's journeys against the jar just built); Ruff and the conflict-marker scan, which read every tracked file; docs lint | wheel build and clean install; `uv lock --check`; layer rules; agent skills; the terminology guard; the fast architectural gates; every module shard; the Windows suite |
| `execution-service/**` plus its changelog fragment | as above, plus the checks that read `docs/**` (terminology guard, fast architectural gates, the heavy battery gates whose declared scope covers the fragment, docs tests, docs site) | wheel build and clean install; `uv lock --check`; layer rules; agent skills; module shards; the Windows suite |
| Documentation prose only | Ruff, the conflict-marker scan, docs lint, the terminology guard, the fast architectural gates, the heavy battery gates whose declared scope covers the page, docs tests, docs site | wheel build and clean install; `uv lock --check`; layer rules; agent skills; module shards; Gradle; the Windows suite |
| Python source or tests | the router's selection, as before | Gradle, except as in the next row |
| Core's service clients (`src/specify_cli/services/**`), its service pins (`src/kernel/service_pin.py`), the modules that consume custody (`_coordination_doctor.py`, `spec_commit_cmd.py` and `agent/mission_setup_plan.py` in `src/specify_cli/cli/commands/`, `commit_router.py` and `custody_recorder.py` in `src/specify_cli/coordination/`) or a test file with `custody` in its name | the router's selection, plus `execution-service.yml`: Core's journeys run against a jar built from the commit. On a pull request the jar alone is built; on a push to `main` the full Gradle build runs | on a pull request, the custody service's own tests |

`scripts/ci/packaging_scope.py` is the one place that names another component (`OTHER_COMPONENT_ROOTS`). A tree counts only while `pyproject.toml` keeps it out of the source distribution and no other string in that file can reach it; otherwise it is treated as Python input. One fast architectural gate judges the name of every tracked path (`test_no_invalid_windows_filenames.py`), so a path with a character outside letters, digits and `._/+@ -` is not treated as another component's: the whole battery then runs. The script answers two questions, and every doubt answers yes: `build-required` (can the change alter the wheel?) and `checks-required` (can it alter any Python check?). The composite action `.github/actions/python-scope` runs it as the first step of a job.

A job that is scoped this way still starts and still reports its check: its work steps are skipped, the job is not. A required check therefore reports on every pull request, and the always-on front of CI Router keeps no `needs` edge. Three always-on jobs are deliberately not scoped: Ruff and the archive freeze read files of every component, and docs lint carries no conditional step by rule (`tests/ci/test_docs_lint_job.py`).

The Windows suite (`ci-windows.yml`) runs on a push to `main` under the same rule as on a pull request: when the changes touch a Windows-critical path. Besides its path filter, the job reads the `windows_ci` marker in the changed test files, so a marked test that no filter row lists still starts the suite. The base of a push is the last `main` commit whose Windows run was green. The filter is written by hand: a helper that a marked test uses and that no row names can change a result without starting the suite, on a pull request as on a push. Nothing nightly runs the `windows_ci` tests, so such a change shows at the next Windows-critical one.

**Journeys across the boundary.** A test that starts the real custody service carries the `custody_jar` marker, takes the jar from `SPEC_KITTY_CUSTODY_JAR` and lives in a file with `custody` in its name (the workflow starts on that name; the job refuses a marked file without it). Its home is the `core-journey` job of `execution-service.yml`, which uses the jar the `build` job made from the commit under test, so no released or pinned custody build is needed. It fetches the pinned Events services, because a journey that runs a whole Mission records its work there. The job fails when a marked test skips: the jar and Java 25 are present there, so a skip means the journey did not run. A module shard and the nightly matrix have no jar and skip the test, which is not evidence: no nightly job runs the journeys ([#8844](https://github.com/open-kitty/spec-kitty/issues/8844)). Locally: `execution-service/tools/install-local.sh`, or `./gradlew :custody-api:bootJar` and `SPEC_KITTY_CUSTODY_JAR=<jar> pytest -m custody_jar <file>`. The job starts on the paths in the table; a change to another command that consumes custody, to the lock or to shared test support does not start it. On a push to `main` the full Gradle build always runs, so a superseded run's service change is never left untested.

What this leaves to the nightly: the `architectural-backstop` job runs the battery whatever changed (all of it except the four files that have their own always-on jobs: terminology, layer rules, `pyproject` shape and the archive freeze). A battery gate that starts reading another component's files without declaring it is therefore still caught there, a day late. `tests/ci/test_ci_speed_hardening.py` fails when a fast gate declares a scope that reaches another component and has no answer for it.

## Cache candidates are not verdicts

Warmup consumes the caller's checkout. It uses the actual locked events version in PR mode, resolves the upstream release in full mode, syncs the environment and verifies the installed version. It caches dependency material and the managed interpreter rather than a virtual environment with external interpreter symlinks. Pack clones are restored before an editable build hook can fetch; placement still verifies pinned digests. Service extras and host-native assets use distinct cache identities.

Cache capacity is an operational concern, not permission to delete all entries. Review actual size, access and dependency-key behavior before changing quotas or retention. Actions cache scope remains part of the trust boundary: PR-produced bytes must not become executable privileged default-branch input.

## Shards are balanced by count

Shards are balanced by test count, not by measured time: `scripts/ci/shard_select.py` deals a module row's collected tests round-robin, and places the files of the architectural battery and the nightly `integration-next` shards by how many test functions each defines. The committed shard timings and their scheduled recapture were retired (operator ruling 2026-12-28). An untimed test is not an unexecuted test: every collected test still runs in exactly one shard, and imperfect balance costs minutes, never correctness.

Do not blindly add shards while dispatch gaps dominate. An additional consolidation shard can reduce computation but repeats setup and consumes another runner slot. Evaluate the complete gate and keep per-test mutable repositories isolated. Module shards do not gain unrestricted internal parallelism from this optimization.

## Failure and coverage truthfulness

Both PR and full-mode module jobs propagate pytest's actual status. Full-mode run-all behavior comes from disabling matrix fail-fast; report upload remains unconditional. A failed shard is never made successful to let its siblings finish.

Nightly Sonar selects coverage only for the checked-out source revision. Missing or unusable matching evidence is reported explicitly; another revision's report is not a fallback. Sonar remains informational rather than a new merge requirement. Dependency/tool caches never replace acceptance scenario execution or cache acceptance verdicts.

Superseded Windows PR runs can cancel one another, while mainline pushes never cancel each other. Existing module/router cancellation, pause-label semantics, historical git consumers and cross-package coverage breadth remain intact.

## Validate a performance change

Use equivalent runners and representative prose-only, charter, consolidation and broad-core changes. Record cold and warm results, selected node-ID unions, coverage/source identity, first-failure latency, job count and abandoned work. Keep mutation controls and actual-shell failure tests. Run focused tests and the bounded fast baseline locally; CI owns full heavy suites. Do not claim a percentage improvement from a structural estimate alone.
