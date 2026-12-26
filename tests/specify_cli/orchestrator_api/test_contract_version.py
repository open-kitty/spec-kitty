"""The canonical pin of the orchestrator-api contract version.

``test_contract_version_response_reports_the_current_contract_version`` is the one test allowed
to spell the contract version as a literal (#6578), so a forgotten bump cannot pass, and
``test_only_this_module_spells_a_contract_version`` keeps every other test module reading
``envelope.CONTRACT_VERSION``. The history of the value is the comment block above
``CONTRACT_VERSION`` in ``envelope.py`` and the git log, not this docstring.

``orchestrator_api`` commands always emit JSON, so ``contract-version`` takes no ``--json`` flag.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from specify_cli.orchestrator_api import envelope as envelope_module
from specify_cli.orchestrator_api.commands import app
from tests.architectural._scan_non_vacuity import tracked_python_files

pytestmark = [pytest.mark.fast]

runner = CliRunner()


def test_contract_version_response_reports_the_current_contract_version() -> None:
    result = runner.invoke(app, ["contract-version"])
    assert result.exit_code == 0, result.output
    envelope = json.loads(result.output.strip().split("\n")[0])
    assert envelope["success"] is True
    # 3.0.0 (#8389): the tasks verb's pass-through ``parsed_spec_ids`` loses its functional/... fields.
    # 3.1.0 (#8455): ``next`` adds the additive ``governance_gap`` field.
    # 3.2.0 (Afterimage Q3): accept-mission and consolidate-mission data add review_separation_notes.
    # 3.3.0 (Afterimage R2): design-context before creation, governed, reads Charter's definition and offering.
    # 3.4.0 (FR-017): next's data adds authority when leaving a step required its role.
    assert envelope["data"]["api_version"] == "3.4.0"
    assert envelope["contract_version"] == "3.4.0"


def test_min_provider_version_unchanged() -> None:
    """NFR-001: the version bump is purely additive -- MIN_PROVIDER_VERSION
    must NOT move."""
    assert envelope_module.MIN_PROVIDER_VERSION == "0.1.0"


# #6578: ``tests/orchestrator_api/test_origin_freshness_envelopes.py`` used to carry its own
# ``_CONTRACT_VERSION`` literal and compared the emitted envelope against it, so every
# ``CONTRACT_VERSION`` bump had to be hand-copied into a file whose subject is origin freshness
# (the literal was re-pinned eleven times before the issue was filed). This module owns the one
# legitimate literal pin; everything else must read ``envelope.CONTRACT_VERSION``.
#
# Deliberate scope and known blind spots (documented, as the sibling gate
# ``tests/architectural/test_no_assert_swallowed_by_own_handler.py`` documents its own). The scan
# pairs a contract-version token with a quoted ``X.Y.Z`` on ONE line, which catches both historical
# shapes — ``_CONTRACT_VERSION = "1.21.0"`` (the constant name carries the token) and
# ``assert envelope["contract_version"] == "1.21.0"``. It does NOT catch single indirection
# (``_EXPECTED = "1.21.0"`` then ``== _EXPECTED``), implicit string concatenation across lines, or a
# version inside a multi-line JSON string. Closing those would need a data-flow reading of arbitrary
# test code; the one-line rule keeps the gate cheap, explanation-free and free of false reds.
#
# It also cannot tell a payload from a comparison, so a test that must carry a DIFFERENT version
# (a ``CONTRACT_VERSION_MISMATCH`` fixture) is flagged by design: build that payload from the
# constant (``f"{CONTRACT_VERSION}-bogus"``) instead of spelling a number, so the suite keeps one
# source of truth. The canonical pin above is exempt by path, and it is exempt rather than reported.
_CANONICAL_PIN = Path(__file__).resolve()
_REPO_ROOT = _CANONICAL_PIN.parents[3]
_TESTS_DIR = _REPO_ROOT / "tests"
_CONTRACT_VERSION_TOKEN = re.compile(r"contract_version", re.IGNORECASE)
_QUOTED_SEMVER = re.compile(r"""["']\d+\.\d+\.\d+["']""")
#: Non-vacuity: every tracked module of the orchestrator API's test directories must fall in the
#: sweep's scope. A walk or a scope predicate that loses one goes red (#8399; a count of every
#: walked file never checked the scope).
_ORCHESTRATOR_API_TEST_DIRS = (_CANONICAL_PIN.parent, _TESTS_DIR / "orchestrator_api")


def _contract_version_literals_in(text_lines: list[str]) -> list[int]:
    """Line numbers that spell a quoted version on a line that also names a contract version."""
    return [lineno for lineno, line in enumerate(text_lines, 1) if _CONTRACT_VERSION_TOKEN.search(line) and _QUOTED_SEMVER.search(line)]


def _is_orchestrator_api_test(path: Path, text: str) -> bool:
    """Scope: a test under an ``orchestrator_api`` directory, or one that imports the package.

    Keeps an unrelated ``contract_version`` (e.g. a future Mission Status Read API) out of the sweep.
    """
    return "orchestrator_api" in path.parent.parts or "specify_cli.orchestrator_api" in text


def _contract_version_pins(tests_dir: Path) -> tuple[list[tuple[Path, int]], set[Path]]:
    """Every ``(path, line)`` literal pin under *tests_dir*, and the ``.py`` files the scope admitted.

    Formatting is deliberately kept out of the walk, so a ``tmp_path`` fixture can prove the
    walk/read wiring end-to-end without ``relative_to`` refusing a directory outside the repo.
    """
    pins: list[tuple[Path, int]] = []
    in_scope: set[Path] = set()
    for path in sorted(tests_dir.rglob("*.py")):
        text = path.read_text(encoding="utf-8", errors="replace")
        if not _is_orchestrator_api_test(path, text):
            continue
        in_scope.add(path.resolve())
        if path == _CANONICAL_PIN:
            continue
        lines = text.splitlines()
        pins.extend((path, lineno) for lineno in _contract_version_literals_in(lines))
    return pins, in_scope


def _offending_files(tests_dir: Path) -> tuple[list[str], set[Path]]:
    """Offending repo-relative ``path:line`` strings, and the ``.py`` files the scope admitted."""
    pins, in_scope = _contract_version_pins(tests_dir)
    return [f"{path.relative_to(_REPO_ROOT).as_posix()}:{lineno}" for path, lineno in pins], in_scope


def test_only_this_module_spells_a_contract_version() -> None:
    """#6578: the contract version has one source of truth in the test suite.

    Only this module may pin it by literal; every other test module must compare against
    ``specify_cli.orchestrator_api.envelope.CONTRACT_VERSION`` so that a bump cannot leave a
    stale pin behind. A literal here is what made ``test_origin_freshness_envelopes.py`` go red
    a release after the envelope moved.
    """
    offending, in_scope = _offending_files(_TESTS_DIR)

    for directory in _ORCHESTRATOR_API_TEST_DIRS:
        tracked = tracked_python_files(directory)
        assert tracked, f"git tracks no test module under {directory}; the sweep's non-vacuity check names a stale directory"
        missed = tracked - in_scope
        assert not missed, f"the contract-version sweep's scope lost tracked orchestrator_api tests: {sorted(str(p) for p in missed)}"
    assert not offending, (
        "test module(s) spell a contract version instead of importing envelope.CONTRACT_VERSION:\n  "
        + "\n  ".join(offending)
        + "\nReplace the literal with `from specify_cli.orchestrator_api.envelope import CONTRACT_VERSION`;"
        " only tests/specify_cli/orchestrator_api/test_contract_version.py may pin the value."
    )


def test_the_contract_version_scan_reads_a_planted_file(tmp_path: Path) -> None:
    """The gate's real data path (walk -> read -> (path, line)) is exercised, not just the line helper.

    A no-op in the comprehension above would leave every real-tree assertion green while the gate
    reported "clean" forever; the sibling `tests/architectural` gate carries the same planted-file
    control for exactly that reason.
    """
    planted = tmp_path / "test_planted.py"
    planted.write_text(
        "from specify_cli.orchestrator_api import envelope\n"
        'assert envelope["contract_version"] == "9.9.9"\n'
        "assert x == envelope.CONTRACT_VERSION\n"
        'assert envelope["error_code"] == "CONTRACT_VERSION_MISMATCH"\n',
        encoding="utf-8",
    )
    # Out of scope: an unrelated contract_version pin in a test that never touches the orchestrator API.
    (tmp_path / "test_unrelated.py").write_text('assert status["contract_version"] == "9.9.9"\n', encoding="utf-8")

    pins, in_scope = _contract_version_pins(tmp_path)

    assert [(path.name, lineno) for path, lineno in pins] == [("test_planted.py", 2)]
    assert {path.name for path in in_scope} == {"test_planted.py"}
