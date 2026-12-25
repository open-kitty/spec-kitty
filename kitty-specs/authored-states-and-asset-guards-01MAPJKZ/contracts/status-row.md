# Status row contract (S1b-α)

- Rows conform to Events 13 `lane.transitioned.v2` (`spec_kitty_events.diary.StatusEvent`).
- They are written through the Events write service's released client, never appended by Core.
- See data-model.md for the fields and the `definition` mapping.
- Core reads the log through `spec_kitty_events.diary.parse_diary` / `reduce_parsed`:
  - `Events12LogError` becomes `MISSION_CLOSED_EVENTS_12`;
  - a non-empty `anomalies` becomes `STATUS_LOG_DISCONTINUOUS`.
