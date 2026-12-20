Clear Bearings — integrity issue analysis (read-only Op 01MA95B0JF84A3GWHXEP62QPQY, researcher-robbie)

## How this was done

**The Op.** `spec-kitty dispatch` on topic branch `op/clear-bearings-integrity-issue-analysis`. The record `kitty-ops/01MA95B0JF84A3GWHXEP62QPQY.jsonl` was first kept local; the Operator later asked for it to be pushed and opened as a PR for preservation. This file replaces the scratchpad `report.md` that the Op record's `evidence_ref` names.

**The squad.** Five profile-loaded delegates:
- debugger-debbie: reproduction of the charter authoring commands;
- researcher-robbie: consumer-side integrity;
- python-pedro: the upgrade path, using 3.1.10, 3.2.0 and 3.2.7 from PyPI to build fixtures only;
- architect-alphonso: mapping each issue against Saving Grace;
- reviewer-renata: the opposed lens.

**The product under test** was the released 4.0.0rc9 at `/usr/local/bin`, run in scratch projects. Code was read at tag `v4.0.0rc9`.

**Saving Grace's plan** was read, not touched: Mission `core-consumes-only-01MA3P9W` (spec, CLI contract, status) and its lane-a cut. On lane-a:
- `src/charter`, `src/glossary`, `pack_fetch` and `sync_packs` are deleted;
- `charter` keeps only `context`;
- migration files drop from 51 to 32.

The Mission is not landed. WP01–04 are approved, WP05 is in progress, and WP06–11 (supply, shells, in-flight handling, consolidated migration, guide) are planned. The Mission states that released rc9 stays the operational instrument until then (C-003).

**What I checked myself:**
- #4909: I re-ran the bare interview. The canary and the selected directive were gone, exit 0.
- #7292: committed `PROJECT_777`, then after synthesize it reads `PROJECT_001`.
- #5335: profiles in the upgraded project are 20 against 25 in a fresh one, and `languages: []`.
- #4984: exit 0, success, mode `missing`.
- #7964: `is_spdd_reasons_active` returns True with no `activated_*` keys.
- #8243: the profile file is still there with the deny entry present.
- #5760: `source_layer` reports built-in with no warnings.
- The upgrade floor is 3.2.7 (`floor.py:35`).
- The lane-a deletions, and the gap around `.kittify/doctrine` (see below).

Everything else is from the delegates and is marked as such.

**Legend.** R = reproduced on rc9 by a delegate; "R (me too)" = I also re-ran it myself. C = read in the code at rc9. U = unverified. "After 4.0" means unreachable once the Mission lands: Y (yes), P (partial), N (no).

## The table

