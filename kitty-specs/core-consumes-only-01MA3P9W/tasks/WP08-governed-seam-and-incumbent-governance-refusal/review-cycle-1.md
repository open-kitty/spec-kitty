---
affected_files: []
cycle_number: 1
mission_slug: core-consumes-only-01MA3P9W
reproduction_command:
reviewed_at: '2026-12-20T22:04:36Z'
reviewer_agent: claude::reviewer-renata
wp_id: WP08
---

# WP08 review feedback (reviewer-renata), cycle 1

**Verdict: changes requested.** There is one blocking item, and it is small. The #8334 port, T046, FR-020 and the retirements otherwise hold up (see "Verified" below).

Reviewed range: WP08's own commits, `7606416a9e..48200b00a3`, reviewed by hand. The tool's recorded range (`4694f0bd..48200b00a3`) was narrowed by an owned-files pathspec that leaves out the tests, `analysis_report.py`, `report_transaction.py`, `charter_provider.py` and the docs. The lane tip is now `d4d47f27b4`, the tool's merge of the mission branch at claim, which touches only `kitty-specs/` files. It has been pushed.

## Blocking

### B1: two new tests only pass when the Charter client is missing from the test environment

- `tests/core/test_governance_provider.py::test_the_profile_read_reports_each_provider_situation`, around line 268: `assert isinstance(missing, gp.Unavailable) and missing.code is gp.UnavailableCode.CLIENT_MISSING`.
- `tests/integration/test_governed_seam.py::test_profile_show_names_an_unavailable_or_refusing_provider`, line 270: `assert unreachable.exit_code == 1 and "Error (CHARTER_CLIENT_MISSING)" in unreachable.output`. The test's own comment says "no Charter client in this installation".

Both tests read the real environment to get the "client missing" outcome. The closeout rebase brings in the `charter` extra (ruling "At closeout rebase"). On main, `make dev-setup` and the CI warmup action (`.github/actions/warmup/action.yml:142`) both run `uv sync --frozen --all-extras`, so the extra will be installed in dev and CI. From then on these two assertions see `CHARTER_NOT_CONFIGURED` and go red.

I reproduced this with an empty importable `openkitty_charter_client` stub on `PYTHONPATH`, which is not an install. Running the governance test set (`tests/integration/test_governed_seam.py`, `tests/integration/test_governance_provider_journey.py`, `tests/core/test_charter_provider.py`, `tests/core/test_governance_provider.py`, `tests/core/test_governed_mission_create.py`, `tests/runtime/test_governance_gate_composition.py`) gave **2 failed, 85 passed**. Exactly these two tests failed. Every #8334 test passed, because main writes them to work either way:
- `test_charter_provider.py::test_without_the_client_the_provider_is_unavailable` uses `monkeypatch.setitem(sys.modules, "openkitty_charter_client", None)`.
- The journey test accepts `{CHARTER_CLIENT_MISSING, CHARTER_NOT_CONFIGURED}`.

**Fix:** in both tests, produce "client missing" the way main does, with `monkeypatch.setitem(sys.modules, "openkitty_charter_client", None)` before the call. The integration test already runs in-process through `CliRunner`, so the monkeypatch applies there too. Keep the assertion on `CHARTER_CLIENT_MISSING`, since that is the guarantee FR-020 names.

## Non-blocking (for the coordinator or the implementer; no rework needed)

