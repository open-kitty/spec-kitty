"""The piece has a label. Exit 0 pass, 1 fail, 2 could not evaluate."""

import json
import sys
from pathlib import Path


def finish(code: int, message: str) -> None:
    print(json.dumps({"verdict": {0: "pass", 1: "fail", 2: "indeterminate"}[code], "findings": [{"message": message}]}))
    raise SystemExit(code)


try:
    parameters = json.loads(sys.stdin.read())["parameters"]
    root = Path(parameters["repository_root"])
    target = root / parameters["mission_directory"] / "labels" / f"{parameters['work_package_id']}.md"
    text = target.read_text(encoding="utf-8") if target.is_file() else ""
except Exception as error:  # noqa: BLE001 - anything unreadable cannot be judged
    finish(2, f"could not evaluate: {error!r}")
finish(0, "the label is written") if text.strip() else finish(1, "the piece has no label")
