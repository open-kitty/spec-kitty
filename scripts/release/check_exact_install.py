#!/usr/bin/env python3
"""Build-artifact install smoke test: a clean install by pip or ``uv pip install`` (a fresh virtualenv) or by ``uv tool install``.

With ``--extra``, the package is installed with those extras, and the check confirms that the
installed package declares each extra and that every requirement it declares for it, in this
environment, is installed. pip and uv both accept an extra a package does not declare with only a
warning, so a missing or misspelt extra would otherwise pass. With ``--import-module``, each named
module must import in the installed environment.

The check installs the exact release (``package==X``, or the built wheel), not the unpinned
``--pre`` / ``--prerelease=allow`` resolution a user's install command performs.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
import email
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist-dir", default="dist")
    parser.add_argument("--package", required=True)
    parser.add_argument(
        "--version",
        help="Exact package version to install. Required with --from-index.",
    )
    parser.add_argument(
        "--from-index",
        action="store_true",
        help="Install package==version from the configured package index instead of a local wheel.",
    )
    parser.add_argument(
        "--index-url",
        help="Optional pip --index-url for --from-index verification.",
    )
    parser.add_argument(
        "--extra-index-url",
        help=(
            "Optional pip --extra-index-url, in both modes: the release index, which also "
            "serves spec-kitty-events (other dependencies still resolve from PyPI)."
        ),
    )
    parser.add_argument(
        "--extra",
        action="append",
        default=[],
        help=(
            "Install the package with this extra, and check that the installed package declares it "
            "and that its requirements are installed. May be repeated."
        ),
    )
    parser.add_argument(
        "--import-module",
        action="append",
        default=[],
        help=(
            "Import this module in the installed environment and fail if the import fails "
            "(for example an extra's client that installs but cannot be imported). May be repeated."
        ),
    )
    parser.add_argument(
        "--installer",
        choices=("pip", "uv", "uv-pip"),
        default="pip",
        help=(
            "pip: install into a fresh virtualenv with pip. uv: install with `uv tool install`, as a user "
            "installs the CLI; --index-url becomes uv's --default-index and --extra-index-url its --index. "
            "uv-pip: install into a fresh virtualenv with `uv pip install`, the documented route for the "
            "`charter` extra in an existing environment, with the same index mapping as uv. pip merges "
            "--extra-index-url with PyPI at equal priority, so a requirement served only by the release "
            "index (openkitty-charter-client) could resolve from PyPI instead (#8386); uv takes each "
            "package from the first index that lists it."
        ),
    )
    parser.add_argument(
        "--uv",
        default="uv",
        help="The uv executable used with --installer uv and --installer uv-pip.",
    )
    parser.add_argument(
        "--python",
        default=sys.executable,
        help="Interpreter used to create the temporary virtualenv.",
    )
    parser.add_argument(
        "--console-script",
        help="Installed console script to smoke-test after wheel installation.",
    )
    parser.add_argument(
        "--console-arg",
        action="append",
        default=None,
        help=(
            "Argument passed to --console-script. May be repeated. Defaults to "
            "--version when --console-script is set."
        ),
    )
    return parser.parse_args()


def package_prefix(package_name: str) -> str:
    return package_name.replace("-", "_")


def locate_wheel(dist_dir: Path, package_name: str) -> Path:
    wheels = sorted(
        wheel
        for wheel in dist_dir.glob("*.whl")
        if wheel.name.startswith(package_prefix(package_name))
    )
    if not wheels:
        raise SystemExit(
            f"No wheel found for {package_name!r} in distribution directory {dist_dir}"
        )
    if len(wheels) > 1:
        raise SystemExit(
            f"Expected exactly one wheel for {package_name!r}, found: "
            + ", ".join(wheel.name for wheel in wheels)
        )
    return wheels[0]


def read_wheel_metadata(wheel_path: Path) -> email.message.Message:
    with zipfile.ZipFile(wheel_path) as zf:
        metadata_files = [
            name for name in zf.namelist() if name.endswith(".dist-info/METADATA")
        ]
        if not metadata_files:
            raise SystemExit(f"No METADATA file found in wheel {wheel_path}")
        payload = zf.read(metadata_files[0]).decode("utf-8", errors="replace")
    return email.message_from_string(payload)


def venv_bin_dir(venv_dir: Path) -> Path:
    return venv_dir / ("Scripts" if os.name == "nt" else "bin")


def console_script_path(scripts_dir: Path, script_name: str) -> Path:
    suffix = ".exe" if os.name == "nt" else ""
    return scripts_dir / f"{script_name}{suffix}"


def run(
    cmd: Sequence[str], *, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(cmd),
        text=True,
        capture_output=True,
        env=env,
    )


def require_success(result: subprocess.CompletedProcess[str], label: str) -> None:
    if result.returncode == 0:
        return
    raise SystemExit(
        f"{label} failed with exit code {result.returncode}\n"
        f"stdout:\n{result.stdout}\n"
        f"stderr:\n{result.stderr}"
    )


#: Run in the installed environment's interpreter (isolated, ``-I``): which of the requested extras
#: the package does not declare, and which requirements of the declared ones apply in this
#: environment but are not installed. Extra names are compared normalized (PEP 685), and each
#: ``Requires-Dist`` is parsed and its marker evaluated with ``packaging``, a runtime dependency of
#: spec-kitty-cli; without it the probe fails closed rather than guess at markers.
EXTRAS_PROBE = """
import importlib.metadata as md, json, re, sys
try:
    from packaging.requirements import Requirement
