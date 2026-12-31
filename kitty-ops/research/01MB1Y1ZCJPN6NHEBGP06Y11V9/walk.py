"""Walk one Mission of the experiment's pack with the real CLI, printing every call and its answer.

    walk.py <glaze|show> <mission type> <new project dir>

The same acts are performed for a Mission Type and its renamed twins; step ids are printed with their original
name, so two transcripts differ only where Core behaved differently. Environment: SPEC_KITTY (the executable),
SPEC_KITTY_CHARTER_URL, SPEC_KITTY_CHARTER_TOKEN_FILE.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import build_packs_names as names

KIND, TYPE, PROJECT = sys.argv[1], sys.argv[2], Path(sys.argv[3])
CLI = os.environ.get("SPEC_KITTY", "spec-kitty")
BACK = {new: old for old, new in {**names.GLAZE_TWINS, **names.SHOW_TWINS, **names.CLAIMED_TWINS}.get(TYPE, {}).items()}
HIDE = ("agent", "mission_slug", "mission", "mission_type", "timestamp", "run_id", "origin", "prompt_file", "is_query", "authority", "progress")
slug = ""


def run(*argv: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, cwd=cwd or PROJECT, text=True, capture_output=True, check=False)


def clean(text: str) -> str:
    text = text.replace(str(PROJECT.resolve()), "<project>").replace(slug or "\0", "<mission>").replace(TYPE, "<type>")
    text = re.sub(r"\b[0-9a-f]{40}\b", "<sha>", text)
    for new, old in BACK.items():
        # Only where the text names a step; a bare word elsewhere is left as Core wrote it.
        text = re.sub(rf"(step |Step |to |')'?{re.escape(new)}'", lambda m, o=old, n=new: m.group(0).replace(n, o), text)
    return text


def note(text: str) -> None:
    print(f"\n## {text}")


def next_(*args: str, cwd: Path | None = None) -> dict:
    done = run(CLI, "next", "--agent", "claude", "--mission", slug, "--json", *args, cwd=cwd)
    try:
        answer = json.loads(done.stdout)
    except ValueError:
        print(f"$ next {' '.join(args)}\n  exit {done.returncode}  NOT JSON\n{clean(done.stdout + done.stderr)[:1500]}")
        return {}
    shown = {k: v for k, v in answer.items() if v not in (None, "", [], {}) and k not in HIDE}
    for key in ("step_id", "mission_state", "action", "preview_step"):
        if shown.get(key) in BACK:
            shown[key] = BACK[shown[key]]
    shown["events"] = [f"{e['event']}->{BACK.get(e['to'], e['to'])}" for e in answer.get("events") or []] or None
    print(f"$ next {' '.join(args)}\n  exit {done.returncode}")
    for key, value in shown.items():
        if value is not None:
            print(f"  {key}: {clean(json.dumps(value))}")
    prompt = answer.get("prompt_file")
    if prompt and Path(prompt).is_file():
        text = Path(prompt).read_text(encoding="utf-8")
        print(
            "  prompt:",
            "governed," if "Governance from Charter activation" in text else "NO GOVERNANCE,",
            "look-twice" if "look-twice" in text else "without look-twice",
        )
    if done.stderr.strip():
        print("  stderr:", clean(done.stderr.strip())[:600])
    return answer


def sk(*args: str, tail: int = 12, cwd: Path | None = None) -> str:
    done = run(CLI, *args, cwd=cwd)
    text = clean((done.stdout + done.stderr).strip())
    print(f"$ spec-kitty {clean(' '.join(args))}\n  exit {done.returncode}")
    print("\n".join("  | " + line for line in text.splitlines()[-tail:]))
    return done.stdout


def put(path: str, text: str) -> None:
    target = PROJECT / "kitty-specs" / slug / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    print(f"(write {path})")


def commit(message: str) -> None:
    run("git", "add", "-A")
    run("git", "commit", "-qm", message)
    print(f"(commit: {message})")


def setup() -> None:
    global slug
    for place in (PROJECT, PROJECT.with_name(PROJECT.name + "-clone")):
        if place.exists():
            sys.exit(f"{place} exists already; name a new project directory")
    PROJECT.mkdir(parents=True)
    run("git", "init", "-q", "-b", "main")
    run("git", "config", "user.name", "Tester")
    run("git", "config", "user.email", "tester@example.invalid")
    (PROJECT / "README.md").write_text("# Studio\n", encoding="utf-8")
    commit("start")
    run(CLI, "init", ".", "--ai", "claude", "--non-interactive")
    pointer = PROJECT / ".kittify/charter/charter-service.json"
    pointer.parent.mkdir(parents=True, exist_ok=True)
    pointer.write_text('{"activation_id": "gallery", "revision": "adopted", "on_unavailable": "refuse"}\n', encoding="utf-8")
    shown = run(CLI, "mission-type", "show", TYPE)
    digest = re.search(r"sha256:[0-9a-f]{64}", re.sub(r"\s+(?=[0-9a-f]+\b)", "", shown.stdout) or "")
    if digest is None:
        print("mission-type show gave no revision:\n", shown.stdout, shown.stderr)
    else:
        granted = run(CLI, "mission-type", "grant", "kiln-and-gallery", "--revision", digest.group(0), "--reason", "experiment")
        print("grant: exit", granted.returncode, "" if granted.returncode == 0 else granted.stdout + granted.stderr)
    commit("connect and grant")


def create(name: str = "first") -> bool:
    global slug
    done = run(CLI, "agent", "mission", "create", name, "--mission-type", TYPE, "--json")
    print(f"$ agent mission create {name} --mission-type <type>\n  exit {done.returncode}")
    try:
        made = json.loads(done.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        print(clean(done.stdout + done.stderr)[:1200])
        return False
    if "mission_slug" not in made:
        print("  " + clean(json.dumps(made))[:1200])
        return False
    slug = made["mission_slug"]
    home = PROJECT / "kitty-specs" / slug
    print("  says it created:", clean(", ".join(made.get("created_files") or [])))
    print("  of these, on disk:", ", ".join(Path(p).name for p in made.get("created_files") or [] if Path(p).exists()))
    print("  next_step:", clean(str(made.get("next_step"))))
    print("  plan_guard:", made.get("plan_guard"))
    print("  files:", ", ".join(sorted(str(p.relative_to(home)) for p in home.rglob("*") if p.is_file() and "mission-type" not in p.parts)))
    return True


def fresh_clone(label: str) -> Path:
    clone = PROJECT.with_name(PROJECT.name + "-clone")
    if clone.exists():
        shutil.rmtree(clone)
    run("git", "clone", "-q", str(PROJECT), str(clone))
    note(f"Resumption: a fresh clone, {label}")
    return clone


def glaze() -> None:
    note("Create")
    if not create():
        return
    note("Before the first step")
    next_()
    next_("--result", "success")
    note("mix-slip completed without its blocking output, then with it")
    next_("--result", "success")
    put("slip.md", "flint 40\n")
    next_("--result", "success")
    note("fire-tile: no event, an undeclared event, a guard that fails, a guard that passes")
    next_("--result", "success")
    next_("--result", "success", "--event", "nonsense")
    next_("--result", "success", "--event", "cooled")
    put("kiln-log.md", "signed: M\n")
    next_("--result", "success", "--event", "cooled")
    note("read-tile: reported failed, then sent back by its own event")
    next_("--result", "failed")
    next_()
    next_("--result", "success", "--event", "crazed")
    commit("the tile crazed")
    clone = fresh_clone("back at mix-slip")
    next_(cwd=clone)
    note("Round again, to the recipe")
    next_("--result", "success")
    next_("--result", "success", "--event", "cooled")
    next_("--result", "success", "--event", "holds")
    note("seal-recipe completed without its output, then with it; the Mission ends")
    next_("--result", "success")
    put("recipe.md", "it held\n")
    next_("--result", "success")
    next_()
    commit("sealed")
    note("Acceptance and consolidation")
    sk("accept", "--mission", slug, "--mode", "local", tail=25)
    sk("consolidate", "--mission", slug, tail=25)


PIECE = """---
work_package_id: {wp}
title: {title}
dependencies: []
owned_files:
- pieces/{wp}.md
authoritative_surface: pieces/
create_intent:
- pieces/{wp}.md
execution_mode: code_change
---
# {title}

