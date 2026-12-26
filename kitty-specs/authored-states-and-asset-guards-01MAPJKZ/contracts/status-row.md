# Status row contract (S1b-α)

- Rows conform to Events 13 `lane.transitioned.v2`.
- They are written only through the Events write service's released client, addressed by Mission identity. They are read only through the read service's released client (`GET /missions/{id}`, `/missions/{id}/work-packages/{wp}/history`, `/missions/{id}/history`).
- Core never parses a status ledger and never addresses its file or location (spec FR-001, C-008).
- See data-model.md for the fields and the `definition` mapping.
- Missions with no ledger (FR-004; Decision Moment 01MASHVV1J2M2XNFXT3SX6YT70, superseding 01MASGBXV8RNGBYRT2MYCZR486): before any status read or write, Core reads the Mission through the read service. Only `agent mission create` starts a ledger (its `MissionCreated` row); the write service creates a ledger on its first write (`contracts/mission-write/LAUNCHER.md:67`), so no other write may reach a Mission the service holds no ledger for.
- Read error mapping (every route takes `mission_id` alone; no `missionDirectory`):
  - `404 not_found` → `MISSION_LEDGER_NOT_FOUND` (a Mission made before S1b, since the services never read `kitty-specs/`, or its `kitty-events/` storage is not in this checkout; Core does not tell them apart);
  - **a `404` never reads as empty**: never an empty `MissionOverview`, zero Work Packages or an empty history (negative test, WP06);
  - 422 `EVENTS_12_LOG` (history routes, scoped stream) or `ledger: events_12` on the overview (answered 200), only from storage edited by hand → `MISSION_LEDGER_NOT_FOUND`;
  - a served `discontinuous` anomaly → `STATUS_LOG_DISCONTINUOUS`; the other anomaly reasons are reported by name;
  - 500 → a named failure, never an empty Mission.
- Write refusal mapping (route on `code`, never on status): 409 `TRANSITION_REJECTED` `stale_from_lane` → a named refusal, re-read and decide again; 409 `EVENTS_12_LOG` (→ `MISSION_LEDGER_NOT_FOUND`), `LEDGER_UNPARSEABLE`, `STATUS_LOCK_HELD`; 404 `MISSION_NOT_FOUND` (a foreign row); 422 `IDEMPOTENCY_KEY_REUSED`; 503 `SERVICE_BUSY` / `SERVICE_DRAINING` (re-read `endpoint.json`; a retry under the same key is safe). A replay is recognised only for byte-identical rows, `at` included.
- Served actor: `{tool, role, profile}`, with no model. Review independence read through the service compares on that basis (FR-020, Decision Moment 01MASGBS5MJAZFXC1VDHY892CD).
- Reaching the read service follows the launcher contract Events is asked for in 13.0.0 (spec-kitty-events #434); the write service follows `contracts/mission-write/LAUNCHER.md`.
- Authority record (FR-019): an optional `authority {kind, basis, source?}` member, from Events 13.0.0 (spec-kitty-events #429). Core writes it when it adopts 13.0.0 (WP05); until 13.0.0 is adopted, the move's output carries it and the row does not.
