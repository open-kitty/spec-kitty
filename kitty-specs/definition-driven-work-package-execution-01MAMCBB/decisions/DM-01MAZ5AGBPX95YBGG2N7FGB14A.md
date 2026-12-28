# Decision Moment `01MAZ5AGBPX95YBGG2N7FGB14A`

- **Mission:** `definition-driven-work-package-execution-01MAMCBB`
- **Origin flow:** `plan`
- **Slot key:** `plan.s4.transition_action_order`
- **Input key:** `transition_action_order`
- **Status:** `resolved`
- **Created:** `2026-12-28T20:26:28.086096+00:00`
- **Resolved:** `2026-12-28T20:26:32.402725+00:00`
- **Resolved by:** `operator`
- **Opened by:** `claude`
- **Other answer:** `true`

## Question

When do a transition's actions run relative to recording the move, and what happens when one fails (ADR-0096 is silent)?

## Options

- Actions first, then record
- Record, then actions
- Ask the Lab first

## Final answer

Accept, with explicit partial-failure semantics: 1 evaluate guards; 2 establish that the authored actions are executable; 3 execute them in authored order; 4 record their actual outcomes; 5 record the progression only once all required actions succeeded. An earlier success beside a later failure keeps its evidence beside the refused progression. An unchanged lifecycle state does not imply an unchanged world; recovery recognises what already occurred (land) rather than executing it again. No general transaction, compensation or orchestration framework (Operator, first-hand via AskUserQuestion, 28 Dec 2026).

## Rationale

Authorisation permits execution; successful execution permits recording the progression.

## Change log

- `2026-12-28T20:26:28.086096+00:00` - opened
- `2026-12-28T20:26:32.402725+00:00` - resolved (final_answer="Accept, with explicit partial-failure semantics: 1 evaluate guards; 2 establish that the authored actions are executable; 3 execute them in authored order; 4 record their actual outcomes; 5 record the progression only once all required actions succeeded. An earlier success beside a later failure keeps its evidence beside the refused progression. An unchanged lifecycle state does not imply an unchanged world; recovery recognises what already occurred (land) rather than executing it again. No general transaction, compensation or orchestration framework (Operator, first-hand via AskUserQuestion, 28 Dec 2026).")
