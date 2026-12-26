# Decision Moment `01MASSCCSRCQKT99VHETGTQFJZ`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `review-independence-interim`
- **Input key:** `review-independence-interim`
- **Status:** `resolved`
- **Created:** `2026-12-26T18:21:34.904941+00:00`
- **Resolved:** `2026-12-26T18:21:38.322087+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

Review independence (REVIEW_NOT_INDEPENDENT; the Operator's rule: roles differ AND profile or tool differs, DM 01MASHG67RP3Y482Z5EJ4J2HHD) is governance and belongs in an authored guard on the approving edge. That needs a new built-in guard (Charter allows six today), and Open Packs v0.5.0 declares none, so dropping Core's check now would reopen #6715 (self-approve, exit 0). What should happen meanwhile?

## Options

- Guard upstream; Core keeps until then (Recommended)
- Other

## Final answer

Guard upstream; Core keeps until then (Recommended)

## Rationale

Operator, first-hand via AskUserQuestion, 26 Dec 2026; guarantee-review squad (architect-alphonso, analyst-annie, reviewer-renata opposed). Upstream: Charter https://github.com/open-kitty/spec-kitty-charter/issues/897 (a built-in independence guard with a configurable separation rule) and Open Packs https://github.com/open-kitty/open-packs/issues/531 (that guard on every approving edge). Core keeps REVIEW_NOT_INDEPENDENT with the rule of DM 01MASHG67 as an interim check, retired once a recorded definition declares the guard (WP06 T032, T106). The opposed lens found a hand-off gap: the check compared the approver with the single implementer slot, so A claims, B implements, B reviews could pass; the interim check now reads every implementer actor of the review cycle from served history. The ReviewerSelfApproval record and its warning stay with the interim check and retire with it.

## Change log

- `2026-12-26T18:21:34.904941+00:00` - opened
- `2026-12-26T18:21:38.322087+00:00` - resolved (final_answer="Guard upstream; Core keeps until then (Recommended)")
