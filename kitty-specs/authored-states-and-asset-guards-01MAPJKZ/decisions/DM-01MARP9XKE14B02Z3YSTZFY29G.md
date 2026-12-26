# Decision Moment `01MARP9XKE14B02Z3YSTZFY29G`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `plan.authority.force`
- **Input key:** `authority_force_bypass`
- **Status:** `resolved`
- **Created:** `2026-12-26T08:08:33.646055+00:00`
- **Resolved:** `2026-12-26T08:08:44.950061+00:00`
- **Resolved by:** `operator`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

A forced move (--force, or a Core-forced rollback) crosses an edge that requires authority. Should force bypass the authority check?

## Options

- Force doesn't bypass (Recommended)
- Force bypasses authority
- Other

## Final answer

Force doesn't bypass (Recommended): force bridges guards, not the decision's authority (ADR-0097 decision 5).

## Rationale

Operator ruling, 26 Dec 2026, in the Operator's question dialog (relayed by the coordinator session). Under the 'Never block for now' ruling it bites only where a resolver answers, today a test-registered one.

## Change log

- `2026-12-26T08:08:33.646055+00:00` - opened
- `2026-12-26T08:08:44.950061+00:00` - resolved (final_answer="Force doesn't bypass (Recommended): force bridges guards, not the decision's authority (ADR-0097 decision 5).")
