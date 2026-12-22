"""Release publication through GitHub Releases and the Pages release index (ADR 2026-12-15-1).

Reads the parsed workflows and asserts the ordering and integrity guarantees of the job graph:
nothing is published before the build is verified, the index has one deployer, and every copy
of the index URL equals the one the CLI uses. Replaces the PyPI publication tests. The
spec-kitty-services companion is retired (ADR 2026-10-29-1, Amendment 2026-12-19), so a release
carries the CLI only.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from specify_cli.distribution.release_index import RELEASE_INDEX_URL

pytestmark = pytest.mark.fast

_ROOT = Path(__file__).resolve().parents[2]
_WORKFLOWS = _ROOT / ".github" / "workflows"
_RELEASE_CREATE = "gh release create"


def _load(name: str) -> dict[str, Any]:
    return dict(yaml.safe_load((_WORKFLOWS / name).read_text(encoding="utf-8")))


@pytest.fixture(scope="module")
def jobs() -> dict[str, Any]:
    return dict(_load("release.yml")["jobs"])


def _needs(job: dict[str, Any]) -> set[str]:
    needs = job.get("needs", [])
    return {needs} if isinstance(needs, str) else set(needs)


def _ancestors(jobs: dict[str, Any], name: str) -> set[str]:
    seen: set[str] = set()
    stack = list(_needs(jobs[name]))
    while stack:
        current = stack.pop()
        if current not in seen:
            seen.add(current)
            stack.extend(_needs(jobs[current]))
    return seen


def _release_jobs(jobs: dict[str, Any]) -> dict[str, Any]:
    return {n: j for n, j in jobs.items() if any(_RELEASE_CREATE in str(s.get("run", "")) for s in j.get("steps", []))}


def _step_runs(job: dict[str, Any]) -> str:
    return "\n".join(str(step.get("run", "")) for step in job.get("steps", []))


def test_nothing_is_published_to_pypi(jobs: dict[str, Any]) -> None:
    text = (_WORKFLOWS / "release.yml").read_text(encoding="utf-8")
    assert "gh-action-pypi-publish" not in text
    assert "twine upload" not in text
    assert not any(job.get("environment") for job in jobs.values())


def test_the_release_is_created_only_after_the_build_succeeded(jobs: dict[str, Any]) -> None:
    publishers = _release_jobs(jobs)
    assert len(publishers) == 1, sorted(publishers)
    ((name, job),) = publishers.items()
    assert {"nightly-gate", "build-release"} <= _ancestors(jobs, name)
    assert "needs.build-release.result == 'success'" in str(job["if"])
    # The downloaded files are re-verified against the build's checksums before publication.
    assert "sha256sum -c SHA256SUMS.txt" in _step_runs(job)


def _step_index(steps: list[dict[str, Any]], needle: str) -> int:
    (index,) = [i for i, s in enumerate(steps) if needle in str(s.get("run", ""))]
    return index


def test_the_release_is_a_draft_until_every_asset_verified(jobs: dict[str, Any]) -> None:
    (job,) = _release_jobs(jobs).values()
    steps = job["steps"]
    create = _step_index(steps, _RELEASE_CREATE)
    upload = _step_index(steps, "gh release upload")
    verify = _step_index(steps, "github_release_assets.py verify")
    publish = _step_index(steps, "--draft=false")
    assert create < upload < verify < publish == len(steps) - 1
    assert "--draft" in steps[create]["run"]
    # Nothing is overwritten: the upload goes through the collision plan and never clobbers.
    assert "github_release_assets.py plan" in steps[upload]["run"]
    assert "--clobber" not in _step_runs(job)
    files = set(steps[upload]["run"].split())
    assert {"dist/*.whl", "dist/*.tar.gz", "SHA256SUMS.txt", "sbom.cdx.json"} <= files
    assert "--sums SHA256SUMS.txt" in steps[verify]["run"]
    assert "steps.release_channel.outputs.is_prerelease" in str(steps[publish]["env"])


def test_provenance_is_attested_before_anything_is_uploaded(jobs: dict[str, Any]) -> None:
    (job,) = _release_jobs(jobs).values()
    steps = job["steps"]
    attest_index = next(i for i, s in enumerate(steps) if str(s.get("uses", "")).startswith("actions/attest-build-provenance@"))
    assert attest_index < _step_index(steps, _RELEASE_CREATE)
    attest = steps[attest_index]
    assert re.fullmatch(r"actions/attest-build-provenance@[0-9a-f]{40}", attest["uses"])
    assert {"dist/*.whl", "dist/*.tar.gz"} <= set(attest["with"]["subject-path"].split())
    assert job["permissions"].get("attestations") == "write"
    assert job["permissions"].get("id-token") == "write"


def test_id_token_rights_exist_only_on_the_release_job(jobs: dict[str, Any]) -> None:
    (release_name,) = _release_jobs(jobs)
    holders = {n for n, j in jobs.items() if (j.get("permissions") or {}).get("id-token") == "write"}
    assert holders == {release_name}


def test_the_index_is_deployed_by_the_one_pages_deployer_after_the_release(jobs: dict[str, Any]) -> None:
    (release_name,) = _release_jobs(jobs)
    deployers = [name for name in sorted(p.name for p in _WORKFLOWS.glob("*.yml")) if "actions/deploy-pages@" in (_WORKFLOWS / name).read_text(encoding="utf-8")]
    assert deployers == ["docs-pages.yml"]

    dispatchers = [n for n, j in jobs.items() if "gh workflow run docs-pages.yml" in _step_runs(j)]
    assert len(dispatchers) == 1
    assert release_name in _ancestors(jobs, dispatchers[0])

    # The deployer generates the index and its build adds it to the Pages artifact, after the gates.
    pages = _load("docs-pages.yml")["jobs"]
    generator = next(n for n, j in pages.items() if "build_simple_index.py build" in _step_runs(j))
    assert generator in _needs(pages["build"])
    assert pages["build"]["with"]["release-index-artifact"] == "release-index"
    build = _load("docs-site-build.yml")["jobs"]["build"]["steps"]
    names = [s.get("name", "") for s in build]
    add = names.index("Add the release index (simple/) to the Pages artifact")
    link_gate = next(i for i, name in enumerate(names) if name.startswith("Built-site link gate"))
    assert link_gate < add
    assert add < names.index("Upload the built site as the Pages artifact")
    assert build[add]["with"]["path"] == "site/dist/simple"


def test_installability_is_verified_through_the_index_after_it_is_redeployed(jobs: dict[str, Any]) -> None:
    verifiers = [n for n, j in jobs.items() if "check_exact_install.py" in _step_runs(j) and "--from-index" in _step_runs(j)]
    assert len(verifiers) == 1
    (verifier,) = verifiers
    dispatcher = next(n for n, j in jobs.items() if "gh workflow run docs-pages.yml" in _step_runs(j))
    assert dispatcher in _ancestors(jobs, verifier)
    run = _step_runs(jobs[verifier])
    assert 'build_simple_index.py check --index-url "${RELEASE_INDEX_URL}"' in run
    assert '--extra-index-url "${RELEASE_INDEX_URL}"' in run


def _assert_charter_extra_checked_by_uv_tool_and_by_uv_pip(job: dict[str, Any]) -> None:
    steps = job["steps"]
    runs = [str(step.get("run", "")) for step in steps]
    with_extra = [
        i for i, run in enumerate(runs) if "check_exact_install.py" in run and "--extra charter" in run and '--extra-index-url "${RELEASE_INDEX_URL}"' in run
    ]
    # Spec Kitty reports CHARTER_CLIENT_MISSING when the client does not import, so installed is not enough.
    assert all("--import-module openkitty_charter_client" in runs[i] for i in with_extra)
    by_uv_tool = [i for i in with_extra if re.search(r"--installer uv(\s|\\|$)", runs[i])]
    by_uv_pip = [i for i in with_extra if "--installer uv-pip" in runs[i]]
    assert len(by_uv_tool) == 1
    assert len(by_uv_pip) == 1
    # #8386: pip's --extra-index-url merges PyPI with the release index at equal priority, and
    # openkitty-charter-client has no owner on PyPI, so no charter-extra check may install with pip.
    assert len(with_extra) == 2, "a charter-extra check installs with pip"
    # The uv it runs is the pinned one, set up before the checks.
    pinned = [
        i for i, step in enumerate(steps) if re.fullmatch(r"astral-sh/setup-uv@[0-9a-f]{40}", str(step.get("uses", ""))) and (step.get("with") or {}).get("version")
    ]
    assert pinned and pinned[-1] < min(with_extra)


def test_the_charter_extra_is_verified_through_the_index_by_uv_tool_and_by_uv_pip(jobs: dict[str, Any]) -> None:
    # A2 (#8363): the governed journey's consumer installs spec-kitty-cli[charter] from the release index.
    (verifier,) = [n for n, j in jobs.items() if "check_exact_install.py" in _step_runs(j) and "--from-index" in _step_runs(j)]
    _assert_charter_extra_checked_by_uv_tool_and_by_uv_pip(jobs[verifier])


def test_the_charter_extra_is_verified_on_the_built_wheel_before_publication(jobs: dict[str, Any]) -> None:
    # A check that runs only after publication cannot stop a bad release.
    (builder,) = [n for n, j in jobs.items() if "python -m build" in _step_runs(j)]
    (publisher,) = _release_jobs(jobs)
    assert builder in _ancestors(jobs, publisher)
    assert "--from-index" not in _step_runs(jobs[builder])
    _assert_charter_extra_checked_by_uv_tool_and_by_uv_pip(jobs[builder])


def test_every_copy_of_the_index_url_equals_the_cli_constant() -> None:
    assert _load("release.yml")["env"]["RELEASE_INDEX_URL"] == RELEASE_INDEX_URL
    docs = [
        _ROOT / "README.md",
        _ROOT / "RELEASE_CHECKLIST.md",
        _ROOT / "docs" / "architecture" / "pip-vs-pipx-vs-uv.md",
        *sorted((_ROOT / "docs" / "guides" / "how-to" / "installation").glob("*.md")),
    ]
    for path in docs:
        text = path.read_text(encoding="utf-8")
        # Every index URL on a spec-kitty host (forks' example indexes are not copies).
        for url in re.findall(r"https://[\w.-]*spec-kitty[\w.-]*/simple/?", text):
            assert url.rstrip("/") + "/" == RELEASE_INDEX_URL, f"{path}: {url}"


def test_every_action_the_release_job_runs_is_pinned_to_a_commit(jobs: dict[str, Any]) -> None:
    # The job holds contents: write and id-token: write; a moved tag must not run code with them.
    (job,) = _release_jobs(jobs).values()
    for step in job["steps"]:
        uses = str(step.get("uses", ""))
        if uses and not uses.startswith("./"):
            assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", uses), uses
