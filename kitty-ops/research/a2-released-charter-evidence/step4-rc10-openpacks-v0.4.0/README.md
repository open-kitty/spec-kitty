# Step 4: released composition, 24 Dec 2026 (A2)

## Composition
| Part | Version | sha256 or other identity |
|---|---|---|
| Charter service | `service-v0.1.0-rc.10`, released jar (commit `03579a6e`) | `753b8546…c429`; build attestation `service-release.yml@refs/tags/service-v0.1.0-rc.10` |
| Contracts | charter `0.2.0-rc.10`; packs contract `0.1.0-rc.5` | |
| Charter client | `openkitty-charter-client` 0.2.0rc10, from the release index | `1e10e3a2…ad4f` |
| Open Packs | v0.4.0 release archives (`43b629d`); seven packs, all `schema_version: '2.0'` | `openpacks-v0.4.0-archives.sha256` |
| Core | wheel from main `0a3865f5` (contains #8516) | `core-wheel-main-0a3865f5.sha256` |
| Platform | linux-x64, Eclipse Temurin 25.0.5+8 | |

## (a) #8410 governed journey: 18/18
Packs were registered through the service on an empty root (`PUT /packs/{id}`, dependencies first: foundation, writing, testing, refactoring, architecture, planning-analysis, general-purpose). All seven came back `created` and `registered`. The activation `sg3-rel` was made over `general-purpose`, the v0.4.0 name for `built-in`, with preset `minimal`. The harness takes the root pack as `ROOT_PACK`; nothing else changed.

## (b) Install from the distributed artefacts
The only released Core on the release index is 4.0.0rc9. It has no `charter` extra (pip reports "does not provide the extra 'charter'"), so no released Core consumes the released Charter yet. Core main's wheel installed with `[charter]` from the release index, taking client 0.2.0rc10 from the index (see (a)).

## (c) Existing-project migration (a Mission created with rc9, upgraded with Core main)
- `spec-kitty upgrade` from `main`: rc9 → rc10 completed and history was preserved. All four earlier commits are unchanged, plus one upgrade commit.
- **Defect:** the in-flight guard did not fire. The rc9 Mission lives only on its topic branch (`kitty/mission-…`), and `main` has no `kitty-specs/`. `upgrade` on `main` saw no unfinished Mission without a recorded definition, so it never asked for `--in-flight` (`UPGRADE_IN_FLIGHT_MISSIONS`). From the Mission branch, `upgrade` refuses (`UPGRADE_ON_MISSION_BRANCH`) and tells the user to upgrade on `main`. Reproduced in a second project (`migration/dry-main.log` vs `dry-branch.log`).
- After merging `main`, `next` on the rc9 Mission fails with `MISSION_DEFINITION_NOT_FOUND` ("records no mission-type definition … it cannot be run"). The message names no remedy.
- The remedy works: `spec-kitty mission-type record <mission> <Open Packs v0.4.0 software-dev>`, then commit. After that, `next` previews `discovery` with mission state `not_started`.
- **Tolerable:** the upgrade notice still says "the orchestrator-api contract is now 2.0.0" (`src/specify_cli/upgrade/incumbent_notice.py:95`). `CONTRACT_VERSION` is 3.2.0 on main.
