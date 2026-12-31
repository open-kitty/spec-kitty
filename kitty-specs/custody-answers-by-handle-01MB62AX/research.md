# Discovery: custody answers by handle

Recorded 2026-12-31, Core `main` at `10c3ea6b9f`, released spec-kitty 4.0.0rc10, Charter 0.3.0 (activation `spec-kitty`).

## Why this work

The undertaking custody service (`execution-service/`, contract 0.3.0, merged in #8749) answers by full identity
only: `GET /undertakings/{undertakingId}` takes the 26-character `mission_id`. People, agents and Core's own commands
name a Mission by a *handle*: the `mid8`, the slug, the slug without its decorations. Core resolves that handle with a
walk of `kitty-specs/` in the checked-out branch (`src/specify_cli/context/mission_resolver.py`).

`execution-service/docs/next-extractions.md` names lookup by identity, handle resolution included, as the first read
to move from Core to the service (step 2). Until the service can answer "which undertaking does this handle name?",
no caller of the Python walk can move, and the service stays a further family of lookup beside the six that Operation
Left Luggage counted.

## Direction consulted

- Wayfinder, design page *execution domain decomposition and undertaking custody* (candidate design; the direction in
  it is decided): Core's CLI is a consumer of the service; capabilities are extracted step by step; "extract
  responsibilities, not merely code"; a hypothesis to test is that "Core's CLI can be served through the same contract
  as any other consumer", refuted if "the CLI needs a path, a shortcut or a decision that the contract does not offer".
- Wayfinder open decisions ES-3 (who starts the service, how a caller finds it, what works offline) and ES-8 (how far
  work depends on the service) are **open**. This Mission does not decide them.
- Retirement order (Architect's clarifications of 29 December 2026): a competing mechanism goes before the transfer or
  together with it. Nothing is retired here, because nothing is transferred yet (see "Out of reach").

## Decisions

1. **Extend the service, move no Core caller.** Core cannot start the service: step 1 of `next-extractions.md` needs a
   released, pinned artefact, and no `custody-v*` release exists (the release is the Operator's, and waits for a
   consumer to have read the contract). Who starts the service is ES-3. So this Mission adds the capability to the
   contract and the service, and shows with evidence how its answers compare with Core's resolver.
2. **A handle query on the listing**, `GET /undertakings?handle=<text>`, not a new resource. It answers with the
   undertakings the handle names: none, one or several. Several is an answer, not an error: the consumer decides what
   ambiguity means for it (Core refuses; a viewer may offer a choice).
3. **The ladder is Core's**, so that Core can become a consumer without keeping a second resolver: full identity;
   identity prefix; recorded handle; the handle without its own `-<mid8>` tail and without a leading `NNN-`; the
   number alone. The first level that names anything answers. The answer says which level it was.
4. **Answers come from refs, not from a checkout.** A Mission that only a branch holds is found. This is the intended
   difference from Core's walk, and the parity evidence must show it as such.

## Evidence

- Core's ladder: `src/specify_cli/context/mission_resolver.py::_resolve_from_index` (five levels, fail closed on
  several matches, fall through on none).
- The service's index: `Custody.Snapshot.states` holds, by identity, every state of every branch tip with the
  undertaking's own record (`UndertakingRecord.handle`). A handle query is a read of that index.
- The only Core reader of Missions held by branches alone is `branch_only_mission_metas`
  (`missions/_read_path_resolver.py`), used by `doctor` (`cli/commands/_coordination_doctor.py`).

## Open questions

- **For the Operator / Architect, not for this Mission:** ES-3 and ES-8, and a first `custody-v*` release. Without
  them step 2 of the extraction cannot complete.
- **For specify:** whether an identity prefix shorter or longer than eight characters is accepted. Core accepts
  exactly eight.
- **For plan:** an undertaking can record different handles on different branches. Which handles count for a match.

## Out of reach

Moving `doctor`'s branch-only discovery, or the CLI's selector, to the service; retiring the Python walk; pinning or
launching the service from Core.
