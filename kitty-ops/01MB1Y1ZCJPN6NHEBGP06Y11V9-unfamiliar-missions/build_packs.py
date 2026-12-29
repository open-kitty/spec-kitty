"""Write the experiment's pack: two unfamiliar Mission Types, and twins that differ only in step ids.

The twins are produced by renaming, so nothing but the ids can differ.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from build_packs_names import CLAIMED_TWINS, GLAZE_TWINS, SHOW_TWINS

OUT = Path(sys.argv[1])

GLAZE = """\
schema_version: '1.0'
id: glaze-trial
title: Glaze trial
description: Find out whether a glaze suits a clay body, by firing tiles until one holds or the glaze is given up.
content: |-
  A glaze trial has no work packages. A potter mixes a slip, fires a tile, reads the tile, and either mixes
  again, seals the recipe or gives the glaze up.
steps:
- id: mix-slip
  title: Mix the slip
  description: Write down what goes into the slip.
  role: potter
  prompt_path: steps/mix-slip.prompt.md
  expected_output_artifacts:
  - artifact_key: output.slip.mixed
    artifact_class: output
    path_pattern: slip.md
    blocking: true
- id: fire-tile
  title: Fire a tile
  description: Fire one tile with the slip and keep the kiln log.
  role: potter
  prompt_path: steps/fire-tile.prompt.md
  expected_input_artifacts:
  - artifact_key: output.slip.mixed
    path_pattern: slip.md
    blocking: true
  transitions:
  - to: read-tile
    event: cooled
    guard:
    - ref: kiln-log-signed
  - to: mix-slip
    event: shattered
- id: read-tile
  title: Read the tile
  description: Judge the tile.
  role: critic
  prompt_path: steps/read-tile.prompt.md
  transitions:
  - to: seal-recipe
    event: holds
  - to: mix-slip
    event: crazed
  - to: end
    event: given_up
- id: seal-recipe
  title: Seal the recipe
  description: Write the recipe that held.
  role: potter
  prompt_path: steps/seal-recipe.prompt.md
  expected_output_artifacts:
  - artifact_key: output.recipe.sealed
    artifact_class: output
    path_pattern: recipe.md
    blocking: true
"""

SHOW = """\
schema_version: '1.0'
id: museum-show
title: Museum show
description: Hang the pieces of a show, keep watch over a quiet night, and open the doors.
content: |-
  Each piece is a Work Package. The show's own steps are not the pieces' states: the night watch comes after the
  hanging whatever state the pieces are in, and a cold night sends the show back to the hanging.
work_package_lifecycle:
  lifecycle: museum-piece
steps:
- id: choose-pieces
  title: Choose the pieces
  description: Write one work package for each piece.
  role: curator
  prompt_path: steps/choose-pieces.prompt.md
  expected_output_artifacts:
  - artifact_key: output.pieces.chosen
    artifact_class: output
    path_pattern: tasks/WP*.md
    blocking: true
- id: hang-pieces
  title: Hang the pieces
  description: Hang each piece.
  role: rigger
  prompt_path: steps/hang-pieces.prompt.md
  work_package_moves:
  - transition: {from: planned, to: in_progress}
  - transition: {from: in_progress, to: for_review}
  completes_when:
    work_packages_in: [for_review, approved]
- id: night-watch
  title: Night watch
  description: Sit with the show for a night and log the humidity.
  role: warden
  prompt_path: steps/night-watch.prompt.md
  expected_output_artifacts:
  - artifact_key: output.watch.logged
    artifact_class: output
    path_pattern: watch.md
    blocking: true
  transitions:
  - to: judge-light
    event: dry
  - to: hang-pieces
    event: damp
- id: judge-light
  title: Judge the light
  description: Judge how each piece is lit.
  role: critic
  prompt_path: steps/judge-light.prompt.md
  work_package_moves:
  - transition: {from: for_review, to: approved}
  - transition: {from: for_review, to: in_progress}
  completes_when:
    work_packages_in: [approved]