| Issue | Real on rc9? | Evidence | After 4.0 | Recommendation | Conf. |
|---|---|---|---|---|---|
| #4909 interview replaces answers.yaml | **Yes. Data loss** of hand edits and `selected_*`; no backup; exit 0 | R (me too) | Y, but damaged files persist | rc9 note; retire at landing; caveat in the re-authoring guide | High |
| #5452 synthesize overwrites a `charter new` artifact | **Yes. Data loss**; `conflicts: []` | R | Y (persists) | Same as #4909 | High |
| #7292 additive check compares ids, not paths | **Yes. Data loss** (case 1; cases 2–4 not run) | R (me too) | Y (persists) | Same as #4909 | High |
| #7828 synthesize resets graph.yaml labels | **Yes** for curated labels, which are metadata. Re-stamping of every artifact not reproduced (needs rc8 sidecars). rc9's implement gate itself prescribes `synthesize` | R (partial) | Y (persists) | Same as #4909 | High (labels), low (re-stamp) |
| #4617 interview answers not compiled | **Yes, integrity**: `selected_*` and `available_tools` compile to `[]`, so every directive is in force. Answers kept | R | Y (persists) | rc9 note; retire; guide caveat | High |
| #7581 generate writes a reduced charter on graph failure | **Yes, integrity**: 27→25 refs, exit 0 (dangling edge injected by hand) | R | Y | rc9 note; retire | High |
| #5760 invalid project override silently dropped | **Yes, integrity**: built-in served under a `source: project` label, no warning | R (me too) | Y, but see the `.kittify/doctrine` gap | rc9 note; retire | High |
| #4984 missing org pack fails open | **Yes, integrity**: `success`/`mode: missing`, exit 0; `dispatch` says governance available | R (me too) | Y | rc9 note; retire | High |
| #7964 SPDD/REASONS active everywhere | **Yes, integrity**: unselected review gate applies | R (me too) | P: installed SPDD skill copies may survive | rc9 note; retire; Mission to clean up projected copies | High |
| #8243 deactivated profile still projected | **Yes, integrity**: `doctor --fix` silent too | R (me too) | P: already-projected profiles survive, no WP owns removing them | rc9 note; Mission input on cleanup | High |
| #7423 pointer-only org packs skipped by non-strict callers | **Yes, integrity** | C (`drg_activation.py:164`) | Y | Retire | Med-high |
| #5770 pack assemble drops org-charter fields | **Yes, integrity**: in one variant no `org-charter.yaml` is written at all yet "Assembled" is printed | R | Y, but packs already assembled stay damaged | rc9 note to pack authors; retire | High |
| #7299 symlinked skills/ not contained | **Yes**: an outside body is projected into `.claude/skills`; `doctor` silent. Containment and reporting gap, not arbitrary read | R | P: copies already projected survive; the same class reappears in WP06's supply reader | Retire the incumbent; feed the containment requirement to WP06 (symlink, hardlink and device members, atomic place). Relabel as security hardening, P2 | High |
| #5335 finalize migration: absent languages → [] | **Yes, via the 3.1.x → 3.2.7 → rc9 route** (the bug lives in 3.2.7; rc9 obeys `[]`). Five language profiles never deployed, rc9 upgrade and `doctor` silent; the documented repair `charter generate --force` fails without answers, exactly as rc9's `docs/migrations/upgrade-floor.md` ("After the two hops", added by #8172, which refs #5335) already warns | R (me too) | Y, but the `[]` persists in user files | Already documented in rc9; the reproduction confirms the documented repair route. New only: the profile-count check, and that upgrade and `doctor` say nothing. Closure per the handover (Operator confirmation) is reasonable | High |
| #5470 charter-less 3.0/3.1 project gets charter.yaml | **Partial**: the file comes from the required 3.2.7 hop. On rc9, implement is blocked until `charter synthesize`, which works. No loss | R | Y | Note in the floor doc; retire | High |
| #4893 3.2.0 upgrade reports failure after applying | **Partial: real in the 3.2.7 hop, not in rc9**; changes committed, second run converges; no loss | R | P: the config-fingerprint recheck survives in Core, so WP10's migration could self-trip the same way | Note in the floor doc; Mission input for WP10 | High |
| #5934 re-run composes an empty charter.yaml | **Not reproduced** (two routes from 3.2.0; zero-mission project only). The symptom appears via #5335 instead | R (negative) | Y | Retire as not reproduced on rc9; point to #5335 | Med-high |
| #5321 retired-id migrations miss answers.yaml | **Yes, latent**: `_retired_activation.py:190` plus the detect gate | C | Y (persists) | Retire; guide caveat | Med |
| #4000 org directive ids with no body | **Not reproduced**: `repository.get` tries the exact id first (`repository.py:76-83`) | R (negative) + C | Y | Close as fixed in rc9, once the Operator confirms | Med |
| #4196 compact review: unresolved stems | **Not reproduced**: stems resolve on this repo's charter | R (negative) | Y | Close as fixed in rc9 | Med |
| #3356 anchors dropped under compaction | Partial. Degraded guidance, not loss. Mitigated by 1e9973340 (in rc9) | C | Y locally; Core no longer bounds anchors in the provider's answer | Retire | Med |
| #5544 charter.yaml rewritten to a 4-line stub | **Unverified**: no truncating writer found; dogfood repo; git-recoverable | U | Y (writers deleted) | Retire at landing; not consumer data loss | Low |
| #7911 activate "already in force" still writes | **Yes, mild**: rewrites graph/manifest/provenance, flipping labels against #7828; creates the duplicate manifest entry behind #7977 and #7291 | R | Y | Retire | High |
| #7977 stale direct-write manifest entry | **Unverified**: the repair worked in my state | U | Y | Retire | Low |
| #7291 resynthesize --topic by id | **Yes**: noop at exit 0, promoted doctrine goes stale. Not loss | R | Y | Retire | High |
| #7768 resynthesize aborts on a missing built-in directive | **Yes**: rc=1 on an unrelated topic plus a stray manifest-hash write. Not loss | R | Y | The Operator ruled to fix it on rc9. The evidence says the harm is low; reconfirm that ruling against C-003 | High (abort) |
| #6847 concurrent prunes of .failed/ dirs | **Yes in code**; diagnostic dirs only | C | Y | Retire | Med |
| #7584 non-atomic pack_fetch cache | **Yes in code**; digest check prevents trust; re-fetchable; developer-facing | C | Y (`kernel/service_artifacts` is already atomic) | Retire; same atomicity requirement to WP06 | Med-high |

## Groups

One cause covers each of these groups, so one note can serve each.

**G1. Destructive writes to authored governance.** #4909, #5452, #7292, #7828, plus #7911, #7977, #7291, #7768 in the same synthesizer chain.
- One rc9 note: "commit `.kittify/charter*` and `.kittify/charter-packs/` before `charter interview`, `synthesize`, `resynthesize`, `activate` or `generate`".