Hang it.
"""


#: The same moves in the words of the variant that authors its own state names.
OWN = {"planned": "crated", "in_progress": "hanging", "for_review": "hung", "approved": "lit"}


def named(state: str) -> str:
    return OWN.get(state, state) if TYPE == "museum-show-own-states" else state


def move(wp: str, to: str, *extra: str) -> None:
    to = named(to)
    sk("agent", "tasks", "move-task", wp, "--to", to, "--mission", slug, "--agent", "claude:model:rigger", *extra, tail=8)
    board()


def emit(wp: str, to: str) -> None:
    to = named(to)
    args = ("agent", "status", "emit", wp, "--to", to, "--mission", slug, "--actor", "claude:model:rigger")
    sk(*args, tail=5)
    board()
    if TYPE.startswith("museum-show-claimed") and to == "for_review" and state(wp) != to:
        print("!! refused; repeated with --force, in this variant only, to observe what follows")
        sk(*args, "--force", "--reason", "experiment: pass the refusal above", tail=5)
        board()


def state(wp: str) -> str | None:
    done = run(CLI, "agent", "tasks", "status", "--mission", slug, "--json")
    try:
        return next((w.get("lane") for w in json.loads(done.stdout).get("work_packages", []) if w.get("id") == wp), None)
    except ValueError:
        return None


def board() -> None:
    done = run(CLI, "agent", "tasks", "status", "--mission", slug, "--json")
    try:
        data = json.loads(done.stdout)
        print("  board:", ", ".join(f"{w.get('id')}={w.get('lane')}" for w in data.get("work_packages", [])))
    except ValueError:
        print("  board: exit", done.returncode, clean(done.stdout + done.stderr)[:400])


def work(path: str, text: str, message: str) -> None:
    target = PROJECT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    commit(message)


def start(wp: str) -> None:
    """The piece's own declared way into in_progress, by move-task first and by status emit when that is refused."""
    if state(wp) == named("in_progress"):
        return
    if TYPE.startswith("museum-show-claimed"):
        move(wp, "claimed")
    move(wp, "in_progress")
    if state(wp) != named("in_progress"):
        emit(wp, "in_progress")


