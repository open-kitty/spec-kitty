---
affected_files: []
cycle_number: 1
mission_slug: custody-answers-by-handle-01MB62AX
reproduction_command:
reviewed_at: '2026-12-31T13:28:26Z'
reviewer_agent: claude-reviewer::reviewer-renata
wp_id: WP02
---

# WP02 review, cycle 1: rejected for two false statements in the record

Reviewer: claude-reviewer::reviewer-renata, 31 December 2026. Commit reviewed: `3898a9d555`.

## What was done

- Re-ran `execution-service/tools/handle-parity.py` against my own service (jar build
  `f43dadae33b9c31a6c59d120dad8b75933fc3170`, copied outside the repository, `serve --root <clone> --state-dir <own dir>`,
  no `--working-drafts`), checkout at `348ebe5fbc` (two bookkeeping commits past the recorded one; no Mission
  directory or ref set changed). Every number of the record reproduced: 872 Missions, 970 undertakings, 4,318 asked,
  3,479 equal, 839 different (835 + 4), 0 unexplained, levels 872 / 1,640 / 881 / 857 / 61 / 7, `incompleteRefs`
  empty, exit 0, 3 local and 465 remote-tracking branches. Service stopped afterwards.
- Checked independently of the tool's classification: all 872 checkout identities are among the 970; all 835 are
  12-character handles with an empty Core answer, and in each the service's answer is exactly the set of listed
  undertakings whose identity starts so (4 of them include branch-only ones); the 4 other differences have no
  missing identity and only extras that no checkout directory holds; 9 directories differ from their recorded name.
- Spot-checked `046`, `mvp-sync-boundary-cli`, `01M66YMR` against every local and remote-tracking ref with `git cat-file` / `git show`.
- Checked the five constructed cases against `HandleLadder.java`, `Custody.names()` and
  `mission_resolver._resolve_from_index`: each behaves as stated.

## Blocking: statements the run contradicts

1. **"all handles of these 9 are among the 3,479 equal answers"** (section "What agreed, and is worth knowing").
   Not so. For each of the 9, the 12-character start of its identity is one of the 835 differences
   (`01KN2371WPA4`, `01KN2371WVZG`, `01KN2371WW54`, `01KQ47E80C1Z`, `01KQ47E80FJD`), and for seven of them the first
   8 characters are `01KN2371`, one of the 4 branch differences. What the run shows is narrower: the full identity,
   the directory name, the name without its number, and the number of each of the 9 got equal answers. Say that.
2. **`046`: "`origin/release/3.2.0rc23` and three other release branches"** (table under "The service sees more
   branches", a row the record says was checked by hand). `kitty-specs/046-verify-audit-doctor-setup/meta.json` with
   identity `01KN2371WTANS0Z2M6JEHAJS3D` is on five refs: `origin/release/3.2.0rc23` and four others
   (`origin/release/3.1.7`, `origin/release/3.2.0a5-tranche-1`, `origin/release/3.2.0a6-tranche-2`,
   `origin/release/v3.1.8`). The last fetch (`FETCH_HEAD` 14:08) precedes the commit (14:24).

Both are one-line corrections; neither changes a count or the conclusion.

## Not blocking

- `cause()` gives `longer-identity-start` to any handle of 9 to 25 `0-9A-Z` characters that Core does not find,
  whatever the service answered: a wrong service answer to such a handle would be counted as explained. The record
  says the answers were "checked for all 835" but the committed tool does not do that check, so a repeat run does not
  repeat it. It holds in this run (I checked it separately). Either make the tool verify it (the answer equals the
  listed identities that start with the handle, else `unexplained`) or say in the record how it was checked.
- Likewise `service-sees-more-branches` only checks that the extras are not in the checkout, not that another ref holds them.
- "found by the second review of this increment, on a model": nothing committed shows this
  (`WP01-.../review-cycle-2.md` holds only the approval line). Not verified; harmless, but it is a claim about provenance.
- The tool's command line (`--repo/--endpoint`) differs from the prompt's sketch (`<checkout> <state-dir>`). Immaterial:
  documented in the docstring and the record.
- C-003: nothing settles ES-3, ES-8 or the retirement of Core's walk; `next-extractions.md` states them as open.
  Front matter matches `design-disposition.md`. "Mission" throughout, no "feature".
