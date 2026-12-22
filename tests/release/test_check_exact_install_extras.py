"""The exact-install check with extras, by pip, by ``uv tool install`` and by ``uv pip install``, against a real local index.

Tiny wheels are served from a ``file://`` simple index: ``demo-cli``, which declares the extras
``charter`` and ``reverse-form`` (both requiring ``demo-client``), ``demo-client``, and a copy of the
running interpreter's ``packaging``, which the check's probe needs in the installed environment (it is
a runtime dependency of spec-kitty-cli). The check really installs from it; only its pip
self-upgrade, which needs the network, is passed over.
"""

from __future__ import annotations

import base64
import hashlib
import importlib.metadata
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


def _wheel(directory: Path, name: str, version: str, metadata: str = "", files: dict[str, str] | None = None, tag: str = "py3-none-any") -> Path:
    prefix = name.replace("-", "_")
    dist_info = f"{prefix}-{version}.dist-info"
    entries = {
        f"{prefix}/__init__.py": "",
        **(files or {}),
        f"{dist_info}/METADATA": f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n{metadata}",
        f"{dist_info}/WHEEL": f"Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: {tag}\n",
    }
    record = []
    path = directory / f"{prefix}-{version}-{tag}.whl"
    with zipfile.ZipFile(path, "w") as archive:
        for member, text in entries.items():
            archive.writestr(member, text)
            # A wheel RECORD digest (file integrity, PEP 376), not a charter content hash.
            digest = base64.urlsafe_b64encode(hashlib.sha256(text.encode()).digest()).rstrip(b"=").decode()  # noqa: TID251
            record.append(f"{member},sha256={digest},{len(text.encode())}")
        record.append(f"{dist_info}/RECORD,,")
        archive.writestr(f"{dist_info}/RECORD", "\n".join(record) + "\n")
    return path


def _packaging_wheel(directory: Path) -> Path:
    """A wheel of the running interpreter's own ``packaging``: pure Python, copied file by file."""
    dist = importlib.metadata.distribution("packaging")
    files = {
        str(f): Path(str(dist.locate_file(f))).read_text(encoding="utf-8") for f in dist.files or [] if f.parts[0] == "packaging" and f.suffix in {".py", ".typed"}
    }
    return _wheel(directory, "packaging", dist.version, files=files)


_DEMO_CLI_METADATA = (
    "Provides-Extra: charter\n"
    "Provides-Extra: reverse-form\n"
    "Requires-Dist: packaging\n"
    'Requires-Dist: demo-client==1.0; extra == "charter"\n'
    # Not for this environment: the index does not serve it, and the check must not ask for it.
    'Requires-Dist: demo-never; extra == "charter" and python_version < "3"\n'
    # The extra on the right-hand side of the comparison.
    "Requires-Dist: demo-client==1.0; 'reverse-form' == extra\n"
)


@pytest.fixture
def local_index(tmp_path: Path) -> str:
    """A PEP 503 index holding demo-cli 2.0rc1, demo-client 1.0 and packaging."""
    build = tmp_path / "build"
    build.mkdir()
    wheels = {
        "packaging": _packaging_wheel(build),
        "demo-client": _wheel(build, "demo-client", "1.0"),
        "demo-cli": _wheel(
            build,
            "demo-cli",
            "2.0rc1",
            _DEMO_CLI_METADATA,
            {
                "demo_cli/main.py": "def main():\n    print('2.0rc1')\n",
                "demo_cli/broken.py": "raise ImportError('installed, but cannot be imported')\n",
                "demo_cli-2.0rc1.dist-info/entry_points.txt": "[console_scripts]\ndemo = demo_cli.main:main\n",
            },
        ),
    }
    return _index(tmp_path / "simple", wheels)


def _index(simple: Path, wheels: dict[str, Path]) -> str:
    """Serve ``wheels`` (project name -> wheel) as a PEP 503 ``file://`` index rooted at ``simple``."""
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
    pytest.param("uv-pip", id="uv-pip", marks=pytest.mark.skipif(shutil.which("uv") is None, reason="uv is not installed")),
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


def _check_without(monkeypatch: pytest.MonkeyPatch, index: str, removed: str, *options: str) -> int:
    """Run the pip check, uninstalling ``removed`` right after the install: the check reads what is installed."""
    module = _load()
    real_run = module.run

    def run(cmd: list[str], *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        if cmd[-3:] == ["install", "--upgrade", "pip"]:
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        result = real_run(cmd, env=env)
        if "install" in cmd and cmd[-1].startswith("demo-cli["):
            uninstall = real_run([cmd[0], "-m", "pip", "uninstall", "-y", removed])
            assert uninstall.returncode == 0, uninstall.stderr
        return result

    monkeypatch.setattr(module, "run", run)
    argv = [str(SCRIPT), "--package", "demo-cli", "--version", "2.0rc1", "--from-index", "--index-url", index, *options]
    monkeypatch.setattr(sys, "argv", argv)
    return int(module.main())


def test_a_missing_requirement_of_an_extra_fails_the_check(monkeypatch: pytest.MonkeyPatch, local_index: str) -> None:
    with pytest.raises(SystemExit) as refused:
        _check_without(monkeypatch, local_index, "demo-client", "--extra", "charter")

    assert "requirements of the requested extras are not installed: demo-client" in str(refused.value)


@pytest.mark.parametrize("installer", _INSTALLERS)
def test_a_requirement_of_the_extra_whose_marker_excludes_this_environment_is_not_required(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], local_index: str, installer: str
) -> None:
    # demo-never (extra == "charter" and python_version < "3") is neither installed nor served.
    assert _check(monkeypatch, local_index, "--installer", installer, "--extra", "charter") == 0
    assert "demo-never" not in capsys.readouterr().out


