# Squad review of the 4.0.0 notes: dispositions (31 December 2026)

Procedure: Open Packs `adversarial-squad-deployment` (activation `spec-kitty`), point-cut "ad-hoc decision before
publication". Two read-only delegates of the release session, same model as the drafter, each loading its own profile:
lens A `comms-cleo` (a 3.2.7 user upgrading), lens B `reviewer-renata` (accuracy against code, the `v3.2.7` tag and
issues). The drafter worked under `scribe-sally`. This is a delegated review, not an independent one: all three are
subagents of one session. First drafts are kept beside the files as `*.draft1.md`.

RN = release-notes-4.0.0.md, CL = changelog-4.0.0-section.md.

## Lens A
1. "Wait" misleads: accepted (RN opening; adds that 3.2.7 stays on PyPI and no 3.x release is planned, per the charter's "3.x: Closed").
2. Linked pages still say release candidate: deferred_with_rationale; they are rewritten in the 4.0.0 change itself (final branch), not in the notes.
3. Charter version wording disagrees: accepted (RN Charter limitation, CL Known limitations: "final 0.3.x, v0.3.0 today", run it yourself, `charter` extra).
4. Only software-dev restored: accepted (RN step 5 links the pack table).
5. Old Missions after upgrade: accepted (RN step 1, `MISSION_LEDGER_NOT_FOUND`, from upgrade-to-4-0.md section 2).
6. `/spec-kitty.charter`, re-authoring: accepted (RN "Built-in governance is gone"). Retrospectives: deferred_with_rationale; `retrospect create|backfill|summary` remain, and CL carries the removed `agent retrospect synthesize`.
7. Signer, worktree: accepted (RN step 3). `merge.renormalize`: deferred_with_rationale; it concerns `consolidate`, and CL carries it.
8. Service download as a step: changed; kept under limitations, "small" dropped, Java reason added to prerequisites.
9. pip line, version check, way back: version check accepted; pip line and rollback deferred_with_rationale (install guide carries both; notes length).
10. Reword the consolidate limitation: accepted.
11. Reword reviewer claim: accepted.
12. Loose ends: accepted, without the unconfirmed `.gitignore` advice.
13. YAML for `ledger.publish_to`: deferred_with_rationale (install guide shows it; notes length).
14. How a person passes a name; whether specify asks: deferred_with_rationale (not confirmed against the code in this pass).
15. Old credentials: accepted (RN).
16. "Mission in flight on lanes" unclear: accepted (CL, reworded with lens B's narrower reading of #8123).
17. "Some messages are inaccurate" not actionable: accepted (CL).
18. Upgrade guide "4.0.0rc10 or later": deferred_with_rationale to the final branch's page pass.
19. Length: partly accepted (two Charter bullets merged, `--topology` bullet cut); RN is 1,712 words against 1,163 for rc10 after the additions above. Open for the Operator's taste.
20. "nothing more": accepted. 21. Gloss "primary branch": accepted; existing `~/open-packs`: deferred (minor).

## Lens B
1. Charter evidence overstated: accepted (RN and CL now name 4.0.0rc10, Charter v0.3.0, Open Packs v0.7.0, linux-x64, and what was not exercised; "no qualification is claimed (#8410)").
2. #8824 not merged, wording: accepted for wording. Both drafts still assume #8824 ships; if it does not, replace with #8746's behaviour as lens B wrote it.
3. Candidate-only upgrade options: accepted (CL lists `--target` and `--no-worktrees` only).
4. "Charter v0.3.0 only": accepted.
5. git 2.38: accepted (reason given). The install guide still names no git minimum: deferred to the final branch's page pass.
6. "at least one commit": accepted.
7. `move-task --to done` Before: accepted.
8. `mission-type show` existed; `mission create --from-ticket` removed: accepted.
9. #8123 narrower: accepted.
10. #8813 items: changed; both items lens B names were fixed on `main` by #8821 (fragment `8804-guides-and-diagnostics.fixed.md`), so #8813 is no longer cited as a limitation.
11. "small": accepted.

Not verified by either lens: most Fixed/Changed "Before" narratives; Java 25 on macOS; that a 3.2.7 install does not
announce 4.0.0; issue bodies of #8805, #8808, #8810, #8814, #8816, #8817, #8819 (titles only; #8808 was read by the
release session).
