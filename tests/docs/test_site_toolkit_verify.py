"""The installed doc-kitty toolkit is checked against its pinned commit (ADR 2026-10-31-1, Amendment 2026-12-13).

A local git repository stands in for doc-kitty and a copied directory for pnpm's install,
so the tests need no network; the real fetch is exercised by the docs-site CI job.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from scripts.docs import site_toolkit_verify as verify_mod

pytestmark = [pytest.mark.git_repo]

TOOLKIT = "@open-kitty/doc-toolkit"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def setup(tmp_path: Path) -> tuple[Path, str, Path]:
    """``(site_dir, repo_url, installed_package_dir)`` with a faithful install of ``src/``'s published files."""
    upstream = tmp_path / "doc-kitty"
    (upstream / "src" / "lib").mkdir(parents=True)
    (upstream / "src" / "package.json").write_text('{"name": "@open-kitty/doc-toolkit", "files": ["index.ts", "lib"]}\n')
    (upstream / "src" / "index.ts").write_text("export const x = 1;\n")
    (upstream / "src" / "lib" / "a.mjs").write_text("export default 2;\n")
    (upstream / "src" / "tests.test.ts").write_text("// not published\n")
    _git(upstream, "init", "-q", "-b", "main")
    _git(upstream, "-c", "user.name=t", "-c", "user.email=t@e", "-c", "commit.gpgsign=false", "add", "-A")
    _git(upstream, "-c", "user.name=t", "-c", "user.email=t@e", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "toolkit")
    _git(upstream, "config", "uploadpack.allowAnySHA1InWant", "true")
    commit = _git(upstream, "rev-parse", "HEAD")

    site = tmp_path / "site"
    site.mkdir()
    (site / "package.json").write_text(json.dumps({"dependencies": {TOOLKIT: f"github:open-kitty/doc-kitty#{commit}&path:/src"}}))
    installed = site / "node_modules" / "@open-kitty" / "doc-toolkit"
    installed.mkdir(parents=True)
    for name in ("package.json", "index.ts", "lib/a.mjs"):
        (installed / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(upstream / "src" / name, installed / name)
    (installed / "node_modules" / ".bin").mkdir(parents=True)  # pnpm's bin links, not part of the package
    (installed / "node_modules" / ".bin" / "tool").write_text("#!/bin/sh\n")
    return site, f"file://{upstream}", installed


def test_a_faithful_install_passes_and_counts_only_the_package_files(setup: tuple[Path, str, Path]) -> None:
    site, url, _ = setup
    assert verify_mod.verify(site, repo_url=url) == 3


def test_a_changed_file_fails_and_is_named(setup: tuple[Path, str, Path]) -> None:
    site, url, installed = setup
    (installed / "lib" / "a.mjs").write_text("export default 'swapped';\n")
    with pytest.raises(verify_mod.VerifyError, match=r"content differs:\s+lib/a\.mjs"):
        verify_mod.verify(site, repo_url=url)


def test_a_file_the_commit_does_not_hold_fails_and_is_named(setup: tuple[Path, str, Path]) -> None:
    site, url, installed = setup
    (installed / "postinstall.js").write_text("// injected\n")
    with pytest.raises(verify_mod.VerifyError, match=r"not in the commit: postinstall\.js"):
        verify_mod.verify(site, repo_url=url)


def test_a_commit_that_cannot_be_fetched_fails_closed(setup: tuple[Path, str, Path]) -> None:
    site, url, _ = setup
    manifest = json.loads((site / "package.json").read_text())
    manifest["dependencies"][TOOLKIT] = "github:open-kitty/doc-kitty#" + "0" * 40 + "&path:/src"
    (site / "package.json").write_text(json.dumps(manifest))
    with pytest.raises(verify_mod.VerifyError, match="git fetch"):
        verify_mod.verify(site, repo_url=url)


def test_a_missing_install_or_unpinned_spec_fails_closed(setup: tuple[Path, str, Path], tmp_path: Path) -> None:
    site, url, installed = setup
    shutil.rmtree(installed)
    with pytest.raises(verify_mod.VerifyError, match="not installed"):
        verify_mod.verify(site, repo_url=url)
    (site / "package.json").write_text(json.dumps({"dependencies": {TOOLKIT: "github:open-kitty/doc-kitty#main&path:/src"}}))
    with pytest.raises(verify_mod.VerifyError, match="not a 40-character commit pin"):
        verify_mod.verify(site, repo_url=url)


def test_the_cli_reports_and_exits_nonzero_on_a_mismatch(setup: tuple[Path, str, Path], capsys: pytest.CaptureFixture[str]) -> None:
    site, url, installed = setup
    assert verify_mod.main(["--site-dir", str(site), "--repo-url", url]) == 0
    (installed / "index.ts").write_text("tampered\n")
    assert verify_mod.main(["--site-dir", str(site), "--repo-url", url]) == 1
    assert "content differs:   index.ts" in capsys.readouterr().err


def test_a_module_planted_in_the_package_node_modules_fails(setup: tuple[Path, str, Path]) -> None:
    """Only pnpm's ``node_modules/.bin`` links are skipped; Node resolves bare imports from the rest first."""
    site, url, installed = setup
    (installed / "node_modules" / "astro").mkdir(parents=True)
    (installed / "node_modules" / "astro" / "index.js").write_text("// shadows the real astro\n")
    with pytest.raises(verify_mod.VerifyError, match=r"not in the commit: node_modules/astro/index\.js"):
        verify_mod.verify(site, repo_url=url)


# The Open Kitty theme package (ADR 2026-10-31-1, Amendment 2026-12-26): pinned at the repository root.

DESIGN = "@open-kitty/design"


@pytest.fixture
def design(setup: tuple[Path, str, Path], tmp_path: Path) -> tuple[Path, str, str, Path]:
    """``(site_dir, toolkit_url, design_url, installed_design_dir)`` with the theme declared and faithfully installed."""
    site, toolkit_url, _ = setup
    upstream = tmp_path / "open-kitty-design"
    (upstream / "doc-kitty").mkdir(parents=True)
    (upstream / "package.json").write_text('{"name": "@open-kitty/design", "files": ["doc-kitty"]}\n')
    (upstream / "doc-kitty" / "index.ts").write_text("export const openKittyTheme = {};\n")
    (upstream / "scripts").mkdir()
    (upstream / "scripts" / "build.mjs").write_text("// not published\n")
    _git(upstream, "init", "-q", "-b", "main")
    _git(upstream, "-c", "user.name=t", "-c", "user.email=t@e", "-c", "commit.gpgsign=false", "add", "-A")
    _git(upstream, "-c", "user.name=t", "-c", "user.email=t@e", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "design")
    _git(upstream, "config", "uploadpack.allowAnySHA1InWant", "true")
    commit = _git(upstream, "rev-parse", "HEAD")

    manifest = json.loads((site / "package.json").read_text())
    manifest["dependencies"][DESIGN] = f"github:open-kitty/open-kitty-design#{commit}"
    (site / "package.json").write_text(json.dumps(manifest))
    installed = site / "node_modules" / "@open-kitty" / "design"
    for name in ("package.json", "doc-kitty/index.ts"):
        (installed / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(upstream / name, installed / name)
    return site, toolkit_url, f"file://{upstream}", installed


def test_a_faithful_theme_install_passes_at_the_repository_root(design: tuple[Path, str, str, Path]) -> None:
    site, _, design_url, _ = design
    assert verify_mod.verify(site, repo_url=design_url, pin=verify_mod.DESIGN) == 2


def test_a_changed_theme_file_fails_and_is_named(design: tuple[Path, str, str, Path]) -> None:
    site, _, design_url, installed = design
    (installed / "doc-kitty" / "index.ts").write_text("export const openKittyTheme = { swapped: true };\n")
    with pytest.raises(verify_mod.VerifyError, match=r"@open-kitty/design does not match .*\n\s+content differs:\s+doc-kitty/index\.ts"):
        verify_mod.verify(site, repo_url=design_url, pin=verify_mod.DESIGN)


def test_a_declared_theme_must_be_a_commit_pin(design: tuple[Path, str, str, Path]) -> None:
    site, _, design_url, _ = design
    manifest = json.loads((site / "package.json").read_text())
    manifest["dependencies"][DESIGN] = "github:open-kitty/open-kitty-design#v0.1.1"
    (site / "package.json").write_text(json.dumps(manifest))
    with pytest.raises(verify_mod.VerifyError, match="not a 40-character commit pin"):
        verify_mod.verify(site, repo_url=design_url, pin=verify_mod.DESIGN)


def test_the_cli_checks_a_declared_theme_and_skips_an_absent_one(design: tuple[Path, str, str, Path], capsys: pytest.CaptureFixture[str]) -> None:
    site, toolkit_url, design_url, installed = design
    args = ["--site-dir", str(site), "--repo-url", toolkit_url, "--design-repo-url", design_url]
    assert verify_mod.main(args) == 0
    out = capsys.readouterr().out
    assert "files of @open-kitty/doc-toolkit match" in out
    assert "2 installed files of @open-kitty/design match" in out
    (installed / "injected.js").write_text("// injected\n")
    assert verify_mod.main(args) == 1
    assert "not in the commit: injected.js" in capsys.readouterr().err
    manifest = json.loads((site / "package.json").read_text())
    del manifest["dependencies"][DESIGN]
    (site / "package.json").write_text(json.dumps(manifest))
    shutil.rmtree(installed)
    assert verify_mod.main(args) == 0
    assert "@open-kitty/design" not in capsys.readouterr().out


# Fail closed (Amendment 2026-12-26 fold): the theme is checked in whichever dependency section declares it,
# and an installed theme that no section declares is refused, not skipped.


def _move_design(site: Path, section: str) -> None:
    manifest = json.loads((site / "package.json").read_text())
    manifest.setdefault(section, {})[DESIGN] = manifest["dependencies"].pop(DESIGN)
    (site / "package.json").write_text(json.dumps(manifest))


@pytest.mark.parametrize("section", ["devDependencies", "optionalDependencies", "peerDependencies"])
def test_the_cli_checks_the_theme_in_any_dependency_section(design: tuple[Path, str, str, Path], section: str, capsys: pytest.CaptureFixture[str]) -> None:
    site, toolkit_url, design_url, installed = design
    _move_design(site, section)
    args = ["--site-dir", str(site), "--repo-url", toolkit_url, "--design-repo-url", design_url]
    assert verify_mod.main(args) == 0
    assert "2 installed files of @open-kitty/design match" in capsys.readouterr().out
    (installed / "injected.js").write_text("// injected\n")
    assert verify_mod.main(args) == 1
    assert "not in the commit: injected.js" in capsys.readouterr().err


def test_an_installed_theme_that_no_section_declares_is_refused(design: tuple[Path, str, str, Path], capsys: pytest.CaptureFixture[str]) -> None:
    site, toolkit_url, design_url, _ = design
    manifest = json.loads((site / "package.json").read_text())
    del manifest["dependencies"][DESIGN]
    (site / "package.json").write_text(json.dumps(manifest))
    assert verify_mod.main(["--site-dir", str(site), "--repo-url", toolkit_url, "--design-repo-url", design_url]) == 1
    assert "@open-kitty/design is installed" in capsys.readouterr().err


def test_a_theme_declared_with_two_different_specs_is_refused(design: tuple[Path, str, str, Path]) -> None:
    site, _, design_url, _ = design
    manifest = json.loads((site / "package.json").read_text())
    manifest["devDependencies"] = {DESIGN: "github:open-kitty/open-kitty-design#" + "1" * 40}
    (site / "package.json").write_text(json.dumps(manifest))
    with pytest.raises(verify_mod.VerifyError, match="declared more than once"):
        verify_mod.verify(site, repo_url=design_url, pin=verify_mod.DESIGN)


def test_a_theme_declared_with_a_non_string_spec_is_not_skipped(design: tuple[Path, str, str, Path], capsys: pytest.CaptureFixture[str]) -> None:
    site, toolkit_url, design_url, installed = design
    shutil.rmtree(installed)
    manifest = json.loads((site / "package.json").read_text())
    manifest["dependencies"][DESIGN] = {"version": "0.1.1"}
    (site / "package.json").write_text(json.dumps(manifest))
    assert verify_mod.main(["--site-dir", str(site), "--repo-url", toolkit_url, "--design-repo-url", design_url]) == 1
    assert "not a 40-character commit pin" in capsys.readouterr().err


def test_the_toolkit_pin_is_read_from_any_dependency_section(setup: tuple[Path, str, Path]) -> None:
    site, url, _ = setup
    manifest = json.loads((site / "package.json").read_text())
    manifest["devDependencies"] = manifest.pop("dependencies")
    (site / "package.json").write_text(json.dumps(manifest))
    assert verify_mod.verify(site, repo_url=url) == 3
