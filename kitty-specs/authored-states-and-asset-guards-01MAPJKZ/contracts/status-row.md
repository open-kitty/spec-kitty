# Status row contract (S1b-α)

- Rows conform to Events 13 `lane.transitioned.v2`.
- They are written only through the Events write service's released client, addressed by Mission identity. They are read only through the read service's released client (`GET /missions/{id}`, `/missions/{id}/work-packages/{wp}/history`, `/missions/{id}/history`).
- Core never parses a status ledger and never addresses its file or location (spec FR-001, C-008).
- See data-model.md for the fields and the `definition` mapping.
- Error mapping:
  - 422 `EVENTS_12_LOG` → `MISSION_CLOSED_EVENTS_12`;
  - anomalies served in a Work Package's history → `STATUS_LOG_DISCONTINUOUS`;
  - 409 `stale_from_lane` → a named refusal: re-read and decide again.
