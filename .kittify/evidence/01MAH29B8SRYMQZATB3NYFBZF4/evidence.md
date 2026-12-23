Op 01MAH29B8SRYMQZATB3NYFBZF4: fix #8457 (remediation batch 2, Operation Shattered Glass II).

Route, per the Operator's rulings of 23 December 2026: the clean-install job runs tests/integration/test_clean_install_next.py against the wheel it built; the five obstructing workflow-shape gates were judged as a set; the job-level models and two text pins are retired and one existing node-level detector stays. An earlier in-place repair (branch issue-8457-clean-install-runs-the-twin) is superseded.

False green, reproduced with a real wheel in a clean venv: the step as on main exits 0 on a MISSION_DEFINITION_NOT_FOUND payload; the test the job now runs fails (exit 1) in that state and passes as committed (about 20 s). CI on main shows the same: run 51284218748, job 158419530720.

Detector that stays: tests/architectural/test_same_tier_uniqueness.py passes (22) with the one clean-install test in ci-quality.yml; with a job planted running `pytest tests/status` it fails naming ci-modules.yml::test[status] x ci-quality.yml::planted-duplicate-tier, 2271 nodes. Planted, then restored.

Gate run after all edits (93 gate files that read the changed workflows, the shared workflow model or the removal ledger, plus the detector and the clean-install test): 2818 passed, 4 skipped, 2 failed, 2 errors. Not from this change: tests/ci/test_contracts_routing.py (1 failure) and tests/architectural/test_scenario_contract.py (2 errors) are identical on unmodified main f4038660 in a disposable clone; tests/architectural/test_archive_root_byte_identical.py (1 failure) reads a fixed historical commit, 8e2d40bc, that this shallow clone does not contain.

Sequence as it happened: false green reproduced; in-place repair prepared; Operator ruled for the real test and a collective judgement of the gates; a delegated read-only analysis produced the gate inventory and a prototype in disposable copies; I applied it, re-ran the decisive checks myself, corrected comments and recorded the retirements.

Not verified: the job itself on a GitHub runner (first CI run on the PR will show it); Windows.
