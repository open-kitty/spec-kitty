# Decision Moment `01MASVE6ABTG14NRCDNFDK1V94`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `terminal-reopen`
- **Input key:** `terminal-reopen`
- **Status:** `resolved`
- **Created:** `2026-12-26T18:57:30.955345+00:00`
- **Resolved:** `2026-12-26T18:57:41.600095+00:00`
- **Opened by:** `claude`
- **Other answer:** `true`

## Question

The #531 implementer authored the withdrawal edge (for_review -> in_progress, withdraw, authority operator, guard review-ref) but not done -> planned or canceled -> planned: both done and canceled are terminal: true, and the packs schema defines terminal as 'no transition leaves it'. Reopening a terminal state needs its own design decision. How should we proceed?

## Options

_(none)_

## Final answer

terminal means terminal, a reopen can go from "accepted" to planned if there is good reason to, and on operator authority

## Rationale

Operator, first-hand via AskUserQuestion, 26 Dec 2026; narrows DM 01MASTTMMYDYFRQFSMWGHN0QE3: done and canceled are terminal and no move leaves them, forced or authored; the only reopen is an authored edge from the accepting state to planned (approved -> planned), on operator authority, with a reason; Open Packs #531 carries it beside the withdrawal edge (184c4c2c)

## Change log

- `2026-12-26T18:57:30.955345+00:00` - opened
- `2026-12-26T18:57:41.600095+00:00` - resolved (final_answer="terminal means terminal, a reopen can go from "accepted" to planned if there is good reason to, and on operator authority")
