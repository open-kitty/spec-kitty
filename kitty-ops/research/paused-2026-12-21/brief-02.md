### #8124 Upgrade on a single_branch Mission during planning
- **Status:** OPEN (Operator deferred it on 13 Dec to "before the next schema-bumping release". rc10 bumps no schema, so the deadline has not arrived.)
- **Decision:** Allow a writing `upgrade` on a `single_branch` Mission branch while no WP is claimed, or keep refusing it with the current recovery (upgrade on primary, then `git merge`).
- **Who decides:** Operator.
- **Options:** (a) Allow it during planning and add a real-CLI journey test. Trade-off: the upgrade commit reaches main with no WP review covering it. (b) Keep the refusal and recovery. Trade-off: one extra step for a case that is now rarer. (c) Close as won't-do and record the recovery in the upgrade guide.
- **Recommendation:** (b), closed as (c). Under R1, Core mints the topic branch without switching the human's checkout, so humans rarely stand on a planning-phase Mission branch. R4 also favours adding no new allowance path.
- **Evidence:** `src/specify_cli/upgrade/checkout_guard.py:149-192@e7ad884e`. `MAX_SUPPORTED_SCHEMA = 3` at `migration/schema_version.py:24`, unchanged by #8393. Operator ruling of 13 Dec.
- **If ruled:** remove `triage:needs-decision` and close, adding a doc note to the upgrade guide. If (a) is chosen instead, narrow the issue to "allow during planning + journey test".

