"""Walk one research-inquiry Mission (Open Packs, analysis-research) with the real CLI, in a project without Charter.

    inquiry.py <pack root> <project dir>

Three lines: WP01 accepted, WP02 rejected after a challenge, WP03 rejected as out of scope with no commit of its own.
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

PACK, PLACE = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
sys.argv = [sys.argv[0], "show", "research-inquiry", str(PLACE)]
import walk  # noqa: E402
from walk import commit, next_, note, put, run, sk  # noqa: E402

INV, REV = "claude:model:investigator", "codex:model:opponent"
LINE = """---
work_package_id: {wp}
title: {title}
dependencies: []
owned_files:
- kitty-specs/{slug}/evidence/{wp}.md
- kitty-specs/{slug}/challenges/{wp}/**
authoritative_surface: kitty-specs/{slug}/evidence/
create_intent:
- kitty-specs/{slug}/evidence/{wp}.md
execution_mode: planning_artifact
---
# {title}
"""


def move(wp: str, to: str, who: str) -> None:
    sk("agent", "tasks", "move-task", wp, "--to", to, "--mission", walk.slug, "--agent", who, tail=8)
    walk.board()


def evidence(wp: str) -> str:
    text = f"# {wp}\n\nsource: Smith 2020, section 3\n"
    put(f"evidence/{wp}.md", text)
    # The challenge file cites the evidence file by its digest: the pack's own guard compares the two.
    return hashlib.sha256(text.encode()).hexdigest()  # noqa: TID251 - a file digest the authored guard reads, not a Core content hash


def lines() -> None:
    note("WP01 through the verb the prompt names; WP02 by the declared move")
    sk("agent", "action", "implement", "WP01", "--mission", walk.slug, "--agent", INV, tail=10)
    walk.board()
    if walk.state("WP01") != "investigating":
        move("WP01", "investigating", INV)
    move("WP02", "investigating", INV)
    note("WP03 is out of scope: rejected with no commit of its own")
    move("WP03", "rejected", INV)
    note("Submission without evidence, then with it")
    move("WP01", "challenged", INV)
    digest = {}
    for wp in ("WP01", "WP02"):
        digest[wp] = evidence(wp)
        commit(f"evidence for {wp}")
        move(wp, "challenged", INV)
    next_("--result", "success")
    note("The opposed review")
    sk("agent", "action", "review", "WP01", "--mission", walk.slug, "--agent", REV, tail=15)
    move("WP01", "accepted", REV)
    for wp, verdict, to in (("WP01", "accept", "accepted"), ("WP02", "reject", "rejected")):
        put(f"challenges/{wp}/opponent-1.review.md", f"stance: opposed\nverdict: {verdict}\nevidence-sha256: {digest[wp]}\n")
        commit(f"challenge {wp}")
        move(wp, to, REV)
    next_("--result", "success", "--event", "all_decided")


def main() -> None:
    PLACE.mkdir(parents=True)
    run("git", "init", "-q", "-b", "main")
    run("git", "config", "user.name", "Tester")
    run("git", "config", "user.email", "tester@example.invalid")
    (PLACE / "README.md").write_text("# Lab\n", encoding="utf-8")
    commit("start")
    run(walk.CLI, "init", ".", "--ai", "claude", "--non-interactive")
    sk("mission-type", "add", str(PACK), "--mission-type", "research-inquiry", "--trust-assets")
    commit("supply")
    note("Create and frame")
    if not walk.create():
        return
    next_("--result", "success")
    put("question.md", "Does it hold?\n")
    for wp in ("WP01", "WP02", "WP03"):
        put(f"inquiries/{wp}.md", f"{wp}: a sub-question\n")
        put(f"tasks/{wp}-line.md", LINE.format(wp=wp, title=f"Line {wp}", slug=walk.slug))
    commit("framed")
    sk("agent", "mission", "finalize-tasks", "--mission", walk.slug, tail=25)
    walk.board()
    next_("--result", "success")
    next_()
    if "none" in PLACE.name:
        note("Every line is out of scope")
        for wp in ("WP01", "WP02", "WP03"):
            move(wp, "rejected", INV)
        next_("--result", "success")
        next_("--result", "success", "--event", "all_decided")
    else:
        lines()
    note("Publish")
    put("findings.md", "One held, one did not, one was out of scope.\n")
    commit("findings")
    next_("--result", "success", "--event", "published")
    next_()
    note("Acceptance and consolidation")
    sk("accept", "--mission", walk.slug, "--mode", "local", tail=40)
    commit("the ledger")
    sk("consolidate", "--mission", walk.slug, "--dry-run", tail=30)
    sk("consolidate", "--mission", walk.slug, tail=40)
    walk.board()
    print(subprocess.run(["git", "log", "--oneline", "--stat", "-6", "main"], cwd=PLACE, text=True, capture_output=True).stdout[-3000:])


main()