def test_a_requirement_written_extra_on_the_right_is_checked(monkeypatch: pytest.MonkeyPatch, local_index: str) -> None:
    # Requires-Dist: demo-client==1.0; 'reverse-form' == extra
    with pytest.raises(SystemExit) as refused:
        _check_without(monkeypatch, local_index, "demo-client", "--extra", "reverse-form")

    assert "requirements of the requested extras are not installed: demo-client" in str(refused.value)


@pytest.mark.parametrize("requested", ["Charter", "CHARTER", "Reverse_Form", "reverse.form"])
def test_extra_names_are_compared_normalized(monkeypatch: pytest.MonkeyPatch, local_index: str, requested: str) -> None:
    assert _check(monkeypatch, local_index, "--extra", requested) == 0


def test_without_packaging_in_the_installed_environment_the_check_fails_closed(monkeypatch: pytest.MonkeyPatch, local_index: str) -> None:
    with pytest.raises(SystemExit) as refused:
        _check_without(monkeypatch, local_index, "packaging", "--extra", "charter")

    assert "packaging is not importable in the installed environment" in str(refused.value)


@pytest.mark.parametrize("installer", _INSTALLERS)
def test_an_importable_module_passes_the_import_check(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], local_index: str, installer: str
) -> None:
    options = ["--installer", installer, "--extra", "charter", "--import-module", "demo_client"]
    assert _check(monkeypatch, local_index, *options) == 0
    assert "- imports: demo_client" in capsys.readouterr().out


@pytest.mark.parametrize("module_name", ["demo_absent", "demo_cli.broken"])
def test_a_module_that_does_not_import_fails_the_check(monkeypatch: pytest.MonkeyPatch, local_index: str, module_name: str) -> None:
    # Not installed at all, or installed but raising on import: Spec Kitty treats both as a missing client.
    with pytest.raises(SystemExit) as refused:
        _check(monkeypatch, local_index, "--import-module", module_name)

    assert f"import of {module_name!r} in the installed environment failed" in str(refused.value)


@pytest.mark.parametrize(
    "installer",
    [pytest.param(name, id=name, marks=pytest.mark.skipif(shutil.which("uv") is None, reason="uv is not installed")) for name in ("uv", "uv-pip")],
)
def test_the_documented_charter_routes_take_the_client_from_the_release_index_only(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, installer: str) -> None:
    # #8386: openkitty-charter-client has no owner on PyPI. The default index stands in for PyPI and
    # serves a squatted demo-client of the same name and version, tagged for this exact interpreter,
    # which an installer that compares both indexes ranks above the genuine py3-none-any wheel; the
    # release index (passed as
    # --extra-index-url, uv's --index) serves the genuine one. uv takes a package from the first index
    # that lists it, so both documented routes install the genuine client. pip's --extra-index-url
    # gives both indexes equal priority, which is why no documented route for the extra uses pip.
    build = tmp_path / "build"
    (build / "public").mkdir(parents=True)
    (build / "release").mkdir()
    public = _index(
        tmp_path / "public",
        {
            "packaging": _packaging_wheel(build / "public"),
            "demo-client": _wheel(
                build / "public", "demo-client", "1.0", files={"demo_client/squatted.py": ""}, tag=f"py{sys.version_info.major}{sys.version_info.minor}-none-any"
            ),
        },
    )
    release = _index(
        tmp_path / "release",
        {
            "demo-client": _wheel(build / "release", "demo-client", "1.0", files={"demo_client/genuine.py": ""}),
            "demo-cli": _wheel(
                build / "release",
                "demo-cli",
                "2.0rc1",
                _DEMO_CLI_METADATA,
                {
                    "demo_cli/main.py": "def main():\n    print('2.0rc1')\n",
                    "demo_cli-2.0rc1.dist-info/entry_points.txt": "[console_scripts]\ndemo = demo_cli.main:main\n",
                },
            ),
        },
    )
    options = ["--installer", installer, "--extra-index-url", release, "--extra", "charter", "--import-module", "demo_client.genuine"]

    assert _check(monkeypatch, public, *options) == 0
