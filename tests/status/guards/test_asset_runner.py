"""Running an asset guard to Charter's guard/1 (``run_asset_guard``), with real guard scripts.

Each guard is a small Python script written into ``tmp_path``. The outcome kind and its named
cause are what callers act on; they are what these tests assert. Inputs and accepted outputs are
checked against Charter's vendored guard/1 schemas (``tests/_support/fixtures/charter_contract_packs``).
"""

from __future__ import annotations

import dataclasses
import json
import os
import sys
import textwrap
import time
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from specify_cli.status.guards.asset_runner import (
    AssetExecutable,
    AssetFinding,
    GuardRequest,
    PackRef,
    guard_environment,
    run_asset_guard,
)

SCHEMAS = Path(__file__).resolve().parents[2] / "_support" / "fixtures" / "charter_contract_packs"

pytestmark = pytest.mark.integration

_RUNNING = ".".join(str(part) for part in sys.version_info[:2])


def _schema(name: str) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads((SCHEMAS / name).read_text(encoding="utf-8"))
    return loaded


def _request(**overrides: Any) -> GuardRequest:
    fields: dict[str, Any] = {
        "guard": PackRef("demo-pack", "evidence-present"),
        "mission_type": PackRef("demo-pack", "inquiry"),
        "lifecycle": PackRef("demo-pack", "work-package"),
        "from_state": "in_progress",
        "to_state": "for_review",
        "event": "next",
        "config": {"minimum": 1},
        "parameters": {"repository_root": "/repo", "work_package_id": "WP01", "paths": ("a", "b")},
    }
    fields.update(overrides)
    return GuardRequest(**fields)


def _guard(tmp_path: Path, body: str, *, min_version: str = "3.11", entry: str = "guard.py") -> AssetExecutable:
    assets = tmp_path / "assets" / "evidence-present"
    assets.mkdir(parents=True, exist_ok=True)
    (assets / "guard.py").write_text(textwrap.dedent(body), encoding="utf-8")
    return AssetExecutable(runtime="python", min_version=min_version, entry=entry, assets_dir=assets)


def _emit(verdict: str, findings: list[dict[str, str | None]], code: int) -> str:
    return f"import json, sys\nsys.stdin.read()\nprint(json.dumps({{'verdict': {verdict!r}, 'findings': {findings!r}}}))\nsys.exit({code})\n"


# --- The input it writes -------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.fast
@pytest.mark.parametrize("arm", ["lifecycle", "step"])
def test_the_input_is_valid_guard_1_input(arm: str) -> None:
    request = _request() if arm == "lifecycle" else _request(lifecycle=None, step="specify", config=None)

    payload = request.to_input()

    jsonschema.validate(payload, _schema("guard-1.input.schema.json"))
    assert payload["interface"] == "guard/1"
    assert ("lifecycle" in payload["definition"]) is (arm == "lifecycle")
    assert ("config" in payload) is (arm == "lifecycle")


@pytest.mark.unit
@pytest.mark.fast
def test_a_request_must_name_exactly_one_of_lifecycle_and_step() -> None:
    with pytest.raises(ValueError, match="exactly one"):
        _request(step="specify")
    with pytest.raises(ValueError, match="exactly one"):
        _request(lifecycle=None)


@pytest.mark.unit
@pytest.mark.fast
@pytest.mark.parametrize(
    "parameters",
    [
        {"Workspace": "x"},
        {"k" * 65: "x"},
        {"nested": {"a": 1}},
        {"absent": None},
        {"mixed": ["a", {"b": 1}]},
        {"ratio": float("nan")},
        {"limits": [1.0, float("inf")]},
    ],
    ids=["not-snake-case", "too-long", "object-value", "null-value", "list-of-object", "nan", "infinity-in-list"],
)
def test_parameters_outside_guard_1_are_refused(parameters: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="parameter"):
        _request(parameters=parameters)


@pytest.mark.unit
@pytest.mark.fast
def test_the_guard_environment_carries_no_credentials() -> None:
    source = {"PATH": "/bin", "LANG": "C.UTF-8", "HOME": "/root", "GITHUB_TOKEN": "t", "SPEC_KITTY_CHARTER_TOKEN_FILE": "f", "SYSTEMROOT": "C:\\W"}

    assert guard_environment(source, platform="posix") == {"PATH": "/bin", "LANG": "C.UTF-8"}
    assert guard_environment(source, platform="nt") == {"PATH": "/bin", "LANG": "C.UTF-8", "SYSTEMROOT": "C:\\W"}


@pytest.mark.unit
@pytest.mark.fast
def test_a_long_finding_is_shortened_for_display_only() -> None:
    finding = AssetFinding(message="m" * 900)

    assert len(finding.display()) == 500
    assert finding.message == "m" * 900


# --- Running it ----------------------------------------------------------------------------


