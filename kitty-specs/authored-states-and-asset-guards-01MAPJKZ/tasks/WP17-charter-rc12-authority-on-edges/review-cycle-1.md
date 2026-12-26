---
affected_files: []
cycle_number: 1
mission_slug: authored-states-and-asset-guards-01MAPJKZ
reproduction_command:
reviewed_at: '2026-12-26T10:34:10Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP17
---

# WP17 review, cycle 1 (reviewer-renata): changes requested

Review range 9c90655bcaca..a17fc41b2454, the full diff including the 24 out-of-map paths.

## What holds (verified first-hand)

- Supply chain. The client wheel sha256 `5074e12b…d293` equals the release asset digest on
  `contract-charter-v0.2.0-rc.12` and the index `#sha256`. The jar sha256 `55365a55…44d9` equals
  `service-v0.1.0-rc.12`. Both tags, and `contract-packs-v0.1.0-rc.7`, are at 96419b4. All five vendored
  fixtures match the files upstream at that tag. The hand-edited `uv.lock` is consistent: the version, URL
  and hash match, the specifier matches `pyproject.toml`, and the dependency list matches the rc12
  wheel's `Requires-Dist`. The six-line diff contains no other drift. `uv lock --check`,
  `uv sync --frozen --all-extras --check` and `check_shared_package_drift.py` all pass.
- The decision function, the "Never block for now" notice, the provider gap (its `CHARTER_*` code as a
  notice), and "force does not bypass" are all correct. Mutation checks show that the tests catch:
  force bypass, refusing on an unqueryable source, refusing on a resolver's no-answer, refusing on a
  provider gap, a batch decided only on its first member, the flat single door's call removed, the
  `next` step gate removed, and the `agent action review` step-role call removed.
- The contract bump 3.3.0 → 3.4.0 follows the 3.1.0 (`governance_gap`) precedent for an additive `next`
  field.
- Refusing an rc.10 service is the existing exact-contract rule applied to rc.12 (C-003), so it is
  intended. No `src/`, test, CI or pin file still assumes rc.10. The user docs are WP12's (its "Carry from
  WP17" note), which is acceptable.

## Issues

### 1. The step role is decided on a resume that makes no move (spec deviation)

`refuse_without_step_authority` runs on every `agent action implement/review` invocation
(`workflow.py` ~1822 and ~2704), before the workspace is resolved, including a resume of a WP that is
already in flight, where no move is made. The spec ties a step's `role` to the step's decisions:
FR-017 says "a step that moves a Work Package across an edge is under both"; research R-10 says the role
covers "an explicit transition and the implicit move to the next step"; T083.2 says "At the moves
`agent action implement/review` make for a step's `work_package_moves`". A resume takes no decision, so
today it prints `Authority 'implementer' for step 'implement': asserted` for a decision that was not
taken. Under a resolver (the first real one), it would refuse a resume that writes nothing.

**Fix:** decide the step's role only when the invocation will make the step's move (the claim for
`implement`, the `for_review -> in_review` claim for `review`). Either keep the up-front check but
skip it when no move follows, or carry the step requirement into the door request, so that step role
and edge authority are decided together and the refusal names which one failed. Add a test: a resume
under a resolver that answers "does not hold" is not refused and prints no authority line.

### 2. The two transactional doors' authority calls are unverified

The coordination-topology path (`lanes_with_coord`, the settled topology for any Mission with more
than two WPs, this Mission included) goes through
`coordination/status_transition.py::emit_status_transition_transactional` (~1711) and
`emit_status_transition_batch_transactional` (~2011). No test reaches either call:

- With the `_decide_authority` call removed from the transactional single door, all 12 new tests
  pass (the #4899 fixture has no coordination topology, so `move-task` falls back to the flat door).
- With it removed from the transactional batch door, `test_a_batch_with_one_refused_edge_writes_nothing[transactional]`
  still passes: it is refused by the fallback, not by the door its id names.

**Fix:** drive at least one refusal (`AUTHORITY_NOT_HELD`, nothing written) through a Mission whose status
surface is a coordination branch, so that each transactional door's own call is the one that decides.
Fix the `[transactional]` batch case so that it fails without its door's call, or rename it to say
what it covers. Confirm by removing each call and seeing the test fail.

### 3. The orchestrator-api contract ledger is not updated (small)

`docs/api/orchestrator-api.md` still says `CONTRACT_VERSION: 3.3.0` and has no `3.4.0` entry. Every
earlier bump added one (3.1.0 is the precedent for an additive `next` field). Its `next` section does
not mention `data.authority` or the `blocked` refusal's `error_code: AUTHORITY_NOT_HELD`. This doc is
not in WP12's list, so it belongs here.

### 4. The dead-symbol allowlist entry is in the wrong category, with no owner (small)

`specify_cli.core.authority.resolver_registered` is added under `widened_grandfathered_470`, which is
for pre-existing debt the #470 walk surfaced ("only exists to keep the widened gate from failing on
debt it did not create"). This entry is new, and justified by the Operator's "Port, no resolver"
ruling. The Allowlist Policy (b) requires an owner and an ending condition: the note gives the
condition but no owner. Put it in its own category, shaped like
`category_c_write_service_client_6675` (a port with no adapter bound), naming the ruling, the owner
(this Mission, or the follow-up that ships the first resolver) and its end ("burns down with the
first real resolver").

## Non-blocking notes (no change required)

- `refuse_without_step_authority` passes `agent or "unknown"` to the resolver, a label Core made up.
  Consider not deciding, or reporting, when no agent is named.
- With the provider down, `implement` makes two Charter calls (the consultation, then `getActivation`),
  so two timeouts. This is acceptable for now; say so if it is intentional.
- `_served_action` was tightened (one member per kind). This is outside T080/T081, but it is tested and
  recorded in the history. It is fine.
- No test asserts that the authority decision happens before any lock, as WP04's lock-watch does for
  guards. The ordering is evident from the code.

## Tests run by the reviewer (lane .venv, after `uv sync --frozen --all-extras`)

- New and changed test files (`test_authority_on_edges`, `test_step_role_authority`,
  `test_charter_provider`, `test_lifecycle_definition`, `test_transition_actions_recorded`,
  `test_contract_version`): 150 passed
- `tests/next tests/status tests/core`: 4297 passed, 14 skipped
- Architectural gates `test_layer_rules`, `test_pyproject_shape`, `test_shared_package_boundary`,
  `test_no_legacy_terminology`, plus `tests/docs/test_orchestrator_api_verb_doc_presence.py` and
  `tests/contract/test_orchestrator_api.py`: 306 passed
- `test_no_dead_symbols`, `test_dead_symbol_allowlist_contract`, `test_retired_charter_vocabulary`,
  `test_charter_sole_door_*`, `test_events_cutover_absent`: 131 passed
- `make test-fast`: 3114 passed, 9 skipped
- ruff and ruff format: clean. mypy: 6 `no-any-return` errors, the same 6 as at base.
