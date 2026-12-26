# Execution friction trace: S1b-α (Mission authored-states-and-asset-guards-01MAPJKZ)

The Operator asked for this through the Root Dispatcher on 25 Dec 2026, about 22:34 UTC. It records how the Open Kitty ecosystem worked in practice while this Mission ran. It adds no gate, scope or obligation.

## Toolchain (read from the tools, 25 Dec 2026)

- **Instrument:** `spec-kitty-cli version 4.0.0rc9` at `/usr/local/bin/spec-kitty`. This is the released instrument (pip-system install), not the repository's `.venv`. The product under test is each lane worktree's own `.venv` (`uv sync --frozen --all-extras`, then `.venv/bin/python -m pytest`).
- **Governance:**
  - `spec-kitty charter context --action implement --json` on the rc9 instrument answers `mode: compact` from the local `.kittify/charter/` (template set `software-dev-default`, paradigms list). The 4.0 product under test reads no local charter. The instrument and the product disagree about governance, by design of the rc9 release.
  - The charter text agents follow is `.kittify/charter/charter.md`, read directly.
  - No Charter provider is established (no `.kittify/charter/charter-service.json`).
- **Profiles used:** `python-pedro` (implementer), `reviewer-renata` (reviewer), `scribe-sally` (WP14 implementer). Review independence is established by profile, since the agent tool (`claude`) is the same.
- **Skills and slash commands:**
  - `/spec-kitty.specify`, `/spec-kitty.plan`, `/spec-kitty.tasks`, `/spec-kitty.analyze`;
  - `spec-kitty-implement-review`;
  - `spec-kitty agent decision open/resolve/verify`, `agent issue-verdict`, `agent mission record-analysis`, `finalize-tasks`, `map-requirements`, `move-task`, `mark-status`, `add-history`, `safe-commit`.
- **Other tools:** uv 0.11.32, GNU Make 4.3 (`make test-fast`), gh 2.89.0 (`gh api` only), Python 3.13.18 on the host (lanes use their own `.venv`), the Claude Code Agent tool for implementer and reviewer sub-agents, and cross-session `send_message` to the Root Dispatcher, Events, #402, Wayfinder, the Curator and the Lab.
- **CI:** not yet exercised by this Mission. No PR yet.

## So far (recollection, not a live trace)

Reconstructed from this session's records, before the trace began.