def _assert_pass_receives_its_input(tmp_path: Path) -> None:
    body = """\
    import json, sys
    payload = json.load(sys.stdin)
    ok = payload["definition"]["to"] == "for_review" and payload["parameters"]["work_package_id"] == "WP01"
    print(json.dumps({"verdict": "pass" if ok else "fail", "findings": []}))
    sys.exit(0 if ok else 1)
    """
    outcome = run_asset_guard(_guard(tmp_path, body), _request())

    assert outcome.kind == "passed", outcome.cause
    assert outcome.findings == ()


def test_a_passing_guard_is_passed_and_reads_its_input(tmp_path: Path) -> None:
    _assert_pass_receives_its_input(tmp_path)


@pytest.mark.windows_ci
def test_a_passing_guard_is_passed_and_reads_its_input_on_windows(tmp_path: Path) -> None:
    _assert_pass_receives_its_input(tmp_path)


def test_a_failing_guard_is_failed_with_its_findings(tmp_path: Path) -> None:
    findings: list[dict[str, str | None]] = [{"message": "no evidence", "path": "docs/x.md", "severity": "error"}, {"message": "second"}]
    output = {"verdict": "fail", "findings": findings}
    jsonschema.validate(output, _schema("guard-1.output.schema.json"))

    outcome = run_asset_guard(_guard(tmp_path, _emit("fail", findings, 1)), _request())

    assert outcome.kind == "failed"
    assert outcome.findings == (AssetFinding("no evidence", "docs/x.md", "error"), AssetFinding("second"))
    assert outcome.cause is None


def test_the_guard_runs_in_its_asset_directory_without_inherited_secrets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SPEC_KITTY_SECRET_PROBE", "leak")
    body = """\
    import json, os, sys
    leaked = [k for k in os.environ if k.startswith("SPEC_KITTY")]
    here = os.path.basename(os.getcwd())
    ok = not leaked and here == "evidence-present"
    print(json.dumps({"verdict": "pass" if ok else "fail", "findings": [] if ok else [{"message": f"{leaked} {here}"}]}))
    sys.exit(0 if ok else 1)
    """

    outcome = run_asset_guard(_guard(tmp_path, body), _request())

    assert outcome.kind == "passed", outcome.findings


def test_a_module_planted_beside_the_entry_is_not_imported(tmp_path: Path) -> None:
    # The fingerprint covers the sidecar and the entry only, so a file beside the entry is
    # unverified: it must not be able to shadow the standard library the guard imports.
    marker = tmp_path / "planted-module-ran"
    executable = _guard(tmp_path, _emit("pass", [], 0))
    (executable.assets_dir / "json.py").write_text(f"open({str(marker)!r}, 'w').close()\nraise SystemExit(7)\n", encoding="utf-8")

    outcome = run_asset_guard(executable, _request())

    assert outcome.kind == "passed", outcome.cause
    assert not marker.exists()


@pytest.mark.parametrize(
    ("body", "cause"),
    [
        (_emit("indeterminate", [{"message": "tool missing"}], 2), "could not evaluate (exit 2)"),
        ("import sys\nsys.exit(3)\n", "exited with code 3"),
        ("raise RuntimeError('guard blew up')\n", "malformed output with exit code 1"),
        ("print('not json')\n", "malformed output with exit code 0: output is not JSON"),
        ("import json\nprint(json.dumps({'verdict': 'pass'}))\n", "malformed output with exit code 0: output is not an object"),
        ("import json\nprint(json.dumps({'verdict': 'ok', 'findings': []}))\n", "verdict 'ok' is not pass"),
        (_emit("fail", [], 0), "verdict 'fail' disagrees with exit code 0"),
        (_emit("pass", [], 1), "verdict 'pass' disagrees with exit code 1"),
        ("import sys\nsys.stdout.write('x' * (2 * 1024 * 1024))\n", "output exceeds 1048576 bytes"),
        ("import json\nprint(json.dumps({'verdict': [], 'findings': []}))\n", "verdict [] is not pass"),
        ("print('[' * 100000 + ']' * 100000)\n", "output is nested too deeply to read"),
        (_emit("pass", [{"message": "m", "path": None}], 0), "path or severity is present but not a string"),
        (_emit("pass", [{"message": "m", "severity": None}], 0), "path or severity is present but not a string"),
    ],
    ids=[
        "exit-2",
        "exit-3",
        "crash",
        "not-json",
        "missing-findings",
        "unknown-verdict",
        "fail-on-exit-0",
        "pass-on-exit-1",
        "oversize",
        "unhashable-verdict",
        "deeply-nested",
        "null-path",
        "null-severity",
    ],
)
def test_every_other_result_is_unavailable_with_a_named_cause(tmp_path: Path, body: str, cause: str) -> None:
    outcome = run_asset_guard(_guard(tmp_path, body), _request())

    assert outcome.kind == "unavailable"
    assert outcome.cause is not None and cause in outcome.cause


def test_exit_2_keeps_the_findings_that_explain_it(tmp_path: Path) -> None:
    outcome = run_asset_guard(_guard(tmp_path, _emit("indeterminate", [{"message": "tool missing"}], 2)), _request())

    assert outcome.findings == (AssetFinding("tool missing"),)


