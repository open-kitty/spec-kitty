"""usage: journey.py <run-dir> <activation> <token-file> <url> [stopped]

Governed Core journey against a live Charter, through the installed CLI of <run-dir>/venv.
Each check prints one line: PASS or GAP, then what was seen.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

run, activation, token, url = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
stopped = len(sys.argv) > 5
cli = str(run / "venv/bin/spec-kitty")
base = run / ("stopped" if stopped else "live")


def project(name: str, *, govern: bool = True, client: bool = True) -> tuple[Path, dict[str, str]]:
    work = base / name
    shutil.rmtree(work, ignore_errors=True)
    repo = work / "repo"
    repo.mkdir(parents=True)
    env = dict(
        os.environ,
        HOME=str(work / "home"), XDG_CONFIG_HOME=str(work / "xc"), XDG_CACHE_HOME=str(work / "xcache"), XDG_DATA_HOME=str(work / "xd"),
        SPEC_KITTY_NO_UPGRADE_CHECK="1", SPEC_KITTY_NON_INTERACTIVE="1", SPEC_KITTY_NO_NAG="1", NO_COLOR="1", COLUMNS="250",
        SPEC_KITTY_CHARTER_URL=url, SPEC_KITTY_CHARTER_TOKEN_FILE=token,
    )
    if not client:
        env["PYTHONPATH"] = str(work / "noclient")
        (work / "noclient/openkitty_charter_client").mkdir(parents=True)
        (work / "noclient/openkitty_charter_client/__init__.py").write_text("raise ImportError('hidden for the journey')\n")
    git = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True, text=True)  # noqa: E731
    for a in (("init", "-q", "-b", "trunk"), ("config", "user.name", "QA"), ("config", "user.email", "qa@example.invalid"),
              ("config", "commit.gpgsign", "false"), ("commit", "-q", "--allow-empty", "-m", "root")):
        git(*a)
    sk(repo, env, "init", "--ai", "claude", "--non-interactive")
    if govern:
        ptr = repo / ".kittify/charter/charter-service.json"
        ptr.parent.mkdir(parents=True, exist_ok=True)
        ptr.write_text(json.dumps({"activation_id": activation, "revision": "adopted"}))
    git("add", "-A")
    git("commit", "-q", "--allow-empty", "-m", "init")
    git("checkout", "-qb", "dev")
    return repo, env


def sk(repo: Path, env: dict[str, str], *a: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([cli, *a], cwd=repo, env=env, capture_output=True, text=True, timeout=600)


def create(repo: Path, env: dict[str, str], mt: str, name: str) -> subprocess.CompletedProcess[str]:
    return sk(repo, env, "agent", "mission", "create", name, "--mission-type", mt, "--topology", "single_branch", "--target-branch", "dev",
              "--friendly-name", name, "--purpose-tldr", name, "--purpose-context", "Fixture.", "--json")


def js(p: subprocess.CompletedProcess[str]) -> dict:
    t = p.stdout
    return json.JSONDecoder().raw_decode(t[t.index("{"):])[0]


def head(repo: Path) -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()


def report(ok: bool, what: str, seen: str) -> None:
    print(f"{'PASS' if ok else 'GAP '} {what}: {seen}")


if not stopped:
    repo, env = project("governed")
    p = create(repo, env, "software-dev", "demo")
    report(p.returncode == 0, "create software-dev from Charter", (p.stdout + p.stderr)[-300:] if p.returncode else "created")
    if p.returncode == 0:
        slug = js(p)["mission_slug"]
        fd = repo / "kitty-specs" / slug
        prov = (fd / "mission-type/provenance.yaml").read_text() if (fd / "mission-type/provenance.yaml").exists() else ""
        report("source: charter" in prov and activation in prov, "provenance records the activation", prov.replace("\n", " | ")[:300])
        (repo / "slug").write_text(slug)
        res = False
        for i in range(4):
            p = sk(repo, env, "next", "--agent", "claude", "--mission", slug, "--json", *(["--result", "success"] if res else []))
            res = True
            d = js(p) if "{" in p.stdout else {}
            pf = d.get("prompt_file")
            txt = Path(pf).read_text() if pf and Path(pf).exists() else ""
            gov = [ln for ln in txt.splitlines() if f"Charter activation {activation}" in ln][:1]
            if d.get("kind") == "step":
                report(bool(gov), f"next step {d.get('step_id')} carries Charter governance", (gov or ["no governance line"])[0][:200])
        subprocess.run(["git", "add", "-A"], cwd=repo)
        subprocess.run(["git", "commit", "-qm", "journey"], cwd=repo)
    repo2, env2 = project("not-in-force")
    h = head(repo2)
    p = create(repo2, env2, "qa", "other")
    out = p.stdout + p.stderr
    report(p.returncode != 0 and "CHARTER_MISSION_TYPE_NOT_IN_FORCE" in out and head(repo2) == h and not (repo2 / "kitty-specs").exists(),
           "qa refused not in force, nothing changed", out[-300:])
    repo3, env3 = project("no-client", client=False)
    p = create(repo3, env3, "software-dev", "demo")
    out = p.stdout + p.stderr
    report(p.returncode != 0 and "CHARTER_CLIENT_MISSING" in out, "without the client, governed create refused", out[-250:])
    repo4, env4 = project("ungoverned", govern=False)
    p = create(repo4, env4, "software-dev", "plain")
    report(p.returncode == 0, "ungoverned project creates a Mission without Charter", (p.stdout + p.stderr)[-250:] if p.returncode else "created")
    if p.returncode == 0:
        p = sk(repo4, env4, "agent", "tasks", "status", "--mission", js(p)["mission_slug"])
        report(p.returncode == 0, "ungoverned status works", f"rc {p.returncode}")
else:
    live = base.parent / "live/governed/repo"
    slug = (live / "slug").read_text().strip()
    env = dict(os.environ, HOME=str(live.parent / "home"), XDG_CONFIG_HOME=str(live.parent / "xc"), XDG_CACHE_HOME=str(live.parent / "xcache"),
               XDG_DATA_HOME=str(live.parent / "xd"), SPEC_KITTY_NO_UPGRADE_CHECK="1", SPEC_KITTY_NON_INTERACTIVE="1", SPEC_KITTY_NO_NAG="1",
               NO_COLOR="1", SPEC_KITTY_CHARTER_URL=url, SPEC_KITTY_CHARTER_TOKEN_FILE=token)
    h = head(live)
    p = sk(live, env, "next", "--agent", "claude", "--mission", slug, "--result", "success", "--json")
    out = p.stdout + p.stderr
    report(p.returncode != 0 and "CHARTER_NO_ANSWER" in out and head(live) == h, "service stopped: advancing next refused, HEAD unchanged", out[-300:])
    p = sk(live, env, "next", "--agent", "claude", "--mission", slug, "--json")
    report(p.returncode == 0, "service stopped: query-mode next still works", f"rc {p.returncode}")
    p = sk(live, env, "agent", "tasks", "status", "--mission", slug)
    report(p.returncode == 0, "service stopped: status still works", f"rc {p.returncode}")
