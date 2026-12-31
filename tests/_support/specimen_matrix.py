"""Run the research-inquiry specimen matrix (spec FR-011, research R-8) and report the first refusal.

In a scratch repository, the specimen is supplied from the vendored Open Packs pin
(:data:`tests._support.mission_definition.SPECIMEN_PACK_ROOT`) and driven through
the public CLI (``python -m specify_cli``, this checkout's ``src``), one step at a
time: supply, create, Work Package creation, the lifecycle moves (including the
guarded ones and the back-edge) and the step transitions to ``publish-findings``
and ``end``. It stops at the first step that does not succeed and reports each
step as ``ok``, ``refused <CODE>`` or ``not reached``.

The harness asserts nothing about Core: it reports. Run it with::

    python -m tests._support.specimen_matrix [--json]

The exit code is 0 whatever the matrix shows; only a harness failure is non-zero.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from tests._support.mission_definition import SPECIMEN_MISSION_TYPE, SPECIMEN_PACK_ROOT

__all__ = ["MatrixStep", "StepResult", "matrix_steps", "render_table", "run_matrix"]

_SRC = Path(__file__).resolve().parents[2] / "src"
_SLUG_HINT = "specimen"
_AGENT = "claude"
#: An upper-snake identifier of at least two words: how Core names a refusal.
_CODE = re.compile(r"\b([A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+)\b")
_CODE_KEYS = ("error_code", "code", "refusal_code")

_QUESTION = "# Question\n\nDoes the specimen run end to end?\n\nEvidential standard: each finding cites a source.\n"
_TASKS = "# Lines of inquiry\n\n## Work Package WP01: line one\n\n## Work Package WP02: line two\n"
_WP = """---
work_package_id: "{wp}"
title: "line {wp}"
dependencies: []
subtasks: []
owned_files:
  - "kitty-specs/{slug}/inquiries/{wp}.md"
authoritative_surface: "kitty-specs/{slug}/inquiries/"
---

# Line of inquiry {wp}
"""
_EVIDENCE = "# Evidence {wp}\n\nsource: https://example.org/{wp}\n\nInterpretation kept apart from the source.\n"
#: The back-edge sends work back, so the move names the review that asked for more.
_MORE_EVIDENCE = ("--review-feedback-file", "kitty-specs/{slug}/challenges/WP01/more-evidence.review.md")
_REVIEW = "---\nverdict: {verdict}\nopposed: true\n---\n\n# Opposed review of {wp}\n"


@dataclass(frozen=True)
class StepResult:
    """One row of the matrix."""

    step: str
    command: str
    result: str


@dataclass(frozen=True)
class MatrixStep:
    """A named CLI step, with what is written to the project before it runs."""

    name: str
    args: tuple[str, ...]
    prepare: Callable[[_Scratch], None] | None = None


class _Scratch:
    """A scratch repository with an isolated home, driven through this checkout's CLI."""

    def __init__(self, base: Path) -> None:
        self.root = base / "project"
        self.root.mkdir()
        home = base / "home"
        home.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "SPECIFY_REPO_ROOT"))}
        self.env.update(
            PYTHONPATH=os.pathsep.join(p for p in (str(_SRC), os.environ.get("PYTHONPATH")) if p),
            NO_COLOR="1",
            COLUMNS="200",
            HOME=str(home),
            USERPROFILE=str(home),
            SPEC_KITTY_HOME=str(home),
            XDG_CONFIG_HOME=str(home / ".config"),
            XDG_STATE_HOME=str(home / ".local" / "state"),
            XDG_CACHE_HOME=str(home / ".cache"),
            XDG_DATA_HOME=str(home / ".local" / "share"),
            GIT_AUTHOR_NAME="specimen",
            GIT_AUTHOR_EMAIL="specimen@example.org",
            GIT_COMMITTER_NAME="specimen",
            GIT_COMMITTER_EMAIL="specimen@example.org",
            GIT_CONFIG_NOSYSTEM="1",
            SPEC_KITTY_NO_UPGRADE_CHECK="1",
        )
        self.slug = _SLUG_HINT
        self.git("init", "-q", "-b", "main")
        self.git("commit", "-q", "--allow-empty", "-m", "root")

    def git(self, *args: str) -> str:
        return subprocess.run(["git", *args], cwd=self.root, env=self.env, check=True, capture_output=True, text=True).stdout.strip()

    def cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        argv = [sys.executable, "-m", "specify_cli", *(a.replace("{slug}", self.slug) for a in args)]
        return subprocess.run(argv, cwd=self.root, env=self.env, capture_output=True, text=True, timeout=300, check=False)

    @property
    def mission_dir(self) -> Path:
        return self.root / "kitty-specs" / self.slug

    def write(self, relative: str, text: str) -> None:
        path = self.mission_dir / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit_all(self, message: str) -> None:
        self.git("add", "-A")
        if self.git("status", "--porcelain"):
            self.git("commit", "-qm", message)


def _frame(scratch: _Scratch) -> None:
    scratch.write("question.md", _QUESTION)
    scratch.write("tasks.md", _TASKS)
    for wp in ("WP01", "WP02"):
        scratch.write(f"inquiries/{wp}.md", f"# {wp}\n")
        scratch.write(f"tasks/{wp}-line.md", _WP.format(wp=wp, slug=scratch.slug))
    scratch.commit_all("frame the question")


def _evidence(scratch: _Scratch) -> None:
    for wp in ("WP01", "WP02"):
        scratch.write(f"evidence/{wp}.md", _EVIDENCE.format(wp=wp))
    scratch.commit_all("evidence")