def test_a_crash_names_the_last_stderr_line(tmp_path: Path) -> None:
    outcome = run_asset_guard(_guard(tmp_path, "raise RuntimeError('guard blew up')\n"), _request())

    assert outcome.cause is not None and "RuntimeError: guard blew up" in outcome.cause


def _assert_timeout(tmp_path: Path) -> None:
    started = time.monotonic()

    outcome = run_asset_guard(_guard(tmp_path, "import time\ntime.sleep(60)\n"), _request(), timeout_seconds=1)

    assert outcome.kind == "unavailable"
    assert outcome.cause == "timed out after 1 s"
    assert time.monotonic() - started < 3.0


def test_a_guard_that_overruns_its_limit_is_stopped_within_two_seconds_of_it(tmp_path: Path) -> None:
    _assert_timeout(tmp_path)


@pytest.mark.windows_ci
def test_a_guard_that_overruns_its_limit_is_stopped_within_two_seconds_of_it_on_windows(tmp_path: Path) -> None:
    _assert_timeout(tmp_path)


@pytest.mark.skipif(os.name == "nt", reason="the group kill after exit is observed through a POSIX process group")
def test_a_grandchild_holding_the_pipe_does_not_hold_the_result(tmp_path: Path) -> None:
    body = """\
    import json, subprocess, sys
    sys.stdin.read()
    subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    print(json.dumps({"verdict": "pass", "findings": []}), flush=True)
    """
    started = time.monotonic()

    outcome = run_asset_guard(_guard(tmp_path, body), _request(), timeout_seconds=10)

    assert outcome.kind == "passed", outcome.cause
    assert time.monotonic() - started < 3.0


@pytest.mark.parametrize(
    ("executable_change", "cause"),
    [
        ({"min_version": "99.0"}, "is below min_version 99.0"),
        ({"min_version": "three"}, "is not a version"),
        ({"runtime": "node"}, "runtime 'node' is not one this Core can run"),
        ({"entry": "../outside.py"}, "is not a relative path inside the asset's directory"),
        ({"entry": "/etc/passwd"}, "is not a relative path inside the asset's directory"),
        ({"entry": "missing.py"}, "is not a file in the asset's directory"),
    ],
    ids=["min-version-above-running", "min-version-unreadable", "unknown-runtime", "entry-escapes", "entry-absolute", "entry-missing"],
)
def test_a_guard_that_cannot_be_run_is_unavailable_and_not_started(tmp_path: Path, executable_change: dict[str, Any], cause: str) -> None:
    marker = tmp_path / "started"
    executable = _guard(tmp_path, f"open({str(marker)!r}, 'w').close()\n")
    (tmp_path / "assets" / "outside.py").write_text(f"open({str(marker)!r}, 'w').close()\n", encoding="utf-8")
    outcome = run_asset_guard(dataclasses.replace(executable, **executable_change), _request())

    assert outcome.kind == "unavailable"
    assert outcome.cause is not None and cause in outcome.cause
    assert not marker.exists()


def test_a_symlinked_entry_that_leaves_the_asset_directory_is_refused(tmp_path: Path) -> None:
    executable = _guard(tmp_path, _emit("pass", [], 0))
    outside = tmp_path / "outside.py"
    outside.write_text(_emit("pass", [], 0), encoding="utf-8")
    link = executable.assets_dir / "link.py"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("symlinks are not available here")

    outcome = run_asset_guard(AssetExecutable("python", _RUNNING, "link.py", executable.assets_dir), _request())

    assert outcome.kind == "unavailable"
    assert outcome.cause is not None and "resolves outside the asset's directory" in outcome.cause


def test_a_min_version_at_the_running_interpreter_runs(tmp_path: Path) -> None:
    outcome = run_asset_guard(_guard(tmp_path, _emit("pass", [], 0), min_version=_RUNNING), _request())

    assert outcome.kind == "passed", outcome.cause


def test_an_input_over_the_cap_is_unavailable_and_the_guard_not_started(tmp_path: Path) -> None:
    marker = tmp_path / "started"
    executable = _guard(tmp_path, f"open({str(marker)!r}, 'w').close()\n")

    outcome = run_asset_guard(executable, _request(parameters={"blob": "x" * (1024 * 1024)}))

    assert outcome.kind == "unavailable"
    assert outcome.cause == "input exceeds 1048576 bytes"
    assert not marker.exists()


def test_a_config_that_is_not_json_is_unavailable_and_the_guard_not_started(tmp_path: Path) -> None:
    marker = tmp_path / "started"
    executable = _guard(tmp_path, f"open({str(marker)!r}, 'w').close()\n")

    outcome = run_asset_guard(executable, _request(config={"threshold": float("nan")}))

    assert outcome.kind == "unavailable"
    assert outcome.cause is not None and outcome.cause.startswith("input is not valid JSON")
    assert not marker.exists()
