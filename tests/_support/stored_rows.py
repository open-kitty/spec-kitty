"""Rows written straight into a log file, for a test about a file an earlier release stored."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any


def store_rows(path: Path, rows: Iterable[Mapping[str, Any]]) -> None:
    """Append *rows* to the log at *path*, one JSON object per line."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as log:
        log.writelines(json.dumps(row, sort_keys=True) + "\n" for row in rows)
