---
title: "Answer by handle: agreement with Core's resolver, 31 December 2026"
description: "One run comparing the custody service's answer to a handle with Core's resolver on Core's repository: counts, every class of difference with its cause, and what the run does not show."
doc_status: draft
updated: 2026-12-31
type: Reference
audience: maintainers of Core; whoever decides whether a Core caller can read through the service
---

# Answer by handle: agreement with Core's resolver

The custody service answers `GET /undertakings?handle=` (contract candidate 0.4.0) with the levels of Core's
resolver (`specify_cli.context.mission_resolver`). This page records one run that asked both the same handles on
Core's own repository. It is evidence for the handles asked, not a proof that the two are equivalent.

## What was run

| | |
|---|---|
| Repository | a clone of `open-kitty/spec-kitty`, checked out at `f43dadae33` (`main` at `10c3ea6b9f` plus this increment); 3 local and 465 remote-tracking branches, 872 Missions in the checkout |
| Service | `undertaking-custody-api` 0.1.0-SNAPSHOT, build `f43dadae33b9c31a6c59d120dad8b75933fc3170` (`./gradlew build` of that commit), started with `java -Xmx256m -jar ... serve --root <clone> --state-dir <a directory outside the clone>`, without `--working-drafts` |
| Core's resolver | `WalkOnceMissionResolver` of the same checkout (`PYTHONPATH=<clone>/src`), in the Python environment of Spec Kitty 4.0.0rc10 |
| Command | `PYTHONPATH=<clone>/src python tools/handle-parity.py --repo <clone> --endpoint <state-dir>/endpoint.json --json report.json` |
| Exit | 0: no difference without a known cause |

For each of the 872 Missions Core indexes, the tool asks: the identity, its first 8 and first 12 characters, the
directory name, that name without its number, without number and own identity part, and the number. Seven handles
nobody holds are asked too (`no-such-undertaking`, `999`, `0`, `ZZZZZZZZ`, a full identity nobody has, `01KQ`,
`Ledger Repair`). Equal handles are asked once: 4,318 in all. Two answers are equal when they name the same set of
identities; Core's refusal of an ambiguous handle counts as the set of its candidates.

## Result

| | Handles |
|---|---|
| Asked | 4,318 |
| Same identities from both | 3,479 |
| Different, cause known | 839 |
| Different, cause unknown | 0 |

The service listed 970 undertakings, Core's resolver 872 Missions; every one of the 872 is among the 970. No ref was
unreadable (`incompleteRefs` empty). The service read the 4,318 handles as: identity 872, start of an identity
1,640, name 881, name without decorations 857, number 61, nobody 7. The seven handles nobody holds were answered by
neither.

## The differences

### A longer start of an identity: 835 handles

Core reads exactly 8 characters of `0-9A-Z` as the start of an identity; 12 such characters fall to its name levels
and find nothing. The service reads 8 to 25 (a planning decision of this increment). All 835 are the 12-character
handles; in each, the service's answer holds exactly the Missions of the checkout whose identity starts so (the tool
counts a handle under this cause only then), plus, where a branch holds one, undertakings the checkout does not have.

Example: `01KN2371WNZX`. Core: not found. Service: 8 undertakings, `identity-prefix`. (The Missions numbered before
identities existed were given identities in one batch, so many share 12 characters.)

### The service sees more branches: 4 handles

Core's resolver reads one checkout. The service reads every local and remote-tracking branch tip. In all four the
service's answer is Core's plus undertakings that no directory of the checkout holds (that is what the tool checks;
which branch holds them it does not). Three were checked by hand against git:

| Handle | Core | Service adds | Held by |
|---|---|---|---|
| `046` | 1 Mission (`046-doctrine-artifact-domain-models`) | `01KN2371WTANS0Z2M6JEHAJS3D`, `046-verify-audit-doctor-setup` | five remote-tracking branches, `origin/release/` `3.2.0rc23`, `3.1.7`, `3.2.0a5-tranche-1`, `3.2.0a6-tranche-2` and `v3.1.8`; no such directory in the checkout |
| `mvp-sync-boundary-cli` | 1 Mission (`...-01KRVCQS`) | `01KRVCQB2FT75C0BW17QY5BAAT`, `mvp-sync-boundary-cli-01KRVCQB` | `origin/release/3.2.0rc23` only |
| `01M66YMR` | 1 Mission (`prune-unlinked-runs-and-op-logs-01M66YMR`) | `01M66YMRG6FXGQNV0R4BBE3ZBN`, `doctor-decisions-duplicate-openings-01M66YMR` | `origin/issue-6764-doctor-decisions-duplicate-openings` only |
| `01KN2371` | 45 Missions (refused as ambiguous) | 11 more | not checked one by one |

For a consumer this matters: three handles that Core resolves to one Mission are ambiguous through the service,
because a stale release branch or an unmerged topic branch still holds another undertaking that answers to them.
Whether a consumer should ask about every branch or about fewer is not decided here.

## What agreed, and is worth knowing

- **Directory name and recorded handle.** In 9 Missions of the checkout the directory is numbered and the record is
  not (`012-documentation-mission` records `documentation-mission`; also 013, 055 and 057 to 062). Core's resolver
  reads the directory name. The first build of this increment read the recorded handle only and answered nothing
  to `012-documentation-mission` and to `012`; the review of that build found it. The service now answers to both
  names: for each of these 9, the identity, the directory name, the name without its number and the number got the
  same answer from both. (Their 12-character starts are among the 835 above, and seven of them start `01KN2371`.) The
  level it reports differs: asked
  `documentation-mission`, the service says `handle` where Core matched at its fourth level.
- Levels were not compared, only identities.

## What this run does not show

- **Constructed cases that no Mission in this repository has.** Because an undertaking answers to two names, and the
  first level that names anything decides:
  - Undertaking X in directory `012-foo` records `foo`; undertaking Z is in directory `013-foo`. Asked `foo`, Core
    refuses (two candidates at its fourth level); the service names X alone, as `handle`. A consumer that moves from
    Core's resolver would resolve where Core refused.
  - X in directory `012-doc` records `doc`; Y is in directory `doc`. Asked `doc`, Core resolves Y; the service
    names both.
  - X in directory `foo` records `012-foo-recorded`. Asked `012`, Core finds nothing; the service names X.
  - A name of 9 to 25 characters of `0-9A-Z` only is found by Core as a name and never by the service.
  - A name that is three digits and a hyphen with nothing after it answers to its number in Core, not in the service.

  The first is the one to settle before a Core caller moves: either the consumer treats a `handle` answer that came
  from a recorded name as Core does, or the service stops answering to recorded names that differ from the
  directory's. It was found in review of this increment, by reading the two ladders and probing them with made-up
  records; this run does not exercise it.
- Handles a person might type that are none of the seven forms: other lengths of identity start, other casing.
- Core's other lookups. Operation Left Luggage counted six families; this compares one, the resolver's ladder. In
  particular `branch_only_mission_metas`, which reads `kitty/mission-*` branches, was not compared.
- A checkout on another branch, a repository with unreadable refs, a bare repository, Windows.
- Time and memory. The run took about ten seconds for 4,318 requests after the service's first index; nothing was
  measured with care.
- The 11 extra undertakings under `01KN2371` were not looked up one by one.

## Repeating it

Build the service, start it on a clone, run the command above, stop the service (`POST /api/v1/shutdown`, or
`SIGTERM`). The tool starts and stops nothing and never prints the token. Counts will differ on another commit or
with other branches fetched.
