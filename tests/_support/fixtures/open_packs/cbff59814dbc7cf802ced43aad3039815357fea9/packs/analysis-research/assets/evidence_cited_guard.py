"""guard/1 implementation of the research-inquiry guard ``evidence-cited`` (Charter ADR-0054 decision 4).

Protocol, as ADR-0054 decision 4 states it: one JSON object on stdin; exit 0 pass, 1 fail, 2 could not evaluate;
``{verdict, findings: [{message, path?}]}`` on stdout.

Input: the guard/1 input object (Charter ADR-0054 decision 4, as amended on 2026-12-25; the schema
contracts/packs/interfaces/guard-1.input.schema.json). It reads ``interface`` (must be ``guard/1``) and three keys of
``parameters``, the execution-time input the executor supplies, which this pack's guidance names:
``parameters.repository_root`` (absolute), ``parameters.work_package_id`` (the line of inquiry) and
``parameters.mission_directory`` (the Mission's directory inside the repository). Any missing, ill-typed or
unsafe value is exit 2, and so is a request whose top level is not a guard/1 input (a key other than interface,
definition, config and parameters, no ``definition`` object, or a ``config`` that is not an object); the guard does not
look inside ``definition``, and ignores ``parameters`` keys it does not read. The guard fails closed, so until the
executor supplies these keys every move this guard protects blocks.

What it checks: ``<mission_directory>/evidence/<work_package_id>.md`` exists and holds at least one line
``source: <citation>`` whose citation, on that same line, contains at least one letter or digit. It is a presence check
(Operator, 25 Dec), not a judgement of adequacy, which the opposed review makes.

Bounded and deterministic: a request of at most MAX_STDIN characters; one file of at most MAX_BYTES, opened once
without following a link and without blocking, and refused unless a regular file with a single link. The workspace
path is resolved, and containment in repository_root is checked on the resolved path; below the workspace no component
may be a symbolic link. No network, no subprocess. Its verdict is a function of the request and that file.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

# --- shared guard/1 block: begin (byte-identical in both guard assets; tests check it) ---
PARAMETERS = "parameters"  # the guard/1 input part the executor supplies (ADR-0054 decision 4, amended 2026-12-25)
MISSION_DIRECTORY_KEY = "mission_directory"  # named by this pack's guidance
MAX_STDIN = 65_536
MAX_BYTES = 1_048_576
MAX_ENTRIES = 200
SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")


class GuardError(Exception):
    """Anything that stops the guard from judging: it exits 2."""


def finish(code: int, message: str, path: str | None = None) -> None:
    verdict = {0: "pass", 1: "fail", 2: "indeterminate"}[code]
    finding = {"message": message}
    if path:
        finding["path"] = path
    print(json.dumps({"verdict": verdict, "findings": [finding]}))
    raise SystemExit(code)


def read_request() -> dict:
    raw = sys.stdin.read(MAX_STDIN + 1)
    if len(raw) > MAX_STDIN:
        raise GuardError(f"the request is larger than {MAX_STDIN} characters")
    request = json.loads(raw)
    if not isinstance(request, dict):
        raise GuardError("the request is not a JSON object")
    return request


GUARD1_KEYS = frozenset({"interface", "definition", "config", PARAMETERS})  # guard-1.input: no other top-level key


def parameters(request: dict) -> dict:
    """The executor-supplied parameters of a guard/1 input.

    The request's top level must be a guard/1 input, or the guard cannot evaluate it: ``interface`` is ``guard/1``, no
    key other than interface, definition, config and parameters, ``definition`` an object and ``config``, when
    present, an object. The guard does not look inside ``definition``, and keys of ``parameters`` it does not read
    (such as ``workspace``) are allowed, as the schema allows them.
    """
    if request.get("interface") != "guard/1":
        raise GuardError("the request is not a guard/1 input")
    extra = sorted(set(request) - GUARD1_KEYS)
    if extra:
        raise GuardError(f"the request is not a guard/1 input: unexpected top-level keys {extra}")
    if not isinstance(request.get("definition"), dict):
        raise GuardError("definition is missing or not an object")
    if "config" in request and not isinstance(request["config"], dict):
        raise GuardError("config is not an object")
    params = request.get(PARAMETERS)
    if not isinstance(params, dict):
        raise GuardError(f"{PARAMETERS} is missing or not an object")
    return params


def _text(request: dict, key: str) -> str:
    value = parameters(request).get(key)
    if not isinstance(value, str) or not value.strip():
        raise GuardError(f"{PARAMETERS}.{key} is missing or not a non-empty string")
    return value


def unit_id(request: dict) -> str:
    unit = _text(request, "work_package_id")
    if not SAFE_ID.match(unit):
        raise GuardError(f"{PARAMETERS}.work_package_id {unit!r} is not a plain id")
    return unit


def workspace(request: dict) -> tuple[Path, Path]:
    """The repository root and the Mission's workspace, both resolved; the workspace must lie inside the root."""
    root_text = _text(request, "repository_root")
    root = Path(root_text)
    if not root.is_absolute():
        raise GuardError(f"{PARAMETERS}.repository_root is not an absolute path")
    space_text = _text(request, MISSION_DIRECTORY_KEY)
    try:
        real_root = root.resolve(strict=True)
        space = Path(space_text)
        real_space = (space if space.is_absolute() else real_root / space).resolve(strict=True)
    except OSError as error:
        raise GuardError(f"cannot resolve the workspace: {error}") from error
    if real_space == real_root or not real_space.is_relative_to(real_root):
        raise GuardError("the inquiry workspace is not a directory inside repository_root")
    if not real_space.is_dir():
        raise GuardError("the inquiry workspace is not a directory")
    return real_root, real_space


