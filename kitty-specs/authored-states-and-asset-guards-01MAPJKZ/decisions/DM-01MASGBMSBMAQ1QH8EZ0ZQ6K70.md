# Decision Moment `01MASGBMSBMAQ1QH8EZ0ZQ6K70`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `plan.events.read-service-launcher`
- **Input key:** `read_service_launcher`
- **Status:** `resolved`
- **Created:** `2026-12-26T15:43:53.131323+00:00`
- **Resolved:** `2026-12-26T15:44:33.168374+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

The Events read service has no launcher contract (no state dir, endpoint file, lock, token, idle timeout or shutdown), unlike the write service. Who defines the read service's launcher contract?

## Options

- Ask Events for 13.0.0
- Core designs discovery itself

## Final answer

Ask Events for 13.0.0

## Rationale

Operator, first-hand via AskUserQuestion, 26 Dec 2026: filed as spec-kitty-events #434; WP05/WP06 consume the read service's launcher contract from #434 (state dir, endpoint.json, lock, token, idle timeout, stop), mirroring the write service; an external gate item.

## Change log

- `2026-12-26T15:43:53.131323+00:00` - opened
- `2026-12-26T15:44:33.168374+00:00` - resolved (final_answer="Ask Events for 13.0.0")
