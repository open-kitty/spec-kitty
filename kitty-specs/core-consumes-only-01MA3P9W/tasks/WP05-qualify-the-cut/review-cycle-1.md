---
affected_files: []
cycle_number: 1
mission_slug: core-consumes-only-01MA3P9W
reproduction_command:
reviewed_at: '2026-12-20T13:42:45Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP05
---

# WP05 review feedback (reviewer-renata, cycle 1)

Mission core-consumes-only-01MA3P9W, lane `kitty/mission-core-consumes-only-01MA3P9W-lane-a`,
reviewed range d4fc3a86..059b20c339 (WP05 window open SHA .. for_review stamp), base 09c76ee62f.

Verdict: **changes requested**. Two defects block approval; the rest are low-severity notes.

## Blocking

### 1. Nine gating acceptance scenarios still drive removed commands (HIGH)

`tests/scenarios/charter/charter.feature` was retired (FR-001), but three sibling features in the
same directory gate the nightly and drive the same removed commands through their Background:

- `tests/scenarios/charter/governance-in-force/governance-in-force.feature` (3 gating scenarios)
- `tests/scenarios/charter/refuses-unsound-governance/refuses-unsound-governance.feature` (3 gating)
- `tests/scenarios/charter/share-governance-safely/share-governance-safely.feature` (3 gating, 1 @wip)

Their steps (`acceptance-jvm/src/test/java/kitty/acceptance/steps/ArrangeSteps.java:199-212`)
run `charter interview --defaults`, `charter generate --from-interview` and `charter synthesize`;
`CharterSteps.java:121,126,142` run `charter list`, `charter list --all` and
`doctor charter-packs`. All five are in `tests/architectural/data/removed_commands.json`. None is
`@wip`/`@manual`, so `ci-nightly.yml`'s gating acceptance pass (`-Pacceptance.pass=gating`) goes red.
This is the same class-1 case as charter.feature (retired functionality, FR-001; the promises
belong to the Charter offering now). Retire them the same way (removed_tests.json records, the
promise ledgers in `tests/scenarios/charter/PROMISES.md`, the dead JVM step definitions) or get
an explicit coordinator hand-off; do not leave them gating. The five `charter-activation/*`
features are `@wip` (non-gating) but also start from `a charter has been generated from the
interview`; they need the same disposition or a recorded owner.

### 2. CI format gate is red (MEDIUM, trivial)

`uv run --frozen ruff format --check .` (what the always-on `ruff (lint + format)` job runs):
"3 files would be reformatted", all introduced by dc65a47ca4:

- `tests/architectural/_lifted_specify_cli_docs_readme_governance.py` (trailing blank lines)
- `tests/specify_cli/cli/commands/test_init_console_isolation_6224.py` (extra blank line, l.36)
- `tests/specify_cli/review/test_antipattern_checklist.py` (trailing blank lines)

## Non-blocking

3. (LOW) `edited` declarations in the golden install comparison (`tests/_support/install_diff.py`,
   85d5a821) excuse any bytes in the declared files; they do not pin the lane hash. A later,
   unintended edit of `project/.gitignore`, `project/AGENTS.md`, `project/.claude/CLAUDE.md` or the
   orchestrator-api reference glob passes the comparison. Consider recording the expected lane
   sha256 per edited file. The comparison is not vacuous otherwise: the golden stays the base
   capture and the negative controls in `test_declared_install_diffs.py` are real.
4. (LOW) No T023 run is recorded after 85d5a821: the only recorded T023 comparison (history note,
   05:52) reports 49 undeclared files per agent, escalated. Record the re-run counts (DoD: "T023 run
   recorded with counts").
5. (LOW) `spec-kitty agent action review WP05` refuses with FR-007/FR-008 diff-compliance blocks on
   8 files (`scripts/ci/bandit-baseline.json`, `scripts/dev/cloud-session-setup.sh`,
   `scripts/prepare-mutmut-env.sh`, `src/specify_cli/.contextive/{execution,orchestration}.yml`,
   `src/specify_cli/_completion_manifest.json`, `src/specify_cli/core/upstream_contract.json`,
   `uv.lock`). Each edit I read is justified (deleted-code baseline rows, T021/T048 scope, the
   `requests` drop), but `occurrence_map.yaml` needs exceptions so the canonical review entry works.
6. (LOW) `test_docs_cli_reference_parity::test_skill_docs_profile_subcommands_are_registered` is
   retired because its skill and command left Core. WP08 re-adds `agent profile show` (ruling (a));
   the T022(b) skills scan covers removed commands, so this is only a note for WP08.
7. (LOW) `absorption_ledger.RETIRED_BY` accepts any text after a leading `Operator ruling`, and a
   subject_retired row needs no `issue`. Acceptable; noted for strictness.
