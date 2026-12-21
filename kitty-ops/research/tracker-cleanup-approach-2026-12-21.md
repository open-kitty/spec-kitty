# Issue-tracker clean-up: the approach used on Core, 21 Dec 2026

The Core tracker (open-kitty/spec-kitty) was taken in one day from release-numbered milestones and partly triaged issues to a fully triaged tracker. Every open issue now has a native type, a priority and one functional milestone. This file records how that was done, so that it can be repeated on other trackers and turned into an `internal` pack procedure.

Seven governed Ops were run with `spec-kitty dispatch`, profile `planner-priti`: `01MACX3X`, `01MACZAZ`, `01MAD0F9`, `01MAD0GK`, `01MAD180`, `01MAD3F1` and `01MAD4619` for the tracker work, plus `01MAD3JP` for the guide PR and `01MAD4YE` for the M12 disposition. The records are on the `ops/triage-labels-2026-12-21` branch under `kitty-ops/`.

## Outcome in numbers

| Measure | Value |
|---|---|
| Open issues at the start | 748 |
| Open issues assessed | every one (some twice) |
| Closed as delivered, superseded, duplicate or moved | 25 closed directly; 61 set to close through the superseding PR (#8393) |
| Transferred to their right home | 2 (recreated: open-packs#462, wayfinder#130) |
| New issues filed | 2: #8398 (a nightly CI red that nobody had tracked) and open-packs#463 |
| Escalated to P0 by the Operator | 12 (including the newly filed #8398) |
| Raised to P1 | 16 |
| Milestones closed | 7 (all release-numbered or non-delivery ones) |
| Functional milestones created | 13 (M1–M13) |
| Labels changed | 10 definitions changed (renames, deletions, new `home:*`), agreed across three repositories |

## The approach, step by step

### 0. Set up the governance and the baselines

- Open a governed Op for each unit of work with `spec-kitty dispatch … --profile planner-priti`, and close it with `profile-invocation complete`. RC9 accepted every dispatch; an ambiguous route only needed `--profile`.
- Read the repository's tracker guide and charter. Fetch the architectural direction once, as a brief written by a subagent (here, Wayfinder's Keystone D1–D9, the 21 Dec handover, Saving Grace and Crossroads), and hand every triager that same brief.
- Set the code baselines: canonical `main`, plus the branch of any large open removal PR (here, Saving Grace #8393). An issue whose surface that PR removes is "superseded once #N lands", not "still live".
- Attach every repository the pass writes to, with push access, up front. GraphQL is unavailable to agent sessions, so use REST for everything.

### 1. Align the labels before triaging

1. Take an inventory of each repository's labels, with open and total usage counts, from a local dump of all issues. The search API needs `is:issue`, and is slow for counting.
2. Check which labels machinery reads (`grep` over `.github/`, `scripts/` and `src/`), so that no rename breaks CI. Here, `priority:P0`, `from:ci` and `pr:*` are read by code.
3. Converge one taxonomy across sibling repositories through the dispatcher, recommending one answer per conflict (`domain:` vs `area:`, how to mark deferral, the triage sub-states).
4. Show the Operator the exact list of definition changes, and apply them only on confirmation. Re-home the issues that carry a retired label before renaming or deleting it. A label rename keeps every issue's labelling.

### 2. Triage in batches, with a squad that only reads

- Fix the work list yourself (a scope query against a local dump), partition it, and dispatch planner subagents in parallel. Each subagent loads the profile canonically and discloses what it loaded.
- **Small batches** (fewer than about 25 issues): 3 to 6 issues per subagent, each returning a structured report per issue.
- **Large batches** (hundreds of issues): 30 to 70 issues per subagent. Each writes one TSV row per issue (number | verdict | urgency | milestone | action | evidence | note) and returns only a summary. This keeps the orchestrator's context small.
- Each subagent gives one verdict per issue: RELEVANT, DELIVERED, SUPERSEDED, SUPERSEDED-ON-<PR>, DUPLICATE-of-#N, STALE-needs-repro or WRONG-HOME-<repo>.
  - "Delivered" needs positive evidence on a ref.
  - "Superseded" needs proof that the surface is gone.
  - When unclear, keep the issue open; never close on a guess.
- Subagents never write. **The orchestrator applies every write**, after re-reading each issue's state.
- Issues already assessed in an earlier pass are only re-homed, reusing that assessment, not assessed again.

### 3. Put the Operator's decisions in batched confirmation rounds

- Labels, types, priorities (never P0) and short triage comments are applied directly.
- These are put to the Operator via `AskUserQuestion`, four questions per round, each self-contained (what the issue is, the evidence, the options): closing issues, transfers, body edits ("Scope narrowed" / "Reopen when" notes, added at the top while keeping the original text), P0 escalations, parent links, milestone moves, and edits to another session's PR.
- The squad flags P0 candidates using the guide's test (irreversibility × silence × false success). Only the Operator escalates. Each escalated P0 gets a comment naming the `p0_repro` PR it needs.
- Rulings are recorded on the issues they decide, and `triage:needs-decision` / `status:triage` come off once a ruling is applied.

### 4. Move to functional milestones

- Model them on the Charter tracker: each milestone is defined by "Done when …" (a capability or outcome), and every open issue has exactly one.
- Release timing lives in GitHub Projects or the docsite's planning pages, not in milestones.
- Sequence (each step approved by the Operator):
  1. Propose the set, with a draft placement of every issue (a label heuristic is fine for the proposal).
  2. Create the milestones. Rename existing ones where a rename keeps their issues.
  3. Clean out every old milestone with a squad pass that assesses each issue and homes it.
  4. Home the issues that have no milestone the same way.
  5. Close the emptied milestones.
- Issues superseded by an open PR go to that PR's milestone, and the PR's body gets `closes #N` lines (with confirmation, re-reading the body before every edit, because its owner edits it too).
- Revise a milestone's definition when the Operator rules (here, M12), and post a note on each of its issues so the reinterpretation is visible where people read.

### 5. Finish

- Fill the remaining gaps: issues without a native type or a priority, and new issues filed during the pass.
- Update the tracker guide (a docs PR, draft, gates run: here #8404) and the triage skill or plugin. File the pack-procedure update in the repository that owns it (here open-packs#463).
- Record everything on an ops branch: per-issue TSVs, the label and milestone proposals, the report sections and the timing notes. Push it, so it survives the container.
- Report to the dispatcher after every pass.

## What worked

- **Read-only squads with central writes.** No conflicting edits, one place to re-check state, and every Operator confirmation applied exactly as worded.
- **TSV outputs from subagents.** 495 issues were assessed in about 4 minutes of wall time by 8 agents, and aggregation was a script.
- **A second baseline for the open removal PR.** It prevented false "still live" verdicts and early closes. #8393's body closed 61 issues instead of 61 manual follow-ups.
- **Health findings beyond the scope.** Checking CI state while assessing CI issues found that the nightly had been red for five days with nothing tracking it (#8398).
- **Batched, self-contained questions.** The Operator could rule on 4 decisions at once without opening an issue.

## Pitfalls and guards

- **GraphQL is unavailable.** Use REST for types, labels, milestones, sub-issues and `blocked_by`. Native issue transfer is GraphQL-only, so recreate the issue (with a "Moved from" header, the full body and a summary of its comments) and close the original as `not_planned` with a forward link.
- **Content-creation rate limits** (about 500 per hour). Comment only where a comment adds information (closes, narrowings, P0s, rulings), and pace at about 1 per second. A plain milestone move already shows in the issue's timeline.
- **Cross-session messages arrive late.** A dispatcher "hold" arrived 13 minutes after the change it asked to hold had been confirmed and applied. Record the timing honestly and keep changes reversible (renames over deletes).
- **Shared PR bodies.** Re-read before every edit, and keep the owner's changes.
- **gh pitfalls.** `gh api …/parent` prints its 404 body on stdout, so test for a number, not for empty output. The search API needs `is:issue`. This environment appends a "Generated by Claude Code" footer to every body it writes, including milestone descriptions.
- **Op records.** `dispatch` writes the record into the current checkout. Complete each Op on the branch where its record should land.
- **Stale skill text.** The triage skill and the pack procedure still described release milestones and the `epic` label. Update the doctrine at the end of the pass, not mid-pass.

## Proposal for an `internal` pack procedure

The proposed name is `tracker-cleanup-pass`, complementing `issue-triage-pass` (one batch) and `tracker-organisation-workflow` (structure). Its steps:

1. **Orient.** Open the Op, read the tracker guide, get the direction brief, set the baselines (main plus any large open removal PR), and attach the repositories.
2. **Align labels.** Inventory them with usage counts, find the labels code reads, converge the taxonomy across sibling trackers, and apply after confirmation.
3. **Define functional milestones.** Each has a "Done when"; propose a draft placement; create them after approval.
4. **Squad pass per milestone**, then over the issues with no milestone: the squad is read-only and writes TSVs; the orchestrator aggregates.
5. **Confirmation rounds:** closes, transfers, body edits, P0s, parents and moves, four questions at a time.
6. **Apply centrally**, re-checking state, pacing comments and recording rulings on the issues.
7. **Close the emptied milestones.** Fill the type and priority gaps, and triage any issues filed during the pass.
8. **Update the tracker guide, the triage skill and the pack doctrine.** Record everything on the ops branch and report.

Decision points for the Operator belong in the procedure, not in the orchestrator's judgement: label definition changes, milestone definitions, closes, transfers, body edits, P0 escalations, and edits to another session's PR.

**Deferred, a follow-up from this pass:** a decision-queue pass over the `triage:needs-decision` issues (35 on Core) after #8393 lands. For each issue, state the decision in one line, give the options, mark any that earlier rulings have already answered, and recommend one; the Operator answers in batches of four. This could be its own procedure step or a sibling procedure.
