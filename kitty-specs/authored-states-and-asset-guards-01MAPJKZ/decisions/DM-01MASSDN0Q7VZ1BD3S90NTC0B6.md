# Decision Moment `01MASSDN0Q7VZ1BD3S90NTC0B6`

- **Mission:** `authored-states-and-asset-guards-01MAPJKZ`
- **Origin flow:** `plan`
- **Slot key:** `upstream-guard-issues`
- **Input key:** `upstream-guard-issues`
- **Status:** `resolved`
- **Created:** `2026-12-26T18:22:16.087433+00:00`
- **Resolved:** `2026-12-26T18:22:19.187065+00:00`
- **Opened by:** `claude`
- **Other answer:** `false`

## Question

Open Packs v0.5.0's built-in guards still hard-code incumbent state names: dependency-ready means 'approved or done', and review-approved means 'out of in_review'. Moving rules into these built-ins only relocates the hardcoding. File upstream issues (Charter/Open Packs) so built-in guards read declared outcomes or guard config, together with the independence guard and implementation-ready on approving edges?

## Options

- File upstream issues (Recommended)
- Do not file

## Final answer

File upstream issues (Recommended)

## Rationale

Operator, first-hand via AskUserQuestion, 26 Dec 2026; guarantee-review squad (architect-alphonso, analyst-annie, reviewer-renata opposed). Filed 26 Dec 2026: Charter https://github.com/open-kitty/spec-kitty-charter/issues/897 (a built-in review-independence guard, configurable separation rule, input covering every implementer of the review cycle) and Open Packs https://github.com/open-kitty/open-packs/issues/531 (implementation-ready and the independence guard on every approving edge; dependency-ready and review-approved made name-free). Recorded in the issue matrix as deferred-with-followup against WP06, which carries the interim checks they retire.

## Change log

- `2026-12-26T18:22:16.087433+00:00` - opened
- `2026-12-26T18:22:19.187065+00:00` - resolved (final_answer="File upstream issues (Recommended)")