def show() -> None:
    note("Create")
    if not create():
        return
    note("choose-pieces, without pieces and then with two")
    next_("--result", "success")
    next_("--result", "success")
    for wp, title in (("WP01", "Vase"), ("WP02", "Bowl")):
        put(f"tasks/{wp}-{title.lower()}.md", PIECE.format(wp=wp, title=title))
    commit("two pieces")
    next_("--result", "success")
    note("The pieces are not work packages yet: finalize them, first without the spec.md this Mission does not declare")
    sk("agent", "mission", "finalize-tasks", "--mission", slug, tail=25)
    put("spec.md", "")
    commit("an empty spec.md")
    sk("agent", "mission", "finalize-tasks", "--mission", slug, tail=25)
    board()
    note("The Mission stands at hang-pieces and hands out a piece; the prompt names the command to claim it")
    answer = next_()
    answer = next_("--result", "success")
    prompt = answer.get("prompt_file")
    if prompt:
        for line in clean(Path(prompt).read_text(encoding="utf-8")).splitlines():
            if line.strip().startswith("spec-kitty "):
                print("  prompt says:", line.strip())
    sk("agent", "action", "implement", "WP01", "--mission", slug, "--agent", "claude:model:rigger", tail=6)
    board()
    note("The other routes to the declared move planned -> in_progress")
    start("WP01")
    note("An undeclared move, and the declared one")
    work("pieces/WP01.md", "vase\n", "WP01 hung")
    move("WP01", "approved")
    move("WP01", "for_review")
    emit("WP01", "for_review")
    note("The board runs ahead: WP01 is lit, once its label satisfies the authored guard, while the Mission still hangs pieces, and WP02 is still in its crate")
    emit("WP01", "approved")
    put("labels/WP01.md", "Vase\n")
    commit("label WP01")
    emit("WP01", "approved")
    next_()
    next_("--result", "success")
    note("WP02 is lit too: every piece is finished, and the Mission has not moved")
    sk("agent", "action", "implement", "WP02", "--mission", slug, "--agent", "claude:model:rigger", tail=6)
    start("WP02")
    work("pieces/WP02.md", "bowl\n", "WP02 hung")
    put("labels/WP02.md", "Bowl\n")
    commit("label WP02")
    emit("WP02", "for_review")
    emit("WP02", "approved")
    next_()
    note("Only the reported completion moves it, to the step that has no work packages")
    next_("--result", "success")
    next_("--result", "success", "--event", "dry")
    put("watch.md", "damp at three\n")
    note("The Mission goes back to the hanging although every piece is lit, and forward again on report")
    next_("--result", "success", "--event", "damp")
    commit("a damp night")
    clone = fresh_clone("back at hang-pieces with every piece lit")
    next_(cwd=clone)
    next_("--result", "success")
    next_("--result", "success", "--event", "dry")
    note("judge-light and open-doors")
    next_("--result", "success")
    next_("--result", "success")
    put("notice.md", "open\n")
    next_("--result", "success")
    next_()
    commit("open")
    note("Acceptance and consolidation")
    sk("accept", "--mission", slug, "--mode", "local", tail=30)
    note("The matrix finalize-tasks wrote holds one placeholder criterion; it is recorded as passed so that acceptance can go on")
    sk(
        "agent",
        "mission",
        "acceptance-verdict",
        "--mission",
        slug,
        "--criterion",
        "AC-001",
        "--result",
        "pass",
        "--actor",
        "curator",
        "--verification-method",
        "manual_check",
        "--evidence",
        "watch.md",
        tail=12,
    )
    sk("accept", "--mission", slug, "--mode", "local", tail=30)
    sk("consolidate", "--mission", slug, tail=25)


if __name__ == "__main__":
    setup()
    {"glaze": glaze, "show": show}[KIND]()
