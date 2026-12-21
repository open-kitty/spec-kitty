---
affected_files: []
cycle_number: 1
mission_slug: core-consumes-only-01MA3P9W
reproduction_command:
reviewed_at: '2026-12-21T07:45:05Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP10
---

# WP10 review feedback (reviewer-renata, cycle 1): changes requested

Range reviewed by hand: b4ea919503..008f19500a (8 commits). `agent action review` refused before claiming: the bulk-edit diff-compliance gate BLOCKs 4 deleted files of 008f19500a as unclassified (FR-008): `missions/documentation/templates/generators/{jsdoc.json.template,sphinx-conf.py.template}` and `missions/research/templates/research/{evidence-log.csv,source-register.csv}`. Add an occurrence_map.yaml exception for them (or have the coordinator do it) so the next review can run through the tool.

## Blocking

### 1. HIGH: the FR-009 stop does not see an unlanded default (topic-branch) Mission

`in_flight.find_in_flight_missions` lists Missions through `list_missions_for_selection(repo_root)`. The module docstring accepts that "a Mission that lives only on a branch no checkout holds is not seen". That gap covers the usual rc-era case. Since rc5, `agent mission create` without `--topology` creates a topic branch `kitty/mission-<slug>-<mid8>`, and that branch holds the Mission's meta.json and status. `upgrade` refuses to run on a Mission branch (UPGRADE_ON_MISSION_BRANCH), so the operator has to run it from `main`, where that Mission does not exist yet.

Reproduction, with a real 4.0.0rc9 CLI, an isolated HOME and the lane build:
1. `init --ai claude,codex`
2. `agent mission create demo-salvage --mission-type software-dev`, which created `kitty/mission-demo-salvage-01MABRRT` with topology single_branch and topology_source default.
3. Commit the spec on that branch, then `git checkout main`.
4. Lane `upgrade --yes --json` gives exit 0, `"in_flight_missions": []` and `status: success`, and the project is moved to 4.0.0.

It behaves the same when a `git worktree` holds the topic branch. Afterwards, `mission-type record` from `main` refuses MISSION_NOT_FOUND ("no meta.json at kitty-specs/<slug>"). It succeeds only from the topic branch. The work can therefore still be recovered, but the upgrade-time guarantee ("name the in-flight Missions and change nothing until I choose", US5, "never stranded silently") fails for the common case without saying so.

Every test in `tests/specify_cli/upgrade/test_in_flight.py` puts its Missions in `kitty-specs/` on `main`.

Fix: find Missions on unlanded Mission branches as well, for example by enumerating `refs/heads/kitty/mission-*` and reading `meta.json`, the landing marker, `mission-type/` and the status log at each branch tip through git. Status reads must still go through the existing status read door. If a branch cannot be read, treat the Mission as in flight. Add an rc9-shaped test (topic branch, upgrade run from `main`), together with a finished-Mission control on such a branch. If the scope limit is meant to stay, it needs an Operator ruling, because it narrows FR-009.

### 2. MEDIUM: profile-copy removal is not limited to profile locations (FR-006 "never removes ... incumbent governance paths"; charter, User Customization Preservation)

`_profile_copies` accepts every `output_path` that `.kittify/agent_profiles_manifest.json` records. The manifest is a tracked file in consumer projects. The only filters are project-relative, no `..` and no backslash. The migration therefore deletes any project file the manifest names with a matching sha256. A direct `apply()` showed this:
- `.kittify/charter/charter.md` was removed: "Removed .kittify/charter/charter.md (agent profile ...)";
- `README.md` at the project root was removed.

After removal, `agent_ignore_entries` still lists the recorded path as ignored. A manifest that Spec Kitty wrote never names such paths. The module docstring, however, promises that the incumbent paths and user files are never touched, and only the manifest stands behind that promise.

Fix: accept a profile candidate only in an agent profile location (`<agent root>/agents/<name>.md|.toml`, from the agent directory table rather than hardcoded), and never under `.kittify/`. Add a test where a manifest records a governance path and a user file, and both stay byte-identical. Use the existing proven-profile case as the positive control.

### 3. MEDIUM: dropping the command-skill record removes the proof for every other clone

`_drop_command_records` deletes the charter skill's entry from `.kittify/command-skills-manifest.json`, which is tracked (it is committed in the upgrade commit). In every other clone, the unchanged `spec-kitty-charter` copy is then recorded by nothing, so it is kept with a warning for good. The docstring states this. Two things make it worth fixing:
- It contradicts "Remove proven" for teams.
- It is inconsistent with the profile surface in the same migration, which keeps its records for exactly this reason.

The rc8 hyphen-name migration addressed the same problem (an unrecorded exact legacy rendering is still recognised).

Fix, either of:
- keep the record, as for profiles;
- recognise the known rc-era renderings, as the rc8 migration does.

Add a two-clone test.

## Non-blocking (LOW)

4. `runtime_bridge._declares_wp_iteration(feature_dir)` still reads the definition from `feature_dir`, the status surface. It is only a fallback when no run is threaded, but the `recorded_definition` docstring says it is "the one place". Route this call through it too, or soften the docstring.
5. `mission_type_record` writes `recorded_after_creation: 'true'`, a string, while data-model.md defines a bool. The reader turns every value into a string, so either is harmless, but match the data model or record why it differs.
6. The reason text for the retired frozen-template entries in `removed_tests.json` says "the wheel and init never shipped or installed them as delivered files". The third entry, and the retired `test_wheel_ships_the_frozen_migration_template_sources`, show that the wheel did ship them. Correct the wording.
7. When `mission-type record` is run from `main` for a Mission on a topic branch, it gives a bare MISSION_NOT_FOUND. Name the remedy: check out the Mission branch.

## Checked and fine

- Version: `pyproject.toml` and `uv.lock` are both at 4.0.0, and the companion is untouched.
- Declared install-diff pins: only 45a1234c88 touches the renderer inputs (the version), and `test_declared_install_diffs` passes.
- The `--answer` removal and the order-manifest entry are fine.
- The migration is `clone_local_effect = True` and idempotent: the second `detect()` is False. It needs no `requires_git_repository`, because it does not resolve the repo root.
- Symlinked copies and symlinked parent folders are kept with a warning.
- Absolute paths and `..` entries are skipped.
- An unreadable manifest proves nothing, and the run still succeeds with a warning.
- The `.gitignore` handling works on a real rc9 project after `upgrade`:
  - an edited profile copy and a user profile are kept;
  - the edited copy stays ignored, and `git status` is clean;
  - the codex charter skill is removed.
- The `--in-flight` options behave as specified:
  - `wait` exits 0, `salvage` proceeds, and a stop with no choice exits 1;
  - a dry run only names the Missions, and JSON carries the code;
  - an unknown choice exits 2;
  - no other runner caller crosses into 4.0.0.
- `mission-type record` refuses before writing anything (already recorded, step not declared, id mismatch) and never replaces an existing record.
- The salvage fix c69a10c94e has one reader for `next` and writes no coordination copy.
- The notice:
  - lists only paths that exist, plus `.kittify/doctrine/`;
  - carries the class-1 caveat;
  - leaves `.kittify/overrides/workflows` out (still read);
  - changes nothing, and a second run lists the same paths again.
- #4893: the migration and `upgrade` write no `.kittify/config.yaml`; the rc9 upgrade commit touched only the command-skills manifest and `metadata.yaml`.
- The frozen trees have no readers in `src`.
- ruff, format, C901 and mypy are clean.
- There are no new suppressions, skips or xfails, and no `docs/adr` edits.
