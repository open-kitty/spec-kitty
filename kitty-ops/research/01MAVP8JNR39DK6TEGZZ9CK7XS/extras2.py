#!/usr/bin/env python3
"""Second approved set (27 Dec): Q21 milestone, #6166 reparent. Usage: extras2.py [--live]"""
import json, subprocess, sys
LIVE = "--live" in sys.argv
R = "repos/open-kitty/spec-kitty"
D = "/tmp/claude-0/s/160715909993/scratchpad/apply/"
log = open(D + ("extras2_live.jsonl" if LIVE else "extras2_dry.jsonl"), "a")


def gh(args, inp=None, write=True):
    if write and not LIVE:
        print("DRY", " ".join(args)[:160]); return {"number": 0}
    p = subprocess.run(["gh", "api"] + args, input=inp, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(p.stderr.strip()[:300])
    return json.loads(p.stdout) if p.stdout.strip() else {}


def step(name, fn):
    try:
        fn(); log.write(json.dumps({"step": name, "ok": True}) + "\n"); print("ok", name)
    except Exception as e:
        log.write(json.dumps({"step": name, "error": str(e)}) + "\n"); print("ERR", name, e)


DESC = ("Done when: Core correctly consumes applicable definitions and governance, honours their requirements, "
        "obtains necessary input when required, and truthfully represents adherence or refusal; "
        "no universal per-step Charter call.\n\nFunctional milestone (Operator, 27 Dec 2026).")


def q21():
    have = [m for m in gh([f"{R}/milestones?state=all&per_page=100"], write=False)
            if m["title"] == "Reliable application of established governance"]
    m = have[0] if have else gh(["-X", "POST", f"{R}/milestones", "--input", "-"],
                                inp=json.dumps({"title": "Reliable application of established governance", "description": DESC}))
    for n in (8380, 8591):
        gh(["-X", "PATCH", f"{R}/issues/{n}", "-F", f"milestone={m['number']}"])
step("Q21 milestone + #8380 #8591", q21)


def reparent():
    for cid in (6961089914, 6984840771):  # #8135, #8204
        gh(["-X", "DELETE", f"{R}/issues/6166/sub_issue", "-F", f"sub_issue_id={cid}"])
        gh(["-X", "POST", f"{R}/issues/4437/sub_issues", "-F", f"sub_issue_id={cid}"])
step("reparent #8135 #8204 -> #4437", reparent)
