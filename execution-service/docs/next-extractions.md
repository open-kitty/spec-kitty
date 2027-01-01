---
title: "After the first increment: Core as a consumer, and what to extract next"
description: "Which of Core's reads the custody service can displace, in what order, and what is deliberately left."
doc_status: draft
updated: 2027-01-01
type: Explanation
audience: maintainers of Core
---

# After the first increment

The first increment serves an outside consumer. It is remediation of Core only
once Core reads through it and the displaced paths are retired
([retirement order](https://github.com/open-kitty/wayfinder/blob/main/docs/context/architect-clarifications-2026-12-29-retirement-compatibility-reachability.md)).
Core uses none of it yet. Where the service has built its side of a step, the
step says so. Source references are to Core `main` at `5c23e14b39`.

## Steps, in a workable order

1. **Core pins and starts the service.** A `pins/custody-service.source.yaml`
   beside the Events pins, and one more entry in Core's launcher
   (`specify_cli/services/launcher.py`), which already speaks this launch
   contract. Needs a release of this repository first.
2. **Lookup by identity moves first.** Core finds Missions by walking
   `kitty-specs/*/meta.json` in a checkout, and patches the gap with
   `branch_only_mission_metas` (`missions/_read_path_resolver.py`), which reads
   `kitty/mission-*` branches. Operation Left Luggage counted six families of
   this lookup. `GET /undertakings` and `GET /undertakings/{id}` answer the
   same question from refs. Moving the read-side selector
   (`doctor identity`, handle resolution) displaces the walk; if callers do not
   move, the service is a seventh family.

   *31 December 2026:* the service now answers by handle
   (`GET /undertakings?handle=`, contract candidate 0.4.0), with the levels of
   Core's resolver. No caller in Core has moved. One run on Core's repository
   compared the two: [handle parity](handle-parity-2026-12-31.md). Of 4,318
   handles, 3,479 got the same answer; the 839 others have two causes (the
   service reads a longer start of an identity, and it sees undertakings that
   only another branch holds). The record also lists constructed cases the run
   does not exercise, one of which (a recorded name that shuts out an ambiguity
   Core would refuse) should be settled before a caller moves. Still open, and
   not decided here: a release of this service that Core can pin (step 1), who
   starts it (Wayfinder ES-3), and what the CLI does without it (ES-8).
3. **Read-only document reads.** Commands that only read a Mission's documents
   (the review context, `agent tasks status`' document parts, the dashboard
   replacement) read by identity and revision instead of resolving a surface
   and opening a file.
4. **Then, and only with a write design, publication.** Core's commit router
   stays the custodian of writes (Wayfinder R5, Q6) until a caller moves.

   *1 January 2027:* the write design exists (design disposition, D17) and
   the service implements it behind `--writes`: one commit on a local branch
   the caller names, by compare-and-swap on the revision it read (contract
   candidate 0.6.0). It deliberately does not decide placement: the caller
   names the branch, which for Core is what its placement seam resolves. No
   Core command writes through it yet. Before one does: Core passes its
   protected branches at launch (`--protected-ref`, and whether the default
   branch is open), and decides which direction its performers use, inline
   content or a working draft (`fromWorkspace`). What the service does not do
   that Core's commit path does today is listed there under "Limits": no
   deletion, no hooks, no status or lifecycle bookkeeping beside the commit.
   The service never signs, while Core honours `commit.gpgsign`
   (`git/commit_signing.py`). Branch protection differs too: Core protects
   `main` and `master` plus the remote's default, or exactly the list in
   `.kittify/config.yaml`, with a per-mission scope; the service protects the
   remote's default plus its launch flags, so with `develop` as the default,
   `main` is writable unless Core names it.

## Left where it is

- Progression, guards and status: operational coordination and Events.
- Worktrees, branches and Git primitives for execution: workspace
  infrastructure, in Core.
- The placement seam (`mission_runtime`): it decides where a write goes. The
  service's rule for which state is current (design disposition, D9) reads
  history and does not replace it; where the two disagree is a finding to
  record, not to paper over. The service's write operation takes the branch
  from its caller for the same reason.

## Questions this raises for Core

- **Offline and no-service work (ES-8).** A CLI read that needs a resident JVM
  is a cost. Whether step 3 is worth it for the CLI's own reads, or only step 2,
  is undecided.
- **One launcher library.** This repository re-implements Events' launcher
  contract (D6). Three JVM services now share it; publishing it once is the
  cheaper end state (wayfinder#165).
- **Which branches a handle is asked of.** Core's resolver answers for one
  checkout. The service answers for every branch tip, so a stale release
  branch can make a handle ambiguous that Core resolves (three such handles in
  the recorded run). Whether a Core caller wants all branches, or a narrower
  question the contract does not have yet, is undecided.
- **Archived status files.** `status.events.jsonl` and `status.json` under
  `kitty-specs/` are Events' former records; the service refuses them. Core's
  retirement of those copies would let the rule go.
