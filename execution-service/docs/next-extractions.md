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
   contract. Needs a release of this repository first. It is more than one
   entry: see [what pinning and starting needs](#what-pinning-and-starting-needs-step-1).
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

   *1 January 2027:* the first caller moved (#8841). `spec-kitty doctor
   coordination` reads the Missions only a Mission branch holds through the
   contract: the undertakings list, each undertaking's holders, and a
   holder's `meta.json` by its artefacts link. `branch_only_mission_metas`
   and its helpers are deleted from `missions/_read_path_resolver.py`, with
   the tests of that ref walk. Core's side is
   `specify_cli/services/custody.py`: it uses a service addressed with
   `SPEC_KITTY_CUSTODY_URL` and `SPEC_KITTY_CUSTODY_TOKEN_FILE`, else one
   running for the repository (this launch contract's endpoint file), after
   the handshake names the repository and the health is `ready`. It starts
   nothing. Without a service the command reports that the scan was not
   performed; it does not read the branches itself. What the command still
   owns is the rule for which holder counts: a local `kitty/mission-*`
   branch, not a lane branch, that the Mission's own record names. Two other
   Python walks of `kitty/mission-*` refs remain in Core
   (`missions/unfinished.py`, `missions/planning_branch_holder.py`); they
   have not moved.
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

## What pinning and starting needs (step 1)

Written when the first caller moved (1 January 2027), from Core `main` at
`9210addf70`. Core's launcher was built for the two Events services; these are
the places that assume them. None is changed yet.

A release first: the `custody-v*` workflow
(`.github/workflows/execution-service-release.yml`) has never run.

The pin (`kernel/service_pin.py`, `services/vendor.py`, `services/attestation.py`):

- `KNOWN_SERVICES` and `DEFAULT_ASSET_PREFIXES` need a `custody-service` entry
  (prefix `undertaking-custody-api`), and `vendor.py`'s repository table one
  for `open-kitty/spec-kitty` itself.
- `_TAG_RE` accepts `vX.Y.Z` and `service-vX.Y.Z`; the release tag is
  `custody-vX.Y.Z`. `tag_version` and the asset names derive from it.
- `vendor` checks each asset against a `<asset>.sha256` file beside it
  (`PER_ASSET_SUMS_SUFFIX`). This release publishes `SHA256SUMS` only: add the
  per-asset files to the workflow, or make that check a property of the service.
- `attestation.SIGNER_WORKFLOW` is `.github/workflows/service-release.yml` for
  every repository; this one is `execution-service-release.yml`.
- `KNOWN_EXTRAS` (`contracts`, `contract_tools`) are Events archives. This
  release carries `undertaking-custody-openapi-<ver>.yaml`; decide whether the
  pin records it.
- The release has a jar and no native build, so every host needs Java 25
  (`pins/*.source.yaml` with only `assets.jvm`; the launcher's jar path
  already exists).
- `scripts/sync_services.py`, the `sync-services` action and `release.yml`'s
  pin check take their service list from `KNOWN_SERVICES`; check each once the
  entry exists. `resolution._check_protocol` reads
  `launch_protocol.SERVICE_KINDS`.

The start (`services/launch_protocol.py`, `services/policies.py`, `services/launcher.py`):

- `SERVICE_KINDS` and `policies._POLICIES` hold the two Events services.
  `services/custody.py` already defines the kind (`CUSTODY_SERVICE`: state
  directory `spec-kitty-custody-service`, contract `undertaking-custody`,
  protocol major 1, no shutdown header); it moves into the table.
- `ServicePolicy.start_args` always passes `--storage-dir`; this service has
  none and exits 2 on it.
- `ServiceLayout` carries the ledger worktree and storage directory, and
  `ServiceLauncher` calls `ensure_ledger_worktree` before a start and compares
  the endpoint's `storage_dir` with the layout's (`STORAGE_MISMATCH`). Both
  are Events' and must be skipped for a service without storage.
  `read_endpoint_file(..., stores=False)` already reads this service's
  endpoint file.
- The exit codes and `STATE_DIR_ROOT_MISMATCH` are the same as Events'.
- `spec-kitty service status|stop` list the launchable services from the
  policies; they follow once the policy exists.
- `services/custody.connect` then asks the launcher instead of reading the
  endpoint file itself, and the `doctor coordination` remedy text
  (`custody start`) becomes `spec-kitty service status`.

Not decided by this list: who starts the service (Wayfinder ES-3) and what
the CLI does on a host without Java (ES-8).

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