except ImportError:
    sys.exit("packaging is not importable in the installed environment, so the requirements of the extras cannot be evaluated")

def normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()

package, extras = sys.argv[1], [normalize(extra) for extra in sys.argv[2:]]
requirements = [Requirement(text) for text in md.requires(package) or []]
declared = {normalize(extra) for extra in md.metadata(package).get_all("Provides-Extra") or []}
undeclared, missing = [], []
for extra in extras:
    if extra not in declared:
        undeclared.append(extra)
        continue
    for requirement in requirements:
        marker = requirement.marker
        # A requirement belongs to the extra when it applies with the extra and not without it.
        if marker is None or not marker.evaluate({"extra": extra}) or marker.evaluate({"extra": ""}):
            continue
        try:
            md.version(requirement.name)
        except md.PackageNotFoundError:
            missing.append(requirement.name)
print(json.dumps({"undeclared": undeclared, "missing": sorted(set(missing))}))
"""


def with_extras(target: str, extras: Sequence[str]) -> str:
    """``name==1.0`` -> ``name[a,b]==1.0``; a wheel path -> ``path[a,b]``."""
    if not extras:
        return target
    marker = "[" + ",".join(extras) + "]"
    name, sep, version = target.partition("==")
    return f"{name}{marker}{sep}{version}"


def check_extras(python_bin: Path, package: str, extras: Sequence[str]) -> None:
    if not extras:
        return
    probe = run([str(python_bin), "-I", "-c", EXTRAS_PROBE, package, *extras])
    require_success(probe, "extras verification")
    found = json.loads(probe.stdout)
    problems = []
    if found["undeclared"]:
        problems.append(f"{package} declares no extra named {', '.join(found['undeclared'])}")
    if found["missing"]:
        problems.append(f"requirements of the requested extras are not installed: {', '.join(found['missing'])}")
    if problems:
        raise SystemExit("Extras check failed: " + "; ".join(problems))


def check_imports(python_bin: Path, modules: Sequence[str]) -> None:
    """Import each module in the installed environment (isolated, so the working directory is not on the path)."""
    for module in modules:
        probe = run([str(python_bin), "-I", "-c", "import importlib, sys; importlib.import_module(sys.argv[1])", module])
        require_success(probe, f"import of {module!r} in the installed environment")


def install_with_pip(args: argparse.Namespace, temp_dir: Path, install_target: str) -> tuple[Path, Path]:
    """Install into a fresh virtualenv; return its python and its scripts directory."""
    venv_dir = temp_dir / "venv"
    create_venv = run([args.python, "-m", "venv", str(venv_dir)])
    require_success(create_venv, "virtualenv creation")

    python_bin = venv_bin_dir(venv_dir) / ("python.exe" if os.name == "nt" else "python")
    pip_cmd = [str(python_bin), "-m", "pip"]

    upgrade_pip = run([*pip_cmd, "install", "--upgrade", "pip"])
    require_success(upgrade_pip, "pip upgrade")

    install_cmd = [*pip_cmd, "install", "--no-cache-dir"]
    if args.from_index and args.index_url:
        install_cmd.extend(["--index-url", args.index_url])
    # An extra index also serves a built wheel's dependencies (spec-kitty-events, which the
    # release index serves since 12.0.0), so it applies in both modes.
    if args.extra_index_url:
        install_cmd.extend(["--extra-index-url", args.extra_index_url])
    install_cmd.append(install_target)
    install = run(install_cmd)
    require_success(install, "index install" if args.from_index else "wheel install")
    return python_bin, venv_bin_dir(venv_dir)


def uv_index_options(args: argparse.Namespace) -> list[str]:
    """uv's index options: --index-url as --default-index (index mode only), --extra-index-url as --index."""
    options: list[str] = []
    if args.from_index and args.index_url:
        options.extend(["--default-index", args.index_url])
    if args.extra_index_url:
        options.extend(["--index", args.extra_index_url])
    return options


