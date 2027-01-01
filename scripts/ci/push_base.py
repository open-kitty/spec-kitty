"""The diff base of a push to main: the last main commit whose run of this workflow finished.

On a push, ``ci-modules.yml`` and ``ci-router.yml`` select what to test from the changed paths.
Diffing against ``github.event.before`` (the previous tip) loses changes whenever a run was
cancelled or dropped as a superseded pending run: the next run then tests only its own push.
This resolves the base instead to the newest main commit whose run of the same workflow
*finished* (``success`` or ``failure``; a cancelled or skipped run tested nothing), provided it
is an ancestor of the commit under test. The newest run then covers every change since main was
last verified (Operator ruling 2026-12-28).

``--success-only`` counts a green run alone. The selection workflows above re-run what a red run
selected because its changes are still in the diff of their own jobs' inputs; a caller that skips
work which used to run on every push (the wheel build, the Windows suite) must not take a red
run as proof, or a broken main would read green after the next unrelated push.

Fail-closed: when no such commit is found, or GitHub cannot be read, it reports ``full=true`` and
the caller selects everything. Standard library only; it calls the ``gh`` CLI the runner provides.

Writes ``base=<sha>`` and ``full=true|false`` to ``$GITHUB_OUTPUT`` (or prints them).
Invoked as ``python3 scripts/ci/push_base.py --workflow ci-modules.yml --head <sha>``.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections.abc import Callable, Iterable, Mapping
from typing import Any

#: Run conclusions that mean the run tested its commit, whatever the verdict.
FINISHED_CONCLUSIONS = frozenset({"success", "failure"})
#: The only conclusion a caller may build on when it uses the base to skip work that always ran
#: before: a failed run has not verified its commit (and may have stopped at its first failure).
VERIFIED_CONCLUSIONS = frozenset({"success"})
#: How many recent completed push runs are considered before giving up (fail-closed to full).
RUN_WINDOW = 50

Runs = Callable[[], Iterable[Mapping[str, Any]]]
IsAncestor = Callable[[str], bool]


def resolve_base(
    runs: Iterable[Mapping[str, Any]],
    head: str,
    is_ancestor: IsAncestor,
    conclusions: frozenset[str] = FINISHED_CONCLUSIONS,
) -> str | None:
    """The head SHA of the newest finished run that is an ancestor of *head*, or ``None``.

    *runs* are newest first. A run on *head* itself is skipped (a re-run would otherwise diff
    against itself and select nothing). *conclusions* are the verdicts that count as finished.
    """
    for run in runs:
        sha = str(run.get("head_sha") or "")
        if not sha or sha == head or run.get("conclusion") not in conclusions:
            continue
        if is_ancestor(sha):
            return sha
    return None


def _gh_json(path: str) -> Any:
    result = subprocess.run(["gh", "api", path], capture_output=True, text=True, check=True, timeout=60)
    return json.loads(result.stdout)


def _github_runs(repo: str, workflow: str, branch: str) -> list[Mapping[str, Any]]:
    query = f"repos/{repo}/actions/workflows/{workflow}/runs?branch={branch}&event=push&status=completed&per_page={RUN_WINDOW}"
    payload = _gh_json(query)
    return list(payload.get("workflow_runs") or [])


def _github_is_ancestor(repo: str, head: str) -> IsAncestor:
    def is_ancestor(sha: str) -> bool:
        status = str(_gh_json(f"repos/{repo}/compare/{sha}...{head}").get("status"))
        return status == "ahead"

    return is_ancestor


def _write_outputs(base: str | None) -> None:
    lines = [f"base={base or ''}", f"full={'false' if base else 'true'}"]
    target = os.environ.get("GITHUB_OUTPUT")
    if target:
        with open(target, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    print("\n".join(lines))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--workflow", required=True, help="the workflow file name, e.g. ci-modules.yml")
    parser.add_argument("--head", required=True, help="the commit under test (github.sha)")
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    parser.add_argument("--branch", default="main")
    parser.add_argument(
        "--success-only",
        action="store_true",
        help="count only a green run as the base: for callers that skip work on the strength of it",
    )
    args = parser.parse_args(argv)
    conclusions = VERIFIED_CONCLUSIONS if args.success_only else FINISHED_CONCLUSIONS
    verdict = "was green" if args.success_only else "finished"
    base: str | None = None
    try:
        base = resolve_base(_github_runs(args.repo, args.workflow, args.branch), args.head, _github_is_ancestor(args.repo, args.head), conclusions)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        print(f"::warning title=push base::could not read the last run of {args.workflow} that {verdict} ({exc}); selecting everything")
    if base is None:
        print(f"::notice title=push base::no run of {args.workflow} on an ancestor of {args.head[:12]} {verdict}; selecting everything")
    else:
        print(f"::notice title=push base::{args.workflow} selects the changes since {base[:12]}, the last main commit whose run {verdict}")
    _write_outputs(base)
    return 0


if __name__ == "__main__":
    sys.exit(main())