- id: open-doors
  title: Open the doors
  description: Write the notice and open.
  role: curator
  prompt_path: steps/open-doors.prompt.md
  expected_output_artifacts:
  - artifact_key: output.notice.posted
    artifact_class: output
    path_pattern: notice.md
    blocking: true
"""

PIECE = """\
schema_version: '1.0'
id: {id}
title: Museum piece
description: A piece is in its crate, being hung, hung, or lit.
initial: {crated}
states:
- id: {crated}
  title: In its crate
- id: {hanging}
  title: Being hung
- id: {hung}
  title: Hung
- id: {lit}
  title: Lit
  terminal: true
transitions:
- {{from: {crated}, to: {hanging}, event: uncrate}}
- {{from: {hanging}, to: {hung}, event: level}}
- from: {hung}
  to: {lit}
  event: light
  guard:
  - ref: label-written
- {{from: {hung}, to: {hanging}, event: rehang}}
"""

TACTIC = """\
schema_version: '1.0'
id: look-twice
name: Look twice
purpose: Look once in daylight and once under the lamp before you decide.
steps:
- title: Look in daylight
  description: Hold it to the window.
- title: Look under the lamp
  description: Hold it to the lamp.
"""

GUARD = """\
schema_version: '1.0'
id: {id}
title: {title}
description: {title}. Reads parameters.repository_root and parameters.mission_directory; fails closed.
interface: guard/1
implemented_by: asset:{id}-check
limits:
  timeout_seconds: 30
  network: false
on_indeterminate: block
"""

ASSET = """\
id: {id}-check
mime: text/x-python
path: {file}
title: {title} (guard/1)
executable:
  runtime: python
  min_version: '3.11'
  entry: {file}