**G2. Selection and resolution silently wrong.** #4617, #7581, #5760, #4984, #7423, #7964, #5770, plus #4000 and #4196 (both look fixed).
- One rc9 note: "verify what is in force with `charter context`; doctor charter-packs is the only failing signal for a missing org pack".

**G3. Legacy upgrade route through 3.2.7.** #5470, #4893, #5335, #5934.
- rc9's `docs/migrations/upgrade-floor.md` already covers the `catalog.languages` check and the interview-first repair (#8172). The only addition worth making is the profile-count check, and that upgrade and `doctor` stay silent.

**G4. Projection left behind.** #8243, #7299, #7964.

## What survives the deletion

Each of these is input for Saving Grace, offered and not acted on.

1. **Damaged files persist and become the re-authoring source.** The Mission's "incumbent governance paths" are what the guide tells teams to re-author from, and the FR-008 notice checks existence only. G1, G2 and #5321/#5335 damage made under rc9 is permanent if uncommitted.
   - A static caveat in the notice or the WP11 guide would cover it: "rc-era tools could overwrite or narrow these; check git history".
2. **`.kittify/doctrine/**` is not on the incumbent-paths list.** Verified by me:
   - the spec has no occurrence of the path;
   - the `m_4_0_0rc6_charter_pack_cutover` migration, which moves it, is retired on lane-a.
   - So a project at 3.2.7 to rc5 that upgrades straight to 4.0.0 loses its project overrides with no notice: the exact harm US4 exists to prevent.
   - Inferred; no fixture run.
3. **Pack skills, profiles and the SPDD skill already projected into harness directories** outlive their generator. FR-011 covers only pack-rendered command copies, so who removes these is unallocated (G4).
4. **The upgrade config-fingerprint recheck behind #4893 survives.** The WP10 consolidated migration must not write `config.yaml` inside that window.
5. **WP06's supply reader (T024) names only traversal and absolute members.** The #7299 class (symlink, hardlink and device members, symlinks in a supplied directory) and the #7584 class (temp-then-rename into `.kittify/mission-types/<id>`) are not named.

## Decisions for the Operator

1. **rc9 line.** No rc fix (C-003; "no new machinery in the outgoing Python") or a patch rc for G1. 4.0.0 has no date and is gated on a Charter release (A2), so G1 keeps hitting real users meanwhile. My recommendation: notes only, no rc10, unless 4.0.0 slips materially.
2. **Publish the rc9 known-issues advisory** (the G1, G2 and G3 notes above). Where it is published is the Operator's call.
3. **#7768.** Reconfirm "fix on rc9": it is reproduced, but the harm is an abort and a stray hash write, not loss. Consistency with item 1 matters.
4. **Upgrade notice wording.** Whether FR-008 or WP11 may carry the static "check git history" caveat. It inspects nothing, so it stays within the round-4 ruling, but the wording is the Operator's.
5. **Mission scope, offered to Saving Grace and not imposed:**
   - add `.kittify/doctrine/` to the incumbent-paths list;
   - allocate cleanup of projected skills and profiles;
   - name symlink containment and atomic placement in WP06;
   - name config-recheck safety in WP10.
6. **Closure policy.**
   - Close the retired issues at landing, not before, and link them to the Mission until then.
   - Close now as not reproduced or fixed, after confirmation: #4000, #4196, #5934.
   - #5335: close per its handover once the Operator confirms; the repair is documented in rc9 (#8172).
   - Relabel #7299 as security hardening.

## What remains unverified

- #7977's exact state.
- #7828 re-stamping (needs rc8 sidecars).
- #7292 cases 2–4.
- #6847 and #7584 races (code only).
- #7423 end to end (pointer-form pack).
- #3356 against a production prompt.
- #4000's per-action listing.
- #5544's writer.
- #5321 (code only).
- #5934 with missions or coordination worktrees.
- 3.0.x fixtures (3.1.10 used as the stand-in).
- The `.kittify/doctrine` notice gap with a fixture.
- Whether the retired-skill cleanup covers SPDD.

## Corrections after the report was sent

- The report to the Dispatcher said the #5335 handover was mis-cited and #8172 unrelated. That was wrong: #8172 refs #5335 and added the floor-doc section that already names the interview-first repair. Rows above are corrected; the Dispatcher is told.
- "20 real" counts 16 reproduced and 4 from code reading only (#7423, #5321, #6847, #7584).

## Housekeeping

- Nothing was commented on, labelled or closed. The branch was pushed only on the Operator's later instruction.
- The scratch fixtures under `/tmp/claude-0/s/951938661427/scratchpad/repro-*` are ephemeral.
- One delegate ran `charter context` in the repo without `--no-mark-loaded`; it may have written a load marker locally.