def no_link_between(top: Path, target: Path) -> None:
    """Refuse a symbolic link on any component from top (exclusive) down to target (inclusive)."""
    current = top
    for part in target.relative_to(top).parts:
        current = current / part
        if current.is_symlink():
            raise GuardError(f"{current.name} is a symbolic link")


def read_file(top: Path, path: Path) -> bytes | None:
    """The file's bytes, at most MAX_BYTES, opened once without following a link; None when it does not exist."""
    no_link_between(top, path.parent)
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise GuardError(f"cannot open {path.name}: {error}") from error
    try:
        status = os.fstat(fd)
        if not stat.S_ISREG(status.st_mode):
            raise GuardError(f"{path.name} is not a regular file")
        if status.st_nlink > 1:
            raise GuardError(f"{path.name} has more than one hard link")
        data = os.read(fd, MAX_BYTES + 1)
    finally:
        os.close(fd)
    if len(data) > MAX_BYTES:
        raise GuardError(f"{path.name} is larger than {MAX_BYTES} bytes")
    return data


def text_of(data: bytes, name: str) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise GuardError(f"{name} is not UTF-8: {error}") from error


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def lines(text: str) -> list[str]:
    """Physical lines, so that a key and its value are matched on one line only."""
    return text.splitlines()


def shown(root: Path, path: Path) -> str:
    return str(path.relative_to(root))
# --- shared guard/1 block: end ---


SOURCE_LINE = re.compile(r"^[ \t]*source:.*?[^\W_]")  # a citation holds at least one letter or digit


def main() -> None:
    try:
        request = read_request()
        root, space = workspace(request)
        unit = unit_id(request)
        note = space / "evidence" / f"{unit}.md"
        data = read_file(space, note)
        text = None if data is None else text_of(data, note.name)
    except Exception as error:  # noqa: BLE001 - anything unreadable is "could not evaluate"
        finish(2, f"could not evaluate: {error}")
    where = shown(root, note)
    if text is None:
        finish(1, f"no evidence note for {unit}", where)
    if any(SOURCE_LINE.match(line) for line in lines(text)):
        finish(0, f"the evidence note for {unit} cites a source", where)
    finish(1, f"the evidence note for {unit} cites no source (no 'source:' line with a letter or digit)", where)


if __name__ == "__main__":
    main()
