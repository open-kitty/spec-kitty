"""usage: journey.py <run-dir> <activation> <token-file> <url> [stopped]

Governed Core journey against a live Charter, through the installed CLI of <run-dir>/venv.
Each check prints one line: PASS or GAP, then what was seen.
"""

import json
import os
import shutil
import subprocess
import sys
import urllib.request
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


def charter(path: str) -> tuple[dict, dict]:
    """One read of the live service, as the operator would make it: (body, headers)."""
    req = urllib.request.Request(f"{url}/api/v1{path}", headers={"Authorization": f"Bearer {Path(token).read_text().strip()}"})
    with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 -- loopback service under test
        return json.load(r), {k.lower(): v for k, v in r.headers.items()}


def state(repo: Path, env: dict[str, str], slug: str) -> str:
    return str(js(sk(repo, env, "next", "--agent", "claude", "--mission", slug, "--json")).get("mission_state"))


def changed(repo: Path, since: str) -> list[str]:
    return subprocess.run(["git", "diff", "--name-only", since, "HEAD"], cwd=repo, capture_output=True, text=True).stdout.split()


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
        import yaml  # the CLI's own dependency, in its venv
        recorded = yaml.safe_load(prov) or {}
        listed, headers = charter(f"/activations/{activation}/artifacts?kind=mission_type&state=active")
        served = (listed["revision"], listed["governanceFingerprint"], headers.get("charter-source-fingerprint"))
        report((recorded.get("revision"), recorded.get("governance_fingerprint"), recorded.get("source_fingerprint")) == served,
               "provenance names the revision and fingerprints Charter serves", f"recorded {recorded.get('revision')} | served {served[0]}")
        mt, _ = charter(f"/activations/{activation}/artifacts/mission_type/software-dev")
        frozen = yaml.safe_load(next((fd / "mission-type").glob("*.mission-type.yaml")).read_text())
        ids = lambda d, k: [s["id"] for s in d.get(k) or []]  # noqa: E731
        served_ids = [s["id"] for s in mt["missionType"]["steps"]]
        report(sorted(ids(frozen, "steps") + ids(frozen, "on_demand_steps")) == sorted(served_ids) and recorded.get("pack") == mt["packId"],
               "the Mission runs from the definition Charter serves", f"{len(served_ids)} steps, pack {mt['packId']}")
        if "requirementKinds" in mt["missionType"]:  # contract 0.2.0-rc.7 and later (Charter ADR-0092)
            served_kinds = [(k["prefix"], k["term"], k["coverage"]) for k in mt["missionType"]["requirementKinds"]]
            recorded_kinds = [(k["prefix"], k["term"], k["coverage"]) for k in frozen.get("requirement_kinds") or []]
            report(recorded_kinds == served_kinds and bool(served_kinds),
                   "the recorded requirement kinds are the ones Charter serves", " ".join(f"{p}:{c}" for p, _, c in served_kinds))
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
        # The refusal checks run on a fresh Mission, whose first advance nothing else holds back.
        p = create(repo, env, "software-dev", "refusals")
        fresh = js(p)["mission_slug"]
        (repo / "fresh").write_text(fresh)
        subprocess.run(["git", "add", "-A"], cwd=repo)
        subprocess.run(["git", "commit", "-qm", "fresh mission"], cwd=repo)
        before = state(repo, env, fresh)
        # A refusal from Charter itself: the project names an activation Charter does not hold.
        ptr = repo / ".kittify/charter/charter-service.json"
        ptr.write_text(json.dumps({"activation_id": "no-such-activation", "revision": "adopted"}))
        subprocess.run(["git", "commit", "-qam", "point at an activation Charter does not hold"], cwd=repo)
        h = head(repo)
        p = sk(repo, env, "next", "--agent", "claude", "--mission", fresh, "--result", "success", "--json")
        d = js(p) if "{" in p.stdout else {}
        report(p.returncode == 1 and d.get("error_code") == "CHARTER_ACTIVATION_NOT_FOUND" and state(repo, env, fresh) == before
               and set(changed(repo, h)) <= {f"kitty-specs/{fresh}/mission-events.jsonl"},
               "Charter refuses: advancing next refused, the run stays at its step", f"{d.get('error_code')}; state {before}")
        ptr.write_text(json.dumps({"activation_id": activation, "revision": "adopted"}))
        subprocess.run(["git", "commit", "-qam", "point back at the activation"], cwd=repo)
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
    supplied = os.environ.get("STANDALONE_DEFINITION")  # since Core consumes Mission Types (#8393), a project without Charter supplies one
    if supplied:
        p = sk(repo4, env4, "mission-type", "add", supplied)
        report(p.returncode == 0, "ungoverned project supplies a Mission Type definition (mission-type add)", (p.stdout + p.stderr)[-250:] if p.returncode else supplied)
    p = create(repo4, env4, "software-dev", "plain")
    report(p.returncode == 0, "ungoverned project creates a Mission without Charter", (p.stdout + p.stderr)[-250:] if p.returncode else "created")
    if p.returncode == 0:
        p = sk(repo4, env4, "agent", "tasks", "status", "--mission", js(p)["mission_slug"])
        report(p.returncode == 0, "ungoverned status works", f"rc {p.returncode}")
else:
    live = base.parent / "live/governed/repo"
    slug = (live / "fresh").read_text().strip()
    env = dict(os.environ, HOME=str(live.parent / "home"), XDG_CONFIG_HOME=str(live.parent / "xc"), XDG_CACHE_HOME=str(live.parent / "xcache"),
               XDG_DATA_HOME=str(live.parent / "xd"), SPEC_KITTY_NO_UPGRADE_CHECK="1", SPEC_KITTY_NON_INTERACTIVE="1", SPEC_KITTY_NO_NAG="1",
               NO_COLOR="1", SPEC_KITTY_CHARTER_URL=url, SPEC_KITTY_CHARTER_TOKEN_FILE=token)
    h, before = head(live), state(live, env, slug)
    p = sk(live, env, "next", "--agent", "claude", "--mission", slug, "--result", "success", "--json")
    out = p.stdout + p.stderr
    report(p.returncode != 0 and "CHARTER_NO_ANSWER" in out and state(live, env, slug) == before
           and set(changed(live, h)) <= {f"kitty-specs/{slug}/mission-events.jsonl"},
           "service stopped: advancing next refused, the run stays at its step", out[-300:])
    p = sk(live, env, "next", "--agent", "claude", "--mission", slug, "--json")
    report(p.returncode == 0, "service stopped: query-mode next still works", f"rc {p.returncode}")
    p = sk(live, env, "agent", "tasks", "status", "--mission", slug)
    report(p.returncode == 0, "service stopped: status still works", f"rc {p.returncode}")
    ptr = live / ".kittify/charter/charter-service.json"
    ptr.write_text(json.dumps({"activation_id": activation, "revision": "adopted", "on_unavailable": "report"}))
    subprocess.run(["git", "commit", "-qam", "report when Charter cannot be asked"], cwd=live)
    before = state(live, env, slug)
    p = sk(live, env, "next", "--agent", "claude", "--mission", slug, "--result", "success", "--json")
    report(p.returncode == 0 and state(live, env, slug) != before and "continues WITHOUT the governance" in p.stderr,
           "service stopped, report: next advances and says the governance is missing", (p.stderr.strip().splitlines() or ["(no stderr)"])[-1][:200])