"""

CHECK = '''\
"""{title}. Exit 0 pass, 1 fail, 2 could not evaluate."""

import json
import sys
from pathlib import Path


def finish(code: int, message: str) -> None:
    print(json.dumps({{"verdict": {{0: "pass", 1: "fail", 2: "indeterminate"}}[code], "findings": [{{"message": message}}]}}))
    raise SystemExit(code)


try:
    parameters = json.loads(sys.stdin.read())["parameters"]
    root = Path(parameters["repository_root"])
    target = root / parameters["mission_directory"] / {target}
    text = target.read_text(encoding="utf-8") if target.is_file() else ""
except Exception as error:  # noqa: BLE001 - anything unreadable cannot be judged
    finish(2, f"could not evaluate: {{error!r}}")
finish(0, "{ok}") if {test} else finish(1, "{no}")
'''


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def rename(text: str, mission: str, twin: str, steps: dict[str, str]) -> str:
    """The same definition with other step ids: ids, transition targets and prompt paths only."""
    text = text.replace(f"id: {mission}\n", f"id: {twin}\n")
    for old, new in steps.items():
        text = text.replace(f"- id: {old}\n", f"- id: {new}\n").replace(f"to: {old}\n", f"to: {new}\n")
        text = text.replace(f"steps/{old}.prompt.md", f"steps/{new}.prompt.md")
    return text


NODES: list[str] = []
EDGES: list[str] = []


def node(ident: str, kind: str, title: str, body: str = "") -> None:
    NODES.append(f"- id: {ident}\n  kind: {kind}\n  title: {title}\n" + (f"  body_path: {body}\n" if body else ""))


def edge(source: str, target: str, relation: str) -> None:
    EDGES.append(f"- source: {source}\n  target: {target}\n  relation: {relation}\n")


def mission(root: Path, text: str) -> None:
    ident = text.split("\nid: ", 1)[1].split("\n", 1)[0]
    base = root / "missions" / ident
    write(base / f"{ident}.mission-type.yaml", text)
    for line in text.splitlines():
        if line.strip().startswith("prompt_path: "):
            path = line.split(": ", 1)[1]
            step = path.split("/")[1].removesuffix(".prompt.md")
            write(base / path, f"---\ndescription: The {step} step of {ident}.\n---\n# {step}\n\nDo what the step's description says.\n")
            node(f"{ident}/{step}", "actions", step)
            edge(f"mission_type:{ident}", f"action:{ident}/{step}", "requires")
            edge(f"action:{ident}/{step}", "tactic:look-twice", "scope")
    node(ident, "mission_types", ident, f"missions/{ident}/{ident}.mission-type.yaml")


root = OUT / "kiln-and-gallery"
if root.exists():
    shutil.rmtree(root)
write(root / "pack.yaml", "schema_version: '2.0'\npack_id: 01MB1Y1ZKJ0000000000000001\npack_version: 0.1.0\nname: kiln-and-gallery\npack_drg: drg/fragment.yaml\n")
mission(root, GLAZE)
for twin, steps in GLAZE_TWINS.items():
    mission(root, rename(GLAZE, "glaze-trial", twin, steps))
mission(root, SHOW)
for twin, steps in SHOW_TWINS.items():
    mission(root, rename(SHOW, "museum-show", twin, steps))
# The same show on a lifecycle with its own state names.
own = SHOW.replace("id: museum-show\n", "id: museum-show-own-states\n").replace("lifecycle: museum-piece", "lifecycle: museum-piece-own-states")
for old, new in {"planned": "crated", "in_progress": "hanging", "for_review": "hung", "approved": "lit"}.items():
    own = own.replace(old, new)
mission(root, own)
# The same show with one more state, "claimed": the nearest lifecycle this Core can carry to the end.
claimed = SHOW.replace("id: museum-show\n", "id: museum-show-claimed\n").replace("lifecycle: museum-piece", "lifecycle: museum-piece-claimed")
claimed = claimed.replace(
    "  - transition: {from: planned, to: in_progress}\n",
    "  - transition: {from: planned, to: claimed}\n  - transition: {from: claimed, to: in_progress}\n",
)
mission(root, claimed)
for twin, steps in CLAIMED_TWINS.items():
    mission(root, rename(claimed, "museum-show-claimed", twin, steps))
piece = PIECE.format(id="museum-piece-claimed", crated="planned", hanging="in_progress", hung="for_review", lit="approved")
piece = piece.replace("- id: in_progress\n", "- id: claimed\n  title: Taken from the store\n- id: in_progress\n")
piece = piece.replace(
    "- {from: planned, to: in_progress, event: uncrate}\n", "- {from: planned, to: claimed, event: take}\n- {from: claimed, to: in_progress, event: uncrate}\n"
)
write(root / "lifecycles/museum-piece-claimed.lifecycle.yaml", piece)
write(root / "lifecycles/museum-piece.lifecycle.yaml", PIECE.format(id="museum-piece", crated="planned", hanging="in_progress", hung="for_review", lit="approved"))
write(
    root / "lifecycles/museum-piece-own-states.lifecycle.yaml",
    PIECE.format(id="museum-piece-own-states", crated="crated", hanging="hanging", hung="hung", lit="lit"),
)
for ident, title, target, test, ok, no in (
    ("kiln-log-signed", "The kiln log is signed", '"kiln-log.md"', '"signed:" in text', "the kiln log is signed", "the kiln log is not signed"),
    (
        "label-written",
        "The piece has a label",
        '"labels" / f"{parameters[\'work_package_id\']}.md"',
        "text.strip()",
        "the label is written",
        "the piece has no label",
    ),
):
    file = ident.replace("-", "_") + ".py"
    write(root / f"guards/{ident}.guard.yaml", GUARD.format(id=ident, title=title))
    write(root / f"assets/{file}.asset.yaml", ASSET.format(id=ident, title=title, file=file))
    write(root / f"assets/{file}", CHECK.format(title=title, target=target, test=test, ok=ok, no=no))
    node(f"{ident}-check", "assets", title, f"assets/{file}.asset.yaml")
write(root / "tactics/look-twice.tactic.yaml", TACTIC)
node("look-twice", "tactics", "Look twice", "tactics/look-twice.tactic.yaml")
write(root / "drg/fragment.yaml", "nodes:\n" + "".join(NODES) + "edges:\n" + "".join(EDGES))
print(root)
