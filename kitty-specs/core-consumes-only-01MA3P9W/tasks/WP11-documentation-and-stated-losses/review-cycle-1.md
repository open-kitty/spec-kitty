---
affected_files: []
cycle_number: 1
mission_slug: core-consumes-only-01MA3P9W
reproduction_command:
reviewed_at: '2026-12-21T08:53:55Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP11
---

# WP11 review feedback (reviewer-renata, 2026-12-21)

Verdict: changes requested. What WP11 wrote is accurate against the lane code: the how-to, the
three new fragments, the two corrected fragments, AGENTS.md, README.md, packs/README.md,
sync-packs.md and the notice text. The gaps are live pages that still tell users or agents to run
removed commands, which the Reviewer Guidance ("every removed command named in docs is gone from
user-facing text") and the DoD ("consistent with the tree") cover. There is also a process blocker
in the review tool.

## Blocking

1. **`docs/migrations/upgrade-floor.md` (doc_status: active) sends upgraders to removed commands.**
   - Lines 66-67 list `spec-kitty charter status` as a command that "still works before you upgrade".
   - Line 75 cites `spec-kitty charter lint`.
   - Lines 99-112 ("After the two hops: check the charter's languages") tell the user to run
     `spec-kitty charter generate --force` and `spec-kitty charter interview`. None of these exist
     in 4.0.0.
   - This page sits on the 3.2.x to 4.0 upgrade path, the journey US3 covers.
   - Fix: drop or reword the `charter` commands, and either retire the "languages" section (Core no
     longer reads `charter.yaml`) or mark it as applying to releases before 4.0.0.
2. **`docs/architecture/retrospective-learning-loop.md` (doc_status: active, not touched) contradicts
   two stated losses.**
   - Its table at line 47 and lines 75 and 158-183 describe `agent retrospect synthesize`
     (`--apply`) as "the only path" from a retrospective to governance.
   - Line 44 gives `.kittify/config.yaml#retrospective` as the policy source. Both were removed
     (fragment `core-consumes-only.breaking.md` lines 3 and 11).
   - Fix: retire the page in place like the other 27, or correct it.
   - Also fix `docs/context/README.md:103`, whose index line still advertises
     `agent retrospect synthesize`.
3. **Agent and maintainer instructions still prescribe `make sync-packs` for core.** The Makefile
   target is gone.
   - `docs/development/how-to/run-a-multi-session-orchestration.md:152`: the agent briefing
     template says "core: make dev-setup, make sync-packs".
   - `docs/development/how-to/consumer-census.md:29`.
   - `docs/development/how-to/cloud-session-setup.md:121`.
   - `cloud-environment-setup.md` stays out of scope, as the coordinator decided. These three
     were not covered by that decision.

## Process (not an implementer defect, but it blocks the review tool)

4. `spec-kitty agent action review WP11` refuses with "Diff Compliance Violations":
   `src/specify_cli/.contextive/governance.yml` is classified `serialized_keys` / `do_not_change`
   (FR-007).
   - The Planning refresh tasked WP11 with that edit.
   - `occurrence_map.yaml` has exceptions for the sibling generated glossaries (`execution.yml`,
     `orchestration.yml`) but none for `governance.yml`.
   - Add a `manual_review` exception for it, with a reason like the siblings', so the review
     action can run.

## Non-blocking (fix while there, or leave with a note)

5. The changelog does not say that the `/spec-kitty.charter` slash command and the
   `spec-kitty-charter` command skill are no longer installed. `declared_diffs.json` lists them as
   "ended", and line 17 only implies it.
6. Stated losses missing from the changelog:
   - The retired calibration gate (round 8). It is internal, so an `.internal.md` line is enough.
   - `spec-kitty research` scaffolding only the templates the recorded definition supplies
     (round 7). The how-to has it; the changelog does not.
7. `docs/architecture/04_implementation_mapping/README.md`:
   - Loop B still names `packs/built-in/missions/mission-steps/software-dev/implement/prompt.md` as
     the connector.
   - Loop C opens with "User runs: spec-kitty charter interview / generate" with no note that the
     loop is historical.
8. The how-to's step-guard row pairs step ids and files in different orders. It reads as
   validate->release.md, but the code maps validate->audit-report.md, publish->release.md and
   audit->gap-analysis.md (`runtime_bridge_cores.py:804-808`). List the pairs explicitly.
9. The how-to's `MISSION_NOT_FOUND` row describes only the branch case. The code uses the same code
   for a Mission that does not exist at all (`mission_type_record.py:68-70`).
10. The regenerated `src/specify_cli/.contextive/execution.yml` and `docs/context/execution.md`
    "Pack skill" entry contradicts itself. It reads "A maintainer switches it on with
    `spec-kitty charter activate skill <id>`" and then says the command was removed. WP05's wording
    ("Core no longer carries the command that switched it on") was clearer; put it back in the
    source page.
11. Migration runbooks for older releases are still `doc_status: active` and name removed commands:
    `from-charter-2x.md`, `charter-pack-cutover.md` and `mission-type-flag-deprecation.md`. Add a
    one-line 4.0.0 banner, or mark them deprecated like the governance pages.
12. `incumbent_notice.GUIDE` is a path in this repository. A consumer project has no `docs/`, so a
    published URL would serve the notice's reader better. The path is not a regression; earlier
    versions used one too.
