#!/usr/bin/env python3
"""Apply the Operator-approved Core triage dispositions (Op 01MAVP8J). Usage: apply.py [--live]"""
import json, subprocess, sys, time, re

LIVE = "--live" in sys.argv
R = "repos/open-kitty/spec-kitty"
D = "/tmp/claude-0/s/160715909993/scratchpad/apply/"
MS = {f"M{i}": n for i, n in zip(range(1, 14), range(17, 30))}
H = {3451, 3926, 6835, 2789, 4122, 6101, 5147, 7362, 3420, 5211, 3936}
log = open(D + ("log_live.jsonl" if LIVE else "log_dry.jsonl"), "a")


def gh(args, inp=None, write=True):
    if write and not LIVE:
        return {"dry": args}
    p = subprocess.run(["gh", "api"] + args, input=inp, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"gh api {' '.join(args)[:120]}: {p.stderr.strip()[:300]}")
    return json.loads(p.stdout) if p.stdout.strip() else {}


def rec(**k):
    log.write(json.dumps(k) + "\n"); log.flush(); print(json.dumps(k)[:220])


def live_issue(n):
    return gh([f"{R}/issues/{n}"], write=False)


def set_fields(n, cur, ch):
    if ch.get("type") and (cur.get("type") or {}).get("name") != ch["type"]:
        gh(["-X", "PATCH", f"{R}/issues/{n}", "-f", f"type={ch['type']}"])
    if ch.get("ms") and (cur.get("milestone") or {}).get("number") != MS[ch["ms"]]:
        gh(["-X", "PATCH", f"{R}/issues/{n}", "-F", f"milestone={MS[ch['ms']]}"])
    if ch.get("prio"):
        want = "priority:" + ch["prio"]
        have = [l["name"] for l in cur["labels"] if l["name"].startswith("priority:")]
        for old in have:
            if old != want:
                gh(["-X", "DELETE", f"{R}/issues/{n}/labels/{old}"])
        if want not in have:
            gh(["-X", "POST", f"{R}/issues/{n}/labels", "-f", f"labels[]={want}"])


def comment(repo, n, body):
    gh(["-X", "POST", f"repos/{repo}/issues/{n}/comments", "--input", "-"], inp=json.dumps({"body": body}))
    if LIVE:
        time.sleep(1.2)


def close(n, reason):
    gh(["-X", "PATCH", f"{R}/issues/{n}", "-f", "state=closed", "-f", f"state_reason={reason}"])


fieldplan = {int(k): v for k, v in json.load(open(D + "fieldplan.json")).items()}
items = {x["number"]: x for x in json.load(open(D + "apply_items.json"))}
only = [int(a) for a in sys.argv[1:] if a.isdigit()]

for n in sorted(set(fieldplan) | set(items)):
    if n in H or (only and n not in only):
        continue
    try:
        cur = live_issue(n)
        if cur["state"] != "open":
            rec(n=n, skip="not open", state=cur["state"]); continue
        it = items.get(n)
        ch = dict(fieldplan.get(n, {}))
        if it and it.get("type_new"):
            ch["type"] = it["type_new"]
        set_fields(n, cur, ch)
        if not it:
            rec(n=n, applied="fields", ch=ch); continue
        a = it["action"]
        if a == "move" or a.startswith("split"):
            body = it["move_body"].replace("@stijn-dejongh", "`stijn-dejongh`")
            new = gh(["-X", "POST", f"repos/{it['move_repo']}/issues", "--input", "-"],
                     inp=json.dumps({"title": it["move_title"], "body": body}))
            url = new.get("html_url", "{NEW_URL}")
            comment("open-kitty/spec-kitty", n, it["comment"].replace("{NEW_URL}", url))
            close(n, it.get("close_reason") or "not_planned")
            rec(n=n, applied="move", to=url, ch=ch)
        else:
            comment("open-kitty/spec-kitty", n, it["comment"])
            if a != "narrow":
                close(n, it["close_reason"] or "not_planned")
            rec(n=n, applied=a, ch=ch)
    except Exception as e:
        rec(n=n, error=str(e))
