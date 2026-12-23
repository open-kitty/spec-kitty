# Operation Shattered Glass II, The Honest Witness: final debrief

23 December 2026. Session lead's account. Numbers are tagged [mine] (run or read by the session
lead) or [delegated] (from a task's report, not repeated by the lead). Rulings cited as the
Operator's reached this session through the dispatcher unless marked [direct].

## 1. What was asked

Three questions about Spec Kitty Core's assurance, kept apart: is it truthful (verification
integrity), is it needed (assurance necessity), what does it cost (assurance economics); and the
Golden Calf lens on conformance obligations shared with spec-kitty-events.

## 2. The short answer

- **Truthful?** Not everywhere. Six places were found where a green did not mean what a reader
  takes it to mean (section 4.1). Five are fixed or retired; one is structural and only recorded
  (a required gate that is green on an empty selection).
- **Needed?** Some of it was not. Several gates and tests were retired because they guarded a shape,
  compensated for something that could be removed, or could not fail. Seventeen consolidation
  tests were retired, most because another test holds the same outcome. Two retirements in this
  operation dropped a guarantee nobody had listed, and the lander's review caught both.
- **Cost?** On main, more than half of the module-test runs are cancelled by the next push, and
  "main is green" describes a tip several merges and hours back. The nightly full run, the designed
  backstop, has been red for most of its life.
- **The witness.** My own evidence failed in the same ways as the system's: a result tied to a base
  that had moved, an inference reported as a measurement, a confirmation mistaken for a search. Each
  is disclosed in section 6.

## 3. What changed

The ten pull requests below are landed by the Lab lander on the Operator's confirmation; none was
merged by this session. #8509 is the last: green on all checks and ready for the lander at the time of
writing (its nine predecessors are merged).

