# Decision Moment `01MAZ5A7E2ANAPY0Z7PHYRTFT0`

- **Mission:** `definition-driven-work-package-execution-01MAMCBB`
- **Origin flow:** `plan`
- **Slot key:** `plan.s4.land_execution_boundary`
- **Input key:** `land_execution_boundary`
- **Status:** `resolved`
- **Created:** `2026-12-28T20:26:18.946926+00:00`
- **Resolved:** `2026-12-28T20:26:23.507103+00:00`
- **Resolved by:** `operator`
- **Opened by:** `claude`
- **Other answer:** `true`

## Question

How does Core execute a Work Package edge's executor_action land while one consolidation lands the whole Mission and SA-1 is open?

## Options

- Consolidate executes it
- The move lands that WP
- Wait for SA-1

## Final answer

Accept as an interim implementation: consolidation remains the incorporation boundary; Core executes the authored land actions of the edges it traverses during consolidation. Action ownership is the transition's, the execution boundary is consolidation, incorporation granularity stays unresolved under SA-1. Executing several authored land actions through one incorporation does not imply several independent landings. Core derives the landing obligation from the supplied lifecycle and never hard-codes approved -> done (Operator, first-hand via AskUserQuestion, 28 Dec 2026).

## Rationale

Keeps SA-1 open rather than settling it by implementation precedent.

## Change log

- `2026-12-28T20:26:18.946926+00:00` - opened
- `2026-12-28T20:26:23.507103+00:00` - resolved (final_answer="Accept as an interim implementation: consolidation remains the incorporation boundary; Core executes the authored land actions of the edges it traverses during consolidation. Action ownership is the transition's, the execution boundary is consolidation, incorporation granularity stays unresolved under SA-1. Executing several authored land actions through one incorporation does not imply several independent landings. Core derives the landing obligation from the supplied lifecycle and never hard-codes approved -> done (Operator, first-hand via AskUserQuestion, 28 Dec 2026).")
