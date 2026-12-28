# Decision Moment `01MAYAXY5PNMD09EMT5TTF0YDT`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `assurance_necessity`
- **Input key:** `assurance_necessity`
- **Status:** `resolved`
- **Created:** `2026-12-28T12:45:13.270910+00:00`
- **Resolved:** `2026-12-28T12:45:17.947198+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

When an authored-definition change makes incidental assertions (goldens, inventories) drift, regenerate them or challenge them?

## Options

- Regenerate and keep
- Establish the guarantee first; retire or narrow

## Final answer

Establish the guarantee first; retire or narrow

## Rationale

Operator ruling 28 Dec on #8626: challenge the Mission-create goldens and the manually maintained CLI command inventory instead of regenerating them. Retire what has no independent utility, narrow what is justified to the actual guarantee, introduce no replacement snapshot framework or inventory. A citation such as FR-007 in an entry does not by itself show the check protects FR-007. Do not delay #8626 or the five-PR cutover; targeted assessment alongside or right after landing; no separate undertaking, no deletion quota, no new release prerequisites. Successor-behaviour questions (evidence preservation across decomposition changes, administrative artefacts in incremental incorporation, definition evolution vs incidental assertions, guidance that preserves inherited checks, methodology vs Core-imposed constraints) go to the execution-domain investigation and Crossroads work.

## Change log

- `2026-12-28T12:45:13.270910+00:00` - opened
- `2026-12-28T12:45:17.947198+00:00` - resolved (final_answer="Establish the guarantee first; retire or narrow")