| Change | PR | What it establishes |
|---|---|---|
| Harness drops inherited `GIT_DIR` at start (#8469) | #8483 | A test run started by git in a linked worktree no longer writes to the enclosing repository |
| Clean-install job runs the real test; redundant workflow-shape gates retired (#8457) | #8487 | The required check fails on an error payload; one duplicate-tier detector kept |
| Environment file loaded at entry, not at import (#8197) | #8484 | Importing the package has no side effect; the import-purity gate and its budget test are gone |
| Out-of-matrix fixtures record a Mission Type | #8485 | 15 fixture-drift failures in uncollected files fixed |
| Refusal goldens: a rule replaces byte comparison (Golden Calf, ruling A) | #8489 | Core checks "is a refusal" and leaves refusal wording to the service |
| Children of a test run import the checkout under test (#7760) | #8492 | The #7760 false pass is closed for source |
| Whole-output golden retired; named assertions added (#8482) | #8498 | A golden that could not fail is gone. Lander folded a MAJOR: the command's own receipt was unchecked |
| Harness refuses another checkout's editable install (stage 1) | #8499 | Source provenance only. 66 checks and a hand-dispatched full run (33 shards) green before landing |
| Consolidation tests run the real machinery; 17 tests retired, 4 of the named 19 kept (#5749, #5344 rows) | #8505 | Done recording is seen by 41 tests, not 16. Lander restored a dropped #4933 guarantee and rewrote one test instead of retiring it |
| Correction: the `PYTHONPATH` export stays; nothing is retired (closes the staged plan) | #8509 | The export's stated reasons are the two measured ones; a dead script fallback is removed |

Tracker [mine, Operator approved tracker writes direct]: 5 issues closed as completed, 7 closed as
not planned (one epic, its 11 open children re-parented), 12 narrowed with a reasoned comment, a
root-cause comment on #8469, and a comment on #5749 recording a line no test reaches.

## 4. Findings

### 4.1 Verification integrity

1. **A required check was green on an error payload** (#8457). The clean-install step exited 0 on
   `MISSION_DEFINITION_NOT_FOUND` [mine, CI log]. Fixed by running the real test in the job.
2. **73 test files were collected by no CI lane**; 15 tests in them had drifted red [mine]. Made
   green (#8485). They were not assessed one by one for whether each guarantee is still wanted.
3. **A whole-output golden could not fail** on the difference it was written for (#8482): its SHA
   pattern required a digit [mine]. Retired.
4. **Mock helpers hid a real break** (#5749). The consolidation tests are real; the helpers were dead
   weight that blinded 25 tests to "done is never recorded" [mine: 95 passed both ways; 16 red with
   helpers, 41 without]. My morning framing ("the tests do not exercise what they name") was wrong.
5. **A test named a line it never reached** (#5749 G15). Recorded on the issue; whether the line is
   still needed is not established.
6. **A required gate is green on an empty selection** (#8204, not fixed). A change to
   `tests/conftest.py`, `tests/_support/`, `pytest.ini` or `pyproject.toml` selects zero of 18
   modules [mine]. On #8499 I observed `CI Modules gate` green with every shard skipped, and
   compensated by hand with one full dispatched run. The earlier harness PRs (#8483, #8492) fall
   under the same rule for their harness files; I did not re-read their runs.

### 4.2 Assurance necessity

- Five workflow-shape gates guarded the layout of CI files, not a behaviour. Retired as a set; one
  detector kept (#8487).
- An import-purity gate compensated for an import-time side effect. Removing the side effect removed
  the gate (#8484): challenge the obligation before repairing its enforcement.
- Refusal goldens bound Core to the service's wording: implementation equivalence presented as
  interoperability (#8489).
- The staged provenance plan ended with nothing retired in its second stage. The `PYTHONPATH`
  export, which I proposed to retire, still prevents a false pass in two arrangements [mine:
  13 passed without it, 11 failed / 2 passed with it, in both]. A planned retirement that
  measurement overturns is also a result.

### 4.3 Assurance economics (main, read-only from run history) [mine]

- 159 of the last 300 `CI Modules` runs on main (7 to 23 December) were cancelled by the next push.
  Median interval between pushes 17 minutes; median successful run 15 minutes, p90 46.
- In the last week every module a cancelled run had selected was later green on main, apart from
  the three newest tips: typically 3 to 12 merges and 3 to 9 hours later, at most about 20 hours.
  That is an outcome of traffic, not of design: each run tests only its own push's diff.
- About half of that week's module job-time sat in runs that were cancelled (upper bound; a
  cancelled job's interval can include queue time).
- The nightly full run failed 107 of 129 runs since 9 September and every scheduled run from 17 to
  23 December.
- Not established: whether any regression reached main through a cancelled run.

### 4.4 Schrödinger's Checkout (execution provenance)

Three things that had been treated as one:

1. **Source provenance**: which checkout's source runs. Children: #8492's export. At start: #8499's
   refusal of another checkout's editable install.
2. **Installed composition**: dependencies, metadata and entry points in step with the lock. Checked
   by nothing. Specimens: the root environment held the Charter client at rc7 against a lock of rc8
   with the fast tier green; a task meant to be read-only re-synced a package. By hand:
   `uv sync --frozen --all-extras --check`.
3. **Ownership of mutable resources**: the shared pytest temp root, the uv and service caches, and
   the Git state linked worktrees share. Specimens: #8469; incident 2 below.

An unreadable or non-editable install record is uncertainty. It is reported as such in pytest's
header, and neither refused nor called verified. Limit: `-q` hides the header.

The clone inventory (16 mechanisms, read-only) [delegated] found none that exists only to
compensate for interpreter ambiguity; that compensation lived in borrowed interpreters and
`PYTHONPATH` pins. A linked worktree isolates index and branch only, so destructive experiments
need a real clone, and even a real clone shares the temp root and caches unless told otherwise.

## 5. What the reviews found, and who found it

Describing the reviews as they were:

- **My verification of delegated work** repeated the delegate's own measurements in a separate
  clone with its own install. It found arithmetic and base errors. It did not find omissions,
  because it checked the table it was given.
- **The lander's adversarial review** of each finished PR, by a session that did not build the
  maps, found two dropped guarantees (#8498: the command's own receipt; #8505: #4933 for lane and
  coordination worktrees) and one wrong claim (#8489). Those were the reviews that changed outcomes.
- Neither is independent in the sense of a different organisation or method; both are Claude
  sessions on the same model family. The lander's had a different brief and no stake in the map.

## 6. Incidents and corrections in my own conduct

Full times and affected results: `incidents.md`.

1. I switched the root checkout's branch 20 times while tasks used its interpreter. Later "root
   venv" runs exercised another branch. Timing comparisons involving it were withdrawn; the material
   experiment was repeated under controlled conditions.
2. A task deleted the shared pytest temp root while another investigation ran. One run lost and
   excluded.
3. A prepared file vanished from the shared scratch directory. Cause not established.
4. #8499's "false pass" row was measured before #8492 merged. Corrected in the PR after I
   re-measured on the moved base.
5. A stale local `main` stood in for `origin/main` in that re-measurement. Caught by an ancestry
   check before use.
6. I pushed a merge to #8498 after the lander had taken it, acting on a PR event before reading the
   notification queue.
7. Two retirements I approved each dropped an unlisted guarantee (section 5).
8. I reported an inference as "measured by me": that merge-driver children ran on the released
   CLI's interpreter. The Operator ruled on it. A recorder in the child showed it false: the product
   already orders `PATH` for its merges; 480 recorded CLI children, none on the released CLI. The
   experiment I had cited gave the same result under both hypotheses.

Smaller corrections: a changelog entry in the wrong form (#8483, CI red, fixed); three "base-red"
failures that were unsynced service assets; "held only by the golden" partly wrong (#8489); Windows
first inferred, then measured by CI (#8499).

## 7. For Common Ground

- **Temporal Assurance Leakage.** A green that describes an earlier state: main's lag behind its
  tip; evidence tied to a base that moved; a branch name standing in for a commit.
- **False assurance.** A required check green on an error payload; a required gate green on an
  empty selection; a test green because the run failed earlier for another reason.
- **Assurance-Induced Friction.** Gates on the shape of CI files; a golden nobody could update
  truthfully.
- **Implementation equivalence masquerading as interoperability.** Byte-compared refusal wording
  across two components.
- **Schrödinger's Checkout.** A checkout whose executed source, installed composition and mutable
  resources are each unknown until looked at. Separate worktrees and sessions do not establish
  separate execution environments.
- **The witness is a checkout too.** `which` in the parent is not the child's environment. An
  experiment that gives the same result under both hypotheses is evidence for neither. "Measured"
  names the thing observed.
- **Retirement by twin.** A twin for a test's name is not a twin for the test. Before retiring one,
  list every outcome its assertions hold, per fixture shape, and break each. Re-running a table
  confirms the table.
- **A planted break must change the outcome**, not a message; and the control must be green.
- **Compensating mechanisms can be load-bearing after their first reason is gone.** The export's
  stated reason was removed by the refusal; two unstated ones remained. Measure before retiring.

## 8. Not done, and why

- The 73 formerly uncollected files were not assessed one by one for whether each guarantee is
  still wanted. Proportion: they pass, and nothing pointed at a specific harm.
- #8204 (empty selection satisfies the required gate) is recorded, not fixed. It is a routing
  design question with an owner and an open issue.
- No broad-versus-routed timing comparison was run. The run-history reading answered the question
  that mattered (how stale is "green").
- The one failed `CI Modules` run on main (`bdaea769`, 14 December) was not examined.
- Installed composition and shared mutable resources are named, not addressed, as instructed.
- #8470, #8447 and #8454 were left to Crossroads Undertaking II, as instructed.
- Three other mock helpers in `test_merge_lane_planning_data_loss.py` are untouched; #5749 named
  one helper only.

## 9. Housekeeping for the Operator

- Branch `issue-8457-clean-install-runs-the-twin` is superseded and has no PR: safe to delete.
- Research Op 01MAH0EY (branch `claude/honest-witness-research`) holds only its opening record. Its
  closing record and this debrief as evidence need a way to main, or the Op is closed without one.
  Question put to the dispatcher.
- Session container: the worktree for #5749 and my scratch clones are removed; the worktree for
  #8509 stays until it lands; the three read-only reference clones under `/home/user/open-kitty`
  are left. The root checkout is back on `main` at the current tip. Its environment was out of step
  with main's lock when I returned to it (`uv sync --check` exit 1) and I re-synced it.