def _review(verdict: str, *wps: str) -> Callable[[_Scratch], None]:
    def write(scratch: _Scratch) -> None:
        for wp in wps:
            scratch.write(f"challenges/{wp}/{verdict}.review.md", _REVIEW.format(verdict=verdict, wp=wp))
        scratch.commit_all(f"opposed review: {verdict}")

    return write


def _findings(scratch: _Scratch) -> None:
    scratch.write("findings.md", "# Findings\n\nWP01 accepted; WP02 rejected, and why.\n")
    scratch.commit_all("publish findings")


def _move(wp: str, to: str) -> tuple[str, ...]:
    return ("agent", "tasks", "move-task", wp, "--to", to, "--mission", "{slug}", "--agent", _AGENT, "--note", f"specimen: {to}")


def _next(event: str | None = None) -> tuple[str, ...]:
    args = ("next", "--agent", _AGENT, "--mission", "{slug}", "--result", "success", "--json")
    return (*args, "--event", event) if event else args


def matrix_steps() -> tuple[MatrixStep, ...]:
    """The steps of research R-8, in order."""
    return (
        MatrixStep("init", ("init", "--non-interactive", "--ai", _AGENT)),
        MatrixStep(
            "supply",
            ("mission-type", "add", str(SPECIMEN_PACK_ROOT), "--mission-type", SPECIMEN_MISSION_TYPE, "--trust-assets", "--json"),
            lambda s: s.commit_all("init"),
        ),
        MatrixStep("create", ("agent", "mission", "create", _SLUG_HINT, "--mission-type", SPECIMEN_MISSION_TYPE, "--json"), lambda s: s.commit_all("supply")),
        MatrixStep("work packages", ("agent", "mission", "finalize-tasks", "--mission", "{slug}", "--json"), _frame),
        MatrixStep("step: investigate", _next()),
        MatrixStep("proposed->investigating", _move("WP01", "investigating")),
        MatrixStep("investigating->challenged (guard)", _move("WP01", "challenged"), _evidence),
        MatrixStep("challenged->investigating (back-edge)", (*_move("WP01", "investigating"), *_MORE_EVIDENCE), _review("more-evidence", "WP01")),
        MatrixStep("investigating->challenged (again)", _move("WP01", "challenged")),
        MatrixStep("challenged->accepted", _move("WP01", "accepted"), _review("accept", "WP01")),
        MatrixStep("WP02 proposed->investigating", _move("WP02", "investigating")),
        MatrixStep("WP02 investigating->challenged", _move("WP02", "challenged")),
        MatrixStep("challenged->rejected", _move("WP02", "rejected"), _review("reject", "WP02")),
        MatrixStep("step: challenge-findings", _next()),
        MatrixStep("step: publish-findings", _next("all_decided")),
        MatrixStep("step: end", _next("published"), _findings),
    )


def _refusal_code(output: str) -> str:
    """The refusal code a failed command names: a JSON code field first, else the first upper-snake identifier."""
    for line in (output, *output.splitlines()):
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if not isinstance(data, dict):
            continue
        code = next((value for key in _CODE_KEYS if isinstance(value := data.get(key), str) and value), None)
        if code is not None:
            return code
    match = _CODE.search(output)
    return match.group(1) if match else "UNNAMED"


def _adopt_slug(scratch: _Scratch, stdout: str) -> None:
    """After ``create``, run the later steps against the slug Core recorded."""
    try:
        data = json.loads(stdout)
    except ValueError:
        return
    slug = data.get("mission_slug") if isinstance(data, dict) else None
    if isinstance(slug, str) and slug:
        scratch.slug = slug


def _command(step: MatrixStep) -> str:
    return "spec-kitty " + " ".join(a if a != str(SPECIMEN_PACK_ROOT) else "<pin>/packs/analysis-research" for a in step.args)


def _run_step(scratch: _Scratch, step: MatrixStep) -> str:
    if step.prepare is not None:
        step.prepare(scratch)
    completed = scratch.cli(*step.args)
    if completed.returncode != 0:
        return f"refused {_refusal_code(completed.stdout + completed.stderr)}"
    if step.name == "create":
        _adopt_slug(scratch, completed.stdout)
    return "ok"


def run_matrix(base: Path | None = None) -> list[StepResult]:
    """Run every step in a scratch project under ``base`` (a fresh temporary directory by default)."""
    with tempfile.TemporaryDirectory(prefix="specimen-matrix-") as scratch_dir:
        scratch = _Scratch(Path(base) if base is not None else Path(scratch_dir))
        results: list[StepResult] = []
        refused = False
        for step in matrix_steps():
            result = "not reached" if refused else _run_step(scratch, step)
            refused = refused or result != "ok"
            results.append(StepResult(step.name, _command(step), result))
        return results


def render_table(results: Sequence[StepResult]) -> str:
    """A plain-text table: step, result, command."""
    width = max(len(r.step) for r in results)
    result_width = max(len(r.result) for r in results)
    lines = [f"{'step'.ljust(width)}  {'result'.ljust(result_width)}  command"]
    lines += [f"{r.step.ljust(width)}  {r.result.ljust(result_width)}  {r.command}" for r in results]
    first = next((r for r in results if r.result.startswith("refused")), None)
    lines.append(f"first refusal: {first.step}: {first.result}" if first else "first refusal: none")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tests._support.specimen_matrix", description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--json", action="store_true", help="print the matrix as JSON")
    options = parser.parse_args(argv)
    results = run_matrix()
    if options.json:
        first = next((r for r in results if r.result.startswith("refused")), None)
        print(json.dumps({"steps": [asdict(r) for r in results], "first_refusal": asdict(first) if first else None}, indent=2))
    else:
        print(render_table(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
