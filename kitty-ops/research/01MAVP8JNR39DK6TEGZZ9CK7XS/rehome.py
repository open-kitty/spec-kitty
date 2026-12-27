#!/usr/bin/env python3
"""Q22 re-home (27 Dec). Usage: rehome.py [--live]"""
import json, subprocess, sys
LIVE="--live" in sys.argv; R="repos/open-kitty/spec-kitty"
plan=json.load(open("/tmp/claude-0/s/160715909993/scratchpad/rehome/plan.json"))
log=open("/tmp/claude-0/s/160715909993/scratchpad/rehome/"+("live.jsonl" if LIVE else "dry.jsonl"),"a")
def gh(a):
    if not LIVE: print("DRY"," ".join(a)); return
    p=subprocess.run(["gh","api"]+a,capture_output=True,text=True)
    if p.returncode: raise RuntimeError(p.stderr[:200])
seen=set()
for e in plan:
    n=e["number"]
    if e.get("skip") or (n,e["remove"]) in seen: continue
    seen.add((n,e["remove"]))
    try:
        cur=json.loads(subprocess.run(["gh","api",f"{R}/issues/{n}"],capture_output=True,text=True).stdout)
        if cur["state"]!="open": log.write(json.dumps({"n":n,"skip":"closed"})+"\n"); continue
        have=[l["name"] for l in cur["labels"]]
        for a in e["add"]:
            if a not in have: gh(["-X","POST",f"{R}/issues/{n}/labels","-f",f"labels[]={a}"])
        if e["remove"] in have: gh(["-X","DELETE",f"{R}/issues/{n}/labels/{e['remove']}"])
        log.write(json.dumps({"n":n,"ok":e})+"\n")
    except Exception as x: log.write(json.dumps({"n":n,"error":str(x)})+"\n")
