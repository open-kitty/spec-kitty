# Decision Moment `01MAYH71GDHQJ4HCEY6YJ5GJ8P`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `pr1_history_cleanup`
- **Input key:** `pr1_history_cleanup`
- **Status:** `resolved`
- **Created:** `2026-12-28T14:35:03.053770+00:00`
- **Resolved:** `2026-12-28T14:35:07.469232+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

May the Core Lander rewrite #8626's history at landing, so the approval-stamp commits are not ancestors on main?

## Options

- Keep the merges as reviewed
- Clean history at landing; #8626 review supersedes the SHA-keyed record

## Final answer

Clean history at landing; #8626 review supersedes the SHA-keyed record

## Rationale

Operator ruling 28 Dec (relayed by the Root Dispatcher, confirmed first-hand): the Core Lander cleans #8626's history fully at landing (rebase/squash, tree verified unchanged). The approval-stamp commits of WP01-04, WP11 and WP16-18 will not be ancestors on main; #8626's own review supersedes that SHA-keyed record. S1b-alpha does not push to #8626 after handover; #8627, #8628 and #8630 are rebased onto main after it lands. Evidence for the Custodian Lab's Q1: approval keyed to commit identity does not survive a history rewrite, and the Operator chose review of the integrated result over preserving it.

## Change log

- `2026-12-28T14:35:03.053770+00:00` - opened
- `2026-12-28T14:35:07.469232+00:00` - resolved (final_answer="Clean history at landing; #8626 review supersedes the SHA-keyed record")