### #8125 Detached-HEAD override for upgrade
- **Status:** OPEN (deferred past rc9 on 13 Dec, same schema-bump condition as #8124).
- **Decision:** Should a writing `upgrade` on a detached HEAD get a deliberate override, or are the refusal and its recovery step enough?
- **Who decides:** Operator.
- **Options:** (a) No override: keep `UPGRADE_ON_DETACHED_HEAD` and its recovery. Trade-off: CI on a detached commit must check out a branch first. (b) Add a flag such as `--allow-detached` that writes but skips the autocommit. Trade-off: a new bypass that needs its own safeguards. (c) Allow it only with `--dry-run` or `--plan-json`, which already write nothing.
- **Recommendation:** (a). A bare override flag is not evidence of authority (Crossroads S20). R4 rules out new mechanisms by default, and no concrete CI case has been reported.
- **Evidence:** `src/specify_cli/cli/commands/upgrade.py:1092@e7ad884e` (refusal) and `upgrade/autocommit.py:53,595-598` (detached autocommit skip). Ruling of 13 Dec.
- **If ruled:** remove the label and close as "refusal is sufficient". Reopen only on a reported CI need.

### #8179 ADR 2026-08-02-1 vs the cancelled wheels
- **Status:** OPEN, but the issue's options are stale after #8393. The kernel manifest, the wheel `exclude` entry, the doctrine-wheel path checks and `charter/offering/api.py` are all gone. Only the ADR's status remains.
- **Decision:** Mark ADR 2026-08-02-1 (still `status: Accepted`) as superseded, amend it, or leave it as a historical 3.x record.
- **Who decides:** Architect. The issue names ADR 2026-10-16-1 as the authority for direction wording.
- **Options:** (a) Supersede it, pointing at ADR 2026-10-12-2 and Wayfinder ADR-0007/D1 (Charter is external; no doctrine wheel; kernel ships inside the CLI wheel). One-file change. (b) Amend it in place to say the kernel stays in-wheel. Keeps a live ADR about a cutover that will never happen. (c) Leave it untouched. Its Accepted status keeps contradicting the direction.
- **Recommendation:** (a). The direction is already recorded (D1; `src/kernel/README.md:3` says "not distributed on its own"), so this is housekeeping (R4: retire, don't improve).
- **Evidence:** `docs/adr/3.x/2026-08-02-1-charter-wheel-assessment.md:4@e7ad884e`. `pyproject.toml:149-153` (exclude covers tests only). No `src/charter/` remains. Milestone note of 21 Dec.
- **If ruled:** narrow to "supersede the ADR", remove the label and add `tidy-up`. Close with the one-file PR.

### #8199 3.2.8_provision_kitty_env ledger says success, no .kitty.env
- **Status:** OPEN
- **Decision:** Is a repo-tier `.kittify/.kitty.env` scaffold still wanted, or is the 3.2.8 module shared code only?
- **Who decides:** Operator.
- **Options:** (a) Still wanted: give it a route that actually runs, such as `init` provisioning it. Trade-off: a new write in `init` for a file nothing requires. (b) Not wanted: say so, and keep the module as shared code for the env-file doctor. Trade-off: the ledger's "success" stays misleading, as an append-only ledger must allow. (c) Like (b), and also retire the repo-tier line from `doctor env-file`. Trade-off: more removal work.
- **Recommendation:** (b). The order manifest already labels the module "shared implementation", the loader treats the file as optional and no guarantee depends on it (R4: no added mechanism).
- **Evidence:** `src/specify_cli/upgrade/migrations/order_manifest.txt:45-46@e7ad884e` and `cli/commands/_env_file_doctor.py:39`. ADR 2026-10-17-1 (append-only ledger).
- **If ruled:** for (b), remove the label and close after a one-line doc note. For (a), relabel as a bug and narrow to "init provisions repo tier".

### #8200 Orphaned .pre-migration.bak files
- **Status:** OPEN (a near-close call: the issue itself proposes closing if no project is affected).
- **Decision:** Leave the backups as documented residue, or have an existing report name them.
- **Who decides:** Operator.
- **Options:** (a) Leave them. The note in `docs/migrations/upgrade-floor.md` already says they can be deleted, and to delete or commit them before `doctor mission-state --fix`. Cost: none. (b) Have `doctor mission-state` name them as safe to remove. Trade-off: new code for a population nobody knows exists.
- **Recommendation:** (a). The only producer was a direct `apply()` call, no real affected project is known, and the documentation is already in place (R4: deletion and inaction beat new mechanisms).
- **Evidence:** `docs/migrations/upgrade-floor.md:154-158@e7ad884e`. `git grep pre-migration.bak -- src` finds nothing. Comment of 13 Dec on the `--fix` refusal.
- **If ruled:** remove the label and close as documented by #8172.

### #8201 Report-only commands refused below the 3.2.7 floor
- **Status:** OPEN, restated: two of the three examples are gone after #8393. `charter lint`, `glossary` and `charter status` were removed; only `charter context` remains, and it no longer appears to write `context-state.json`. `("charter","status")` is now a dead registry entry.
- **Decision:** How should the below-floor SAFE set grow: per-command proof, a declared write classification, or not at all?
- **Who decides:** Operator.
- **Options:** (a) Keep verifying and registering commands one at a time. Next candidate: `charter context` (verify byte-identical), and drop the dead `charter status` entry. Cheap and fail-closed. (b) Declare each command's write classification at definition time and derive the SAFE set from it. Trade-off: a new framework across about 160 writers. (c) Keep the registry frozen, and fix only the `session-start` "(healthy)" message so it states that the project is below the floor.
- **Recommendation:** (a) plus the message fix from (c). R4 adds no replacement enforcement by default, and the handover warns against new gates. Settle it together with #8255, as triage asked.
- **Evidence:** `src/specify_cli/compat/safety.py:152-158@e7ad884e` and `cli/commands/charter.py:34,80` (`context` is the only command). Comments of 18 Dec (healthy signal) and 21 Dec (narrowing).
- **If ruled:** narrow to "register `charter context`, remove the dead entry, fix the session-start health text", then remove the label.

### #8242 upgrade decline on closed stdin exits 0
- **Status:** OPEN (triage on 21 Dec recommended an option but recorded no ruling).
- **Decision:** Should a non-interactive or EOF decline of the `upgrade` confirmation exit non-zero with a named refusal?
- **Who decides:** Operator.
- **Options:** (a) A non-interactive or EOF decline exits 1 with a named refusal ("confirmation required; pass --yes"), while an interactive "n" stays 0. Trade-off: `safe_confirm` callers must tell the two kinds of decline apart. (b) Every decline exits non-zero. Trade-off: an interactive "no" looks like a failure. (c) Keep exit 0 and document it. Automation keeps reading a cancelled upgrade as success.
- **Recommendation:** (a). The Legacy local-integrity gate says never to report success when nothing happened. NFR-005 (no crash on EOF) is preserved.
- **Evidence:** `src/specify_cli/cli/commands/upgrade.py:803@e7ad884e` and `cli/commands/_confirm.py:15-30`. Triage of 21 Dec. Related: #5745.
- **If ruled:** remove the label, add `bug`, and narrow to option (a) plus an exit-code table entry.

### #8255 Project identification when .kittify/ has no metadata.yaml
- **Status:** OPEN (triage on 21 Dec converted it to needs-decision and paired it with #8201; #8393 left `floor.py` unchanged).
- **Decision:** What evidence identifies the four states (uninitialised, historical, damaged or inconsistent, global `~/.kittify`), and what does each state allow?
- **Who decides:** Operator. The upgrade and local-integrity domain is owned by Core.
- **Options:** (a) A full state classifier with a command allowance for each state. Trade-off: new machinery and a large test surface. (b) Minimal: never treat `$HOME/.kittify` as a project root, treat a metadata-less `.kittify` as uninitialised (the `init` route), and have upgrade report rather than refuse when the `spec_kitty_version` in its manifests is newer than `metadata.yaml`. (c) Leave it as is and document.
- **Recommendation:** (b). It fixes the false global-root match and gives the 19 Dec case honest evidence without building a new gate (R4; the handover permits no new gates).
- **Evidence:** `src/specify_cli/upgrade/floor.py:35-38@e7ad884e`. Comment of 19 Dec (open-packs manifests at rc8 against a stamp of 3.2.5). Triage of 21 Dec.
- **If ruled:** remove the label and narrow the scope to (b). Split the manifest-inconsistency report into a child issue if needed.

### #8326 rc9 tag moved; SHA256SUMS paths; verify docs
- **Status:** OPEN for item 1 only. Items 2 (bare names in `SHA256SUMS`) and 3 (a "Verify this release" section) are plain fixes, flagged for rc10 on 21 Dec.
- **Decision:** Is a pushed release tag immutable (a failed run retries under a new rc number), or may an unpublished tag still be deleted and re-pushed?
- **Who decides:** Operator (owns tags and the release process).
- **Options:** (a) Never move a pushed `v*` tag: `release.yml` refuses a re-tag and the contributing guide drops its delete-and-repush steps. Trade-off: rc numbers get burned on failed runs. (b) Allow moves until a Release is published, which is the status quo plus documentation. Trade-off: consumers who fetched the tag can see a different commit. (c) A repository tag ruleset. Trade-off: conflicts with the deliberate sole-maintainer posture of having no ruleset.
- **Recommendation:** (a). rc numbers are cheap, and the Legacy release-process gate needs a tag that matches the artefact. `github_release_assets.py` already refuses to touch a published release.
- **Evidence:** `.github/workflows/release.yml:391@e7ad884e` (`sha256sum dist/*`), `docs/development/contributing.md:592-606` (delete and re-push) and `RELEASE_CHECKLIST.md:419`. Triage of 21 Dec.
- **If ruled:** remove the label and narrow to item 1 as ruled, plus items 2 and 3 as rc10 fixes. Items 2 and 3 can go ahead now regardless.
