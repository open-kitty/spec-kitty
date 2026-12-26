# Data model: Authored states and asset guards (S1b-α)

## Work-package status row (Events 13, `lane.transitioned.v2`)

| Field | Type | Rule |
|---|---|---|
| `event_id` | ULID string | minted by the write service and returned in the ack (#418); Core sends none (a row carrying one is `REQUEST_MALFORMED`) |
| `wp_id` | string | required |
| `from_lane` | authored state name, or `null` | `null` only on a Work Package's first row; otherwise the state held when the move was decided |
| `to_lane` | authored state name | a state of the recorded lifecycle |
| `definition` | `{lifecycle_id, definition_ref, revision}` | the recorded lifecycle id; the Mission Type id; `sha256:<digest>` of the recorded definition (research R-2) |
| `at`, `actor`, `force`, `execution_mode` | as today | `force` requires `actor` and `reason` (FR-009). `at` is RFC 3339, at most 5 minutes ahead of the service clock. Read back, the actor is served as `{tool, role, profile}`, with no model (FR-020) |
| `reason`, `review_ref`, `evidence`, `review_result`, `policy_metadata`, `mission_slug`, `mission_id` | optional | as today |
| `authority` | `{kind, basis, source?}` | optional, from Events 13.0.0 (spec-kitty-events #429; FR-019, written by WP05). `kind`: the role token the edge or step declares; `basis`: `asserted` or `verified`; `source`: the activation's `authoritySource.uri`, only when verified. Absent when no authority is required. Until 13.0.0 is adopted, Core does not write it |

Invariants:
- Rows are written only by the Events write service (FR-001).
- A Mission whose `meta.json` has no `status_ledger` marker was made before S1b: it is closed and refused (FR-004). The services never read its `kitty-specs/` logs; they answer it `404`, never `EVENTS_12_LOG`.
- A marked Mission the read service answers `404` for has its ledger storage missing from this clone: refused `MISSION_LEDGER_MISSING` (FR-004).
- A ledger the service answers `EVENTS_12_LOG` for (definition-less rows put in its storage by hand) is refused like a closed Mission.
- A row the fold reports as an anomaly refuses the read (research R-3).

## Mission `meta.json`: the status-ledger marker (FR-004)

| Field | Type | Rule |
|---|---|---|
| `status_ledger` | string, `"events-13"` | written once at `agent mission create` by this Core (WP05), beside the other create-time fields; never written into an existing Mission (C-002). Absent: the Mission was made before S1b and is closed. |

## Lifecycle transition (recorded)

What S1b-α reads on a work-package lifecycle edge:

| Field | Type | Rule |
|---|---|---|
| `from`, `to`, `event`, `guard` | as S1 | unchanged |
| `on_transition` | list of actions | each exactly one of `executor_action: <id>` (optional `config`), `run: {asset, config?}` or `emit`; authored order kept. **Recorded, not executed** (FR-016; execution is S4) |
| `authority` | role token | the kind of authority taking the edge requires (Charter packs rc.7; `generic` refused). Never a holder (FR-017) |

A `"*"` or list `from` carries `on_transition` and `authority` onto every edge it expands to. A step's `role` is also an authority kind (FR-017); its shape is unchanged.

## Authority source

- `ActivationConfig.authoritySource {uri}`, read from the Charter activation through the provider seam (FR-018). Absent means no source.
- Resolved only through a resolver registered for the URI's scheme. Core registers none, so a named source is unavailable, which for now is reported and does not block.
- Decision per move: `asserted` (no source; or a named source with no resolver or no answer, reported with the notice `AUTHORITY_SOURCE_UNAVAILABLE`), `verified` (the source says the actor holds the kind), `AUTHORITY_NOT_HELD` (refused: it says the actor does not; only a resolver produces it, so today only a test-registered one). The basis stays `asserted` / `verified`; that a named source could not be queried lives in the notice, not in a row field (the row shape is Events #429's). Not blocking is transitional, retired with the first real resolver (Decision Moment 01MARP9T6N420K2ANDKEMJ41ED).

## Recorded definition (`kitty-specs/<mission>/mission-type/`)

Additions to what S1 records:
- `assets/`: the asset files the definition's guards name (`implemented_by: asset:<id>`), with each asset's sidecar (`executable: {runtime, min_version, entry, args}`).
- The execution grant, in `provenance.yaml`:

| Field | Type | Meaning |
|---|---|---|
| `execution_grant.granted` | bool | whether the project allowed this pack's code to run |
| `execution_grant.scope` | `{pack, revision}` | what the grant covers; a Charter-served pack's revision is the served one |
| `execution_grant.by` | `supply_flag` or `project_grant` | `--trust-assets` at supply, or a grant the project recorded for a Charter-served pack |
| `execution_grant.at`, `.actor` | string | when and by whom |

The fingerprint covers `assets/` and the grant, so an edited asset or grant makes the record unreadable (`frozen_definition`).

## Guard evaluation

- **Input**: `guard-1.input` (Charter `contract-packs-v0.1.0-rc.6`, unchanged in rc.7): `interface`, `definition` (the guard, the Mission Type, `from`, `to`, `event`, and the lifecycle or step), `config` and `parameters`.
- **Execution facts → `parameters`**: Core's published, generic set:
  - `repository_root`
  - `mission_directory`
  - `work_package_id`
  - `workspace`

  A fact Core does not have is left out.
- **Outcome**: exactly one of the following. Only `passed` admits the move.

| Outcome | When |
|---|---|
| `passed` | verdict `pass`, exit 0 |
| `failed` | verdict `fail`, exit 1 (findings shown) |
| `unavailable` | exit 2, another exit code, timeout, crash, malformed or oversize output, missing asset or runtime below `min_version` |
| `unauthorised` | no execution grant; the guard did not run |

`on_indeterminate` applies to `unavailable` only. It never applies to `unauthorised`, which is refused at load (Charter ADR-0054 decision 7).

## Mission without Work Packages

A recorded definition with no `work_package_lifecycle`:
- writes no work-package rows;
- refuses `move-task` and `finalize-tasks` with a named code (`MISSION_HAS_NO_WORK_PACKAGES`);
- runs on its own step transitions.

If such a definition declares Work Package moves, it is refused at supply (`WORK_PACKAGE_LIFECYCLE_MISSING`).
