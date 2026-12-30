---
title: "After the first increment: Core as a consumer, and what to extract next"
description: "Which of Core's reads the custody service can displace, in what order, and what is deliberately left."
doc_status: draft
updated: 2026-12-30
type: Explanation
audience: maintainers of Core
---

# After the first increment

The first increment serves an outside consumer. It is remediation of Core only
once Core reads through it and the displaced paths are retired
([retirement order](https://github.com/open-kitty/wayfinder/blob/main/docs/context/architect-clarifications-2026-12-29-retirement-compatibility-reachability.md)).
Nothing below is built. Source references are to Core `main` at `5c23e14b39`.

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
3. **Read-only document reads.** Commands that only read a Mission's documents
   (the review context, `agent tasks status`' document parts, the dashboard
   replacement) read by identity and revision instead of resolving a surface
   and opening a file.
4. **Then, and only with a write design, publication.** Core's commit router
   stays the custodian of writes (Wayfinder R5, Q6). Not in scope here.

## Left where it is

- Progression, guards and status: operational coordination and Events.
- Worktrees, branches and Git primitives for execution: workspace
  infrastructure, in Core.
- The placement seam (`mission_runtime`): it decides where a write goes. The
  service's rule for which state is current (design disposition, D9) reads
  history and does not replace it; where the two disagree is a finding to
  record, not to paper over.

## Questions this raises for Core

- **Offline and no-service work (ES-8).** A CLI read that needs a resident JVM
  is a cost. Whether step 3 is worth it for the CLI's own reads, or only step 2,
  is undecided.
- **One launcher library.** This repository re-implements Events' launcher
  contract (D6). Three JVM services now share it; publishing it once is the
  cheaper end state (wayfinder#165).
- **Archived status files.** `status.events.jsonl` and `status.json` under
  `kitty-specs/` are Events' former records; the service refuses them. Core's
  retirement of those copies would let the rule go.