def install_with_uv_pip(args: argparse.Namespace, temp_dir: Path, install_target: str) -> tuple[Path, Path]:
    """Install into a fresh virtualenv with ``uv pip install``; return its python and its scripts directory."""
    venv_dir = temp_dir / "venv"
    env = {**os.environ, "UV_NO_CACHE": "1"}
    create_venv = run([args.uv, "venv", "--python", args.python, str(venv_dir)], env=env)
    require_success(create_venv, "virtualenv creation")
    python_bin = venv_bin_dir(venv_dir) / ("python.exe" if os.name == "nt" else "python")
    install = run([args.uv, "pip", "install", "--python", str(python_bin), *uv_index_options(args), install_target], env=env)
    require_success(install, "uv pip install")
    return python_bin, venv_bin_dir(venv_dir)


def install_with_uv(args: argparse.Namespace, temp_dir: Path, install_target: str) -> tuple[Path, Path]:
    """Install as a uv tool into scratch tool and bin directories; return the tool's python and the bin directory."""
    tool_dir = temp_dir / "uv-tools"
    bin_dir = temp_dir / "uv-bin"
    env = {**os.environ, "UV_TOOL_DIR": str(tool_dir), "UV_TOOL_BIN_DIR": str(bin_dir), "UV_NO_CACHE": "1"}
    install_cmd = [args.uv, "tool", "install", "--python", args.python, *uv_index_options(args), install_target]
    install = run(install_cmd, env=env)
    require_success(install, "uv tool install")
    tool_envs = [path for path in tool_dir.iterdir() if path.is_dir()] if tool_dir.is_dir() else []
    if len(tool_envs) != 1:
        raise SystemExit(f"Expected one uv tool environment under {tool_dir}, found {len(tool_envs)}")
    python_bin = venv_bin_dir(tool_envs[0]) / ("python.exe" if os.name == "nt" else "python")
    return python_bin, bin_dir


def main() -> int:
    args = parse_args()
    wheel_path: Path | None = None
    requires_dist: list[str] = []

    if args.from_index:
        if not args.version:
            raise SystemExit("--version is required when --from-index is used")
        expected_version = args.version
        install_target = f"{args.package}=={expected_version}"
    else:
        dist_dir = Path(args.dist_dir)
        if not dist_dir.exists():
            raise SystemExit(f"Distribution directory not found: {dist_dir}")

        wheel_path = locate_wheel(dist_dir, args.package)
        metadata = read_wheel_metadata(wheel_path)
        expected_version = metadata.get("Version")
        requires_dist = metadata.get_all("Requires-Dist", [])
        install_target = str(wheel_path)

    if not expected_version:
        raise SystemExit(f"Wheel metadata missing Version field: {wheel_path}")

    install_target = with_extras(install_target, args.extra)
    temp_dir = Path(tempfile.mkdtemp(prefix="exact-install-"))
    try:
        installer = {"pip": install_with_pip, "uv": install_with_uv, "uv-pip": install_with_uv_pip}[args.installer]
        python_bin, scripts_dir = installer(args, temp_dir, install_target)

        verify = run(
            [
                str(python_bin),
                "-c",
                (
                    "from importlib.metadata import version; "
                    f"print(version({args.package!r}))"
                ),
            ]
        )
        require_success(verify, "installed version verification")

        installed_version = verify.stdout.strip()
        if installed_version != expected_version:
            raise SystemExit(
                f"Installed version mismatch for {args.package}: "
                f"expected {expected_version}, got {installed_version}"
            )

        check_extras(python_bin, args.package, args.extra)
        check_imports(python_bin, args.import_module)

        console_args = args.console_arg
        if args.console_script:
            if console_args is None:
                console_args = ["--version"]
            smoke_command = [
                str(console_script_path(scripts_dir, args.console_script)),
                *console_args,
            ]
            smoke = run(smoke_command)
            require_success(
                smoke,
                "console script smoke test (" + " ".join(smoke_command) + ")",
            )

        print("Exact Install Summary")
        print("---------------------")
        if wheel_path is not None:
            print(f"- wheel: {wheel_path.name}")
        else:
            print("- source: package index")
        print(f"- package: {args.package}")
        print(f"- installer: {args.installer}")
        if args.extra:
            print(f"- extras: {', '.join(args.extra)} (declared; requirements installed)")
        if args.import_module:
            print(f"- imports: {', '.join(args.import_module)}")
        print(f"- version: {installed_version}")
        if args.console_script:
            print(
                "- console-smoke: "
                + " ".join([args.console_script, *(console_args or [])])
            )
        if requires_dist:
            print("- requires-dist:")
            for requirement in requires_dist:
                print(f"  - {requirement}")

        print("\nExact install smoke test passed.")
        return 0
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
