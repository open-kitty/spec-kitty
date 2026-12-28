"""``scripts/ci/integration_next_shard.py`` selects one deterministic file shard, balanced by file count (#7456)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from scripts.ci import integration_next_shard as shard

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_REPO_ROOT = Path(__file__).resolve().parents[2]
_SCRIPT = _REPO_ROOT / "scripts" / "ci" / "integration_next_shard.py"


def _tree(tmp_path: Path, names: dict[str, str]) -> Path:
    for rel in names:
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
    return tmp_path


def test_shard_files_selects_the_shard_and_is_stable(tmp_path: Path) -> None:
    root = _tree(tmp_path, {"tests/integration/test_a.py": "", "tests/integration/test_b.py": "", "tests/next/test_c.py": "", "tests/next/conftest.py": ""})
    first, partition = shard.shard_files("1/2", root=root)
    second, _ = shard.shard_files("2/2", root=root)
    assert first == ("tests/integration/test_a.py", "tests/next/test_c.py")
    assert second == ("tests/integration/test_b.py",)
    assert set(first).isdisjoint(second)
    assert sorted(partition.parts) == ["1/2", "2/2"]
    assert shard.shard_files("1/2", root=root)[0] == first


def test_a_new_file_is_owned_exactly_once(tmp_path: Path) -> None:
    root = _tree(tmp_path, {"tests/integration/test_a.py": "", "tests/integration/test_new.py": ""})
    codes = [shard.main(["--shard", f"{n}/2", "--out", str(tmp_path / f"o{n}"), "--root", str(root)]) for n in (1, 2)]
    owned = [(tmp_path / f"o{n}").read_text(encoding="utf-8").split() for n in (1, 2)]
    assert codes == [0, 0] and sorted(sum(owned, [])) == ["tests/integration/test_a.py", "tests/integration/test_new.py"]


def test_main_writes_one_path_per_line_and_creates_the_parent(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _tree(tmp_path, {"tests/integration/test_a.py": "", "tests/next/test_c.py": ""})
    out = tmp_path / "deep" / "dir" / "shard.args"
    assert shard.main(["--shard", "1/1", "--out", str(out), "--root", str(root)]) == 0
    assert out.read_text(encoding="utf-8") == "tests/integration/test_a.py\ntests/next/test_c.py\n"
    assert "shard 1/1 owns 2 of 2 files" in capsys.readouterr().out


def test_an_empty_shard_fails_closed_without_writing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _tree(tmp_path, {"tests/integration/test_a.py": ""})
    out = tmp_path / "empty.args"
    assert shard.main(["--shard", "2/2", "--out", str(out), "--root", str(root)]) == shard.EXIT_NO_TESTS
    assert not out.exists()
    assert "::error::integration-next-shard: shard 2/2 owns no test file" in capsys.readouterr().out


def test_an_empty_universe_fails_closed(tmp_path: Path) -> None:
    assert shard.main(["--shard", "1/2", "--out", str(tmp_path / "x"), "--root", str(tmp_path)]) == shard.EXIT_NO_TESTS


@pytest.mark.parametrize("spec", ["0/4", "5/4", "1", "a/b", "1/0"])
def test_a_malformed_shard_is_a_usage_error(tmp_path: Path, spec: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert shard.main(["--shard", spec, "--out", str(tmp_path / "x")]) == shard.EXIT_USAGE
    assert "::error::integration-next-shard:" in capsys.readouterr().out


def test_the_script_runs_under_a_bare_python_and_documents_itself() -> None:
    """The nightly runs it with the runner's own ``python3`` (no repo root on ``sys.path``)."""
    env = {"PATH": "/usr/bin:/bin", "HOME": str(Path.home())}
    result = subprocess.run([sys.executable, "-I", str(_SCRIPT), "--help"], capture_output=True, text=True, env=env, check=False, cwd="/")
    assert result.returncode == 0, result.stderr
    assert "--shard" in result.stdout and "--out" in result.stdout
