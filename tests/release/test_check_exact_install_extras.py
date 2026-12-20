"""The exact-install check with extras, by pip and by ``uv tool install``, against a real local index.

Two tiny wheels are served from a ``file://`` simple index: ``demo-cli``, which declares the extra
``charter`` requiring ``demo-client``, and ``demo-client``. The check really installs from it; only
its pip self-upgrade, which needs the network, is passed over.
"""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from types import ModuleType

import pytest

pytestmark = [pytest.mark.integration]

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "release" / "check_exact_install.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_exact_install_extras", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _wheel(directory: Path, name: str, version: str, metadata: str = "", files: dict[str, str] | None = None) -> Path:
    prefix = name.replace("-", "_")
    dist_info = f"{prefix}-{version}.dist-info"
    entries = {
        f"{prefix}/__init__.py": "",
        **(files or {}),
        f"{dist_info}/METADATA": f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n{metadata}",
        f"{dist_info}/WHEEL": "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
    }
    record = []
    path = directory / f"{prefix}-{version}-py3-none-any.whl"
    with zipfile.ZipFile(path, "w") as archive:
        for member, text in entries.items():
            archive.writestr(member, text)
            # A wheel RECORD digest (file integrity, PEP 376), not a charter content hash.
            digest = base64.urlsafe_b64encode(hashlib.sha256(text.encode()).digest()).rstrip(b"=").decode()  # noqa: TID251
            record.append(f"{member},sha256={digest},{len(text.encode())}")
        record.append(f"{dist_info}/RECORD,,")
        archive.writestr(f"{dist_info}/RECORD", "\n".join(record) + "\n")
    return path


@pytest.fixture
def local_index(tmp_path: Path) -> str:
    """A PEP 503 index holding demo-cli 2.0rc1 (extra ``charter`` -> demo-client) and demo-client 1.0."""
    build = tmp_path / "build"
    build.mkdir()
    wheels = {
        "demo-client": _wheel(build, "demo-client", "1.0"),
        "demo-cli": _wheel(
            build,
            "demo-cli",
            "2.0rc1",
            'Provides-Extra: charter\nRequires-Dist: demo-client==1.0; extra == "charter"\n',
            {
                "demo_cli/main.py": "def main():\n    print('2.0rc1')\n",
                "demo_cli-2.0rc1.dist-info/entry_points.txt": "[console_scripts]\ndemo = demo_cli.main:main\n",
            },
        ),
    }
    simple = tmp_path / "simple"
    for project, wheel in wheels.items():
        project_dir = simple / project
        project_dir.mkdir(parents=True)
        target = project_dir / wheel.name
        shutil.move(wheel, target)
        # The index's #sha256= fragment (file integrity, PEP 503), not a charter content hash.
        digest = hashlib.sha256(target.read_bytes()).hexdigest()  # noqa: TID251
        (project_dir / "index.html").write_text(f'<a href="{target.name}#sha256={digest}">{target.name}</a>\n', encoding="utf-8")
    (simple / "index.html").write_text("".join(f'<a href="{p}/">{p}</a>\n' for p in wheels), encoding="utf-8")
    return simple.as_uri()


def _check(monkeypatch: pytest.MonkeyPatch, index: str, *options: str) -> int:
    module = _load()
    real_run = module.run

    def run(cmd: list[str], *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        if cmd[-3:] == ["install", "--upgrade", "pip"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        return real_run(cmd, env=env)

    monkeypatch.setattr(module, "run", run)
    argv = [str(SCRIPT), "--package", "demo-cli", "--version", "2.0rc1", "--from-index", "--index-url", index, "--console-script", "demo", *options]
    monkeypatch.setattr(sys, "argv", argv)
    return int(module.main())


_INSTALLERS = [
    pytest.param("pip", id="pip"),
    pytest.param("uv", id="uv", marks=pytest.mark.skipif(shutil.which("uv") is None, reason="uv is not installed")),
]


@pytest.mark.parametrize("installer", _INSTALLERS)
def test_the_package_installs_with_its_extra_and_the_extras_requirements(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], local_index: str, installer: str
) -> None:
    assert _check(monkeypatch, local_index, "--installer", installer, "--extra", "charter") == 0

    out = capsys.readouterr().out
    assert f"- installer: {installer}" in out
    assert "- extras: charter (declared; requirements installed)" in out


@pytest.mark.parametrize("installer", _INSTALLERS)
def test_an_extra_the_package_does_not_declare_fails_the_check(monkeypatch: pytest.MonkeyPatch, local_index: str, installer: str) -> None:
    # pip and uv both install demo-cli with only a warning for an unknown extra; the check must not pass.
    with pytest.raises(SystemExit) as refused:
        _check(monkeypatch, local_index, "--installer", installer, "--extra", "charterr")

    assert "declares no extra named charterr" in str(refused.value)


def test_a_missing_requirement_of_an_extra_fails_the_check(monkeypatch: pytest.MonkeyPatch, local_index: str) -> None:
    # An installer that installed the package but not the extra's requirement: the check reads what is installed.
    module = _load()
    real_run = module.run

    def run(cmd: list[str], *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        if cmd[-3:] == ["install", "--upgrade", "pip"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        if "install" in cmd and cmd[-1].startswith("demo-cli["):
            return real_run([*cmd[:-1], "--no-deps", cmd[-1]], env=env)
        return real_run(cmd, env=env)

    monkeypatch.setattr(module, "run", run)
    monkeypatch.setattr(
        sys,
        "argv",
        [str(SCRIPT), "--package", "demo-cli", "--version", "2.0rc1", "--from-index", "--index-url", local_index, "--extra", "charter"],
    )

    with pytest.raises(SystemExit) as refused:
        module.main()

    assert "requirements of the requested extras are not installed: demo-client" in str(refused.value)