| When / where | Tried | What got in the way | Cost | Done about it |
|---|---|---|---|---|
| Plan | Run `setup-plan` and the template flow | Nothing. The branch contract and scaffold were clear. | — | — |
| Plan research | Four-lens research squad, one lens opposed | Worked well. The opposed lens found the trust contradiction with the Architect's ruling, the WP-creation gap and the fixture pin, each verified first-hand. | about 5 min wall | Four Operator rulings through AskUserQuestion |
| Plan to tasks | Many cross-session rulings arriving while planning (services only for reads, persistence, Mission ID, #402, #411, #418) | The plan changed about 10 times in one evening. Each planning edit makes the analysis report stale, so it must be re-recorded before the next claim. | about 10 re-records, 1–2 min each | Re-recorded an unchanged report each time. The staleness rule fires on any planning edit, however small. |
| Tasks | `finalize-tasks --validate-only` | It refused an unknown frontmatter key (`external_gate`) with a raw pydantic error. | 2 retries | Removed the key and put the gate in the prompt body |
| Tasks | `finalize-tasks` | It settled the topology to `lanes_with_coord` and moved the Mission branch into a coord worktree. Expected, but it silently switched the repository root checkout to the target branch. | small confusion | Worked from the coord worktree |
| Implement | Claim WP02/03/14 in one shell loop | Each claim takes 1–3 minutes, so the loop overran the 120 s tool timeout and went to the background. | about 5 min | Wait, then dispatch |
| WP03 | `spec-kitty service vendor` for the Charter rc.11 pin | `SERVICE_ATTESTATION_FAILED`: `gh attestation verify` needs GitHub API access to spec-kitty-charter. This session's attempt to attach that repository was denied by the permission classifier. | WP03 stuck in progress | Moved T015 to WP05. A human must grant access, or run it elsewhere. |
| WP14 review | Reviewer approves | `move-task --to approved` refused because the Mission-wide issue matrix had 8, then 20, rows with verdict `unknown`, all issues cited in planning text, mostly in other repositories. A governance-text WP was blocked by unrelated rows. | 2 rounds, about 10 min | Recorded 20 verdicts (`not-applicable` for other repositories, `deferred-with-followup` for epics) |
| WP14 review | Approve with `--agent claude` | `REVIEW_NOT_INDEPENDENT`: the same tool as the implementer. It needs `--profile reviewer-renata` on the verdict command too; the skill text doesn't say so. | 1 retry | Passed `--profile` |
| WP14 review | Read the review prompt's diff | The review prompt's pathspec excludes `.kittify/*`, so the WP's main file (the charter) was missing from the diff. | the reviewer caught it with `git show` | Worth an issue |
| Issue verdicts | Record 12 verdicts in one loop | `issue-verdict` hit a 10 s lock timeout while a background `move-task` held the status lock. | 1 retry | Retried the one that failed |
| Reviews | Implement, review, rework loop | Worked well. Real defects were caught: WP02's malformed-output exception and the AGENTS.md present-tense claim. Rework cycles were short. | 1 cycle each on WP02 and WP14 | — |

## Live trace (from 22:34 UTC, 25 Dec 2026)

| When / where | Tried | What got in the way | Cost | Done about it |
|---|---|---|---|---|
| 22:40 WP04 review | The reviewer rejects cycle 1 | The implementer deleted a fixture that another WP's merged test file imported. Its recorded runs never included that file, so the tests were silently dropped by an ImportError at collection. Nothing in the implement flow caught a test file of another WP failing to collect. | 1 review cycle | Re-dispatched with the file named explicitly. A "collect every test file the lane touches or merges" step would catch this. |
| 22:40 WP04 review | The reviewer checks `move-task --json` | A leading `[CODE]` in an error message was parsed into the JSON `code`, changing the contract for unrelated refusals. Codes are encoded in message text rather than as structured fields. | 1 review cycle | Additive `codes` field requested |
| 22:45 Coordination | Answer #402, #418, the Curator, Wayfinder and the Dispatcher while implementing | Worked well. Cross-session messages were precise and answered quickly. But about 15 inbound coordination messages in 2 hours each needed a planning edit and an analysis re-record. | about 30 min overall | Batched where possible |
| 23:45 Planning edit | Edit a WP prompt with a Python heredoc that interpolated a shell variable | An unquoted heredoc ran the backticked command names in the text as shell commands, which silently mangled the prompt. | 1 fix commit | Use quoted heredocs; my mistake, not the tool's. |
| 23:46 WP11 approval | Reviewer approves | The issue-matrix gate refused again: 3 new rows (#421, #74, #6164) came from a planning edit made during review. Every planning edit that cites an issue can block an unrelated WP's approval. | 1 retry | Recorded the verdicts, re-ran the approval |
| 23:50 Gates | Proceed past the ungated WPs | WP01 waits for the Open Packs 0.5.0 tag; WP05–WP10, WP12, WP13 and WP15 wait for the joint Events 13.0.0 release. Nothing more can run. | wait | Reported |
| 23:50 Overall | Implement and review WP02, WP03, WP04, WP11 and WP14 | Worked well. Every WP got an independent profile-separated review, and 4 real defects were caught: malformed-output exceptions, a dropped test file, a JSON contract break, a present-tense docs claim. Each fixed in one rework cycle. | about 3 h wall for 5 WPs | — |

- 2026-12-26 02:50 UTC: the scheduled gate check split the two external gates. Open Packs v0.5.0 (1db6950a43) holds, Events 13.0.0 does not. Only WP01 could start; WP05 onward stay parked. The "joint gate" in C-001 is really two gates with different release clocks, so a check-in has to report each one separately.
- 2026-12-26 09:00 UTC: two upstream releases widened the Mission mid-flight. (1) The released Open Packs v0.5.0 needed a field this Core refuses (`on_transition` on `approved -> done`), so WP01 stopped before any edit; WP04 had deliberately not accepted it, and WP11's notice had been conditional on it. Fix: a new WP16 records the actions, and WP01 depends on it. (2) Charter rc.12 (authority on edges, an activation authority source) was released after S1b-α was planned against rc.11. Fix: a new WP17, with the Charter service pin (T015) moved into it from WP05. Four Operator rulings, each recorded as a Decision Moment. A third message the same morning moved spec-kitty-events #429 into 13.0.0, so the authority record folded into WP05 instead of a separate WP18. Cost: one planning amendment, three re-recorded artifacts (spec, plan, analysis) and a finalize re-run; the approved WPs were not reopened.