- **N1: spec drift (planning).** `spec.md` FR-017 still says "Core adds no policy keys or exemptions", and Decisions line 339 refers any `report`-style continuation of governed work to Charter/First Contact. T032 also still says not to implement a `report` mode. The ported #8334 behaviour, which the 20 Dec ruling "Align with #8334 now" adopts, keeps `on_unavailable: report`: work continues, `gap_notice` prints on stderr, and the gap is stated in the prompt. The WP file records that ruling; `spec.md` does not amend FR-017 or US8. Recording the amendment in the spec is the coordinator's call.
- **N2: the claim-binding test cannot fail on the claim's own behaviour.** In `tests/integration/test_governed_seam.py::test_a_claim_linking_an_op_keeps_its_stated_profile_unverified` (lines 280-327), the fixture writes the Op with `profile_verified=False`, and the test then asserts it is `False`. The claim never writes the flag, so the test cannot catch a claim that ignores it. What the test does show is narrower: a claim that links an Op through `--invocation-id` succeeds, leaves the Op's unverified mark as it was, and records the profile in the status events. The implementer disclosed the residual (no product path writes a claim-correlated Op). Consider renaming the test to say that.
- **N3 (nit):** the new helper `_profile_read` in `tests/core/test_charter_provider.py` adds a `# fmt: skip`. Formatting the call normally would remove the need for it.
- **N4: the NFR-002 bound is checked by configuration, not by measurement.** After "Main's timeouts, relax NFR-002", the bound rests on main's tests, which check that every request carries `REQUEST_TIMEOUT` and that retries are off. No test times a blackholed endpoint through the CLI. This is acceptable under the ruling and is noted only so the gap is visible.

## Verified

**#8334 port fidelity.** All 16 picks carry `-x`. I compared each ported file with `754771487d`:
- `governance_provider.py`: identical except for the kept lane additions (`one_consultation_per_operation`, `read_profile`, `ProfileAnswered`, `NOT_ESTABLISHED_CODE`). `preflight`, `gap_notice`, `provided_definition` and the absent-means-refuse default are unchanged.
- `charter_provider.py`: identical except for `read_profile` and `AGENT_PROFILE_NOT_IN_FORCE`. `getEffectiveAgentProfile` matches the generated client's `EffectiveAgentProfilesApi.get_effective_agent_profile(activation_id, artifact_id)` and the `EffectiveAgentProfileRead` fields, checked against client rc5.
- `runtime_bridge._dn_governance_gate`, `_announce`, `decision.py`, `next_cmd.py` and `workflow_executor.refuse_without_governance`: identical. The composition-path gate is absent only because WP07 removed composition.
- `mission_creation.py`: identical except that this Mission removes the local-template fallback.
- `prompt_builder`: passes `mission_type` in instead of re-deriving it. The effect is the same.
- Main's #8334 tests are all present and green. `test_governed_mission_create.py`, the journey test and `test_governance_gate_composition.py` are byte-identical to main.

**T046 (incumbent charter files no longer stale an analysis report).** `test_incumbent_governance_material_changes_nothing_an_agent_sees` fails at `7606416a9e` with "Analysis report is stale: charter" in the planted twin, and passes at the tip, so it is green for the right reason. Both its positive controls hold. The replacement tests come with controls: editing spec, plan or tasks still makes a report stale, and a report from an earlier release with a saved `charter` input stays current under both currency rules. The 12 retired tests (2 files plus 7 named tests) are recorded with the guarantee, its consumers and their replacements.

**FR-020 (`agent profile show`).** Tested cases: a served profile (human and `--json`), no provider with a stale local sentinel (`CHARTER_PROVIDER_NOT_ESTABLISHED`, exit 1, no sentinel shown), client missing, not in force (`CHARTER_ARTIFACT_NOT_FOUND` and `CHARTER_AGENT_PROFILE_NOT_IN_FORCE`), and unavailable (`CHARTER_NO_ANSWER`). Nothing local is read on any path.

**Refusals and inspection.** Under an absent statement and under `refuse`, implement and review refuse identically through the CLI, while status, doctor and `charter context` still run; `charter context` reports the code. Unavailability is a separate type from `NotEstablished` throughout, and the analyze line appears only when no provider is established.

**Retirement records.** The four deadline tests and two step-refusal tests are recorded with the ruling, the guarantee and the covering test, and each named covering test exists and is green. `dispatch --dry-run` and `--brief` are recorded in `removed_behaviours`, and no source mentions them. The completion manifest, CLI reference and T022 tree-rule gates are green.
