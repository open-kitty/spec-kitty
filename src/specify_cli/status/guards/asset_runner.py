"""Running one pack code asset: a guard to Charter's guard/1 interface, a ``run`` action to action/1.

Contract: Charter ``contract-packs-v0.1.0-rc.6`` (``guard-1.input`` / ``guard-1.output``,
ADR-0054 decisions 4, 5 and 7 as amended 25 Dec 2026), and the Mission's
``contracts/guard-runner.md``.

:func:`run_asset_guard` runs ``<runtime executable> -I <entry> [args...]`` (isolated mode) with no shell, ``cwd`` the
asset's directory, a minimal environment (no credentials, no ``SPEC_KITTY_*``), the guard/1
input on stdin and a capped stdout, in its own process group, killed as a tree at the timeout
(``kernel.process_tree``). It returns an :class:`AssetGuardOutcome`:

- ``passed``: exit 0 and a valid output whose verdict is ``pass``;
- ``failed``: exit 1 and a valid output whose verdict is ``fail`` (its findings);
- ``unavailable``: anything else, with a cause naming what happened.

:func:`run_asset_action` runs a lifecycle transition's ``run`` action the same way, to action/1
(``action-1.input``, ADR-0096 decision 2): exit 0 is done, any other exit failed; no output is read.

Whether the asset may run at all (``unauthorised``) is the caller's decision, made before this
runner is called. This module adds no Mission-Type-specific key or rule (C-004).
"""

from __future__ import annotations

import json
import math
import os
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Literal

from kernel.process_tree import BoundedResult, run_bounded

#: The interface every input names.
GUARD_INTERFACE = "guard/1"
#: The timeout when the guard's ``limits.timeout_seconds`` is absent.
DEFAULT_TIMEOUT_SECONDS = 30
#: The largest guard/1 input written to stdin, and the largest stdout read back.
INPUT_CAP_BYTES = 1024 * 1024
OUTPUT_CAP_BYTES = 1024 * 1024
#: How long a finding's message may be when shown; the recorded finding is never shortened.
DISPLAY_MESSAGE_LIMIT = 500

#: The runtimes this Core can run, mapped to how it finds their executable.
PYTHON_RUNTIME = "python"

#: The process environment variables a guard inherits; everything else is withheld.
_INHERITED_ENV = ("PATH", "LANG", "LC_ALL")
_WINDOWS_INHERITED_ENV = ("SYSTEMROOT",)

_PARAMETER_KEY = re.compile(r"^[a-z][a-z0-9_]*$")
_PARAMETER_KEY_MAX = 64
_VERSION = re.compile(r"^\d+(\.\d+){0,2}$")
_VERDICTS = frozenset({"pass", "fail", "indeterminate"})
_OUTPUT_KEYS = frozenset({"verdict", "findings"})
_FINDING_KEYS = frozenset({"message", "path", "severity"})

Scalar = str | int | float | bool
ParameterValue = Scalar | tuple[Scalar, ...] | list[Scalar]
OutcomeKind = Literal["passed", "failed", "unavailable"]


@dataclass(frozen=True)
class PackRef:
    """A reference to a pack-held item: the pack's name and the item's id."""

    pack: str
    id: str

    def to_input(self) -> dict[str, str]:
        return {"pack": self.pack, "id": self.id}


@dataclass(frozen=True)
class AssetExecutable:
    """An asset's recorded ``executable`` block, with the directory it was recorded in."""

    runtime: str
    min_version: str
    entry: str
    assets_dir: Path
    args: tuple[str, ...] = ()


@dataclass(frozen=True)
class GuardRequest:
    """The guarded transition and the inputs for one guard run (the guard/1 input).

    Exactly one of ``lifecycle`` (a work-package lifecycle edge) and ``step`` (a Mission-level
    step transition) is given. ``parameters`` are generic execution facts; a fact the caller
    does not have is left out.
    """

    guard: PackRef
    mission_type: PackRef
    from_state: str
    to_state: str
    event: str
    lifecycle: PackRef | None = None
    step: str | None = None
    config: Mapping[str, Any] | None = None
    parameters: Mapping[str, ParameterValue] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if (self.lifecycle is None) == (self.step is None):
            raise ValueError("a guard request names exactly one of lifecycle and step")
        for name, value in (("from_state", self.from_state), ("to_state", self.to_state), ("event", self.event)):
            if not value:
                raise ValueError(f"a guard request needs a non-empty {name}")
        for key, item in self.parameters.items():
            _check_parameter(key, item)

    def to_input(self) -> dict[str, Any]:
        """The guard/1 input object, absent facts omitted."""
        definition: dict[str, Any] = {
            "guard": self.guard.to_input(),
            "mission_type": self.mission_type.to_input(),
            "from": self.from_state,
            "to": self.to_state,
            "event": self.event,
        }
        if self.lifecycle is not None:
            definition["lifecycle"] = self.lifecycle.to_input()
        else:
            definition["step"] = self.step
        payload: dict[str, Any] = {"interface": GUARD_INTERFACE, "definition": definition}
        if self.config is not None:
            payload["config"] = dict(self.config)
        payload["parameters"] = {key: list(value) if isinstance(value, tuple | list) else value for key, value in self.parameters.items()}
        return payload


def _is_scalar(value: object) -> bool:
    return isinstance(value, str | int | float | bool)


def _check_parameter(key: str, value: object) -> None:
    if not _PARAMETER_KEY.match(key) or len(key) > _PARAMETER_KEY_MAX:
        raise ValueError(f"parameter key {key!r} is not lower snake_case of at most {_PARAMETER_KEY_MAX} characters")
    items = value if isinstance(value, tuple | list) else (value,)
    if not all(_is_scalar(item) for item in items):
        raise ValueError(f"parameter {key!r} is not a scalar or a list of scalars")
    if any(isinstance(item, float) and not math.isfinite(item) for item in items):
        raise ValueError(f"parameter {key!r} is not a finite number (JSON has no NaN or infinity)")


@dataclass(frozen=True)
class AssetFinding:
    """One finding a guard reported, as it reported it."""

    message: str
    path: str | None = None
    severity: str | None = None

    def display(self, limit: int = DISPLAY_MESSAGE_LIMIT) -> str:
        """The message shortened to *limit* characters for display; the finding itself is unchanged."""
        return self.message if len(self.message) <= limit else self.message[: limit - 1] + "…"


@dataclass(frozen=True)
class AssetGuardOutcome:
    """What running one asset guard came to. ``cause`` names why it is ``unavailable``."""

    kind: OutcomeKind
    findings: tuple[AssetFinding, ...] = ()
    cause: str | None = None


def _unavailable(cause: str, findings: tuple[AssetFinding, ...] = ()) -> AssetGuardOutcome:
    return AssetGuardOutcome(kind="unavailable", findings=findings, cause=cause)


def _parse_version(text: str) -> tuple[int, ...] | None:
    return tuple(int(part) for part in text.split(".")) if _VERSION.match(text) else None


def _resolve_runtime(executable: AssetExecutable) -> str | AssetGuardOutcome:
    """The interpreter to run, or the ``unavailable`` outcome that says why there is none."""
    if executable.runtime != PYTHON_RUNTIME:
        return _unavailable(f"runtime {executable.runtime!r} is not one this Core can run")
    wanted = _parse_version(executable.min_version)
    if wanted is None:
        return _unavailable(f"min_version {executable.min_version!r} is not a version")
    running = tuple(sys.version_info[: len(wanted)])
    if running < wanted:
        have = ".".join(str(part) for part in sys.version_info[:3])
        return _unavailable(f"runtime python {have} is below min_version {executable.min_version}")
    return sys.executable


def _resolve_entry(executable: AssetExecutable) -> Path | AssetGuardOutcome:
    """The entry file inside the asset's directory, or the ``unavailable`` outcome refusing it."""
    entry = executable.entry
    for flavour in (PurePosixPath(entry), PureWindowsPath(entry)):
        if flavour.is_absolute() or flavour.drive or ".." in flavour.parts:
            return _unavailable(f"entry {entry!r} is not a relative path inside the asset's directory")
    root = executable.assets_dir.resolve()
    target = (root / entry).resolve()
    if not target.is_relative_to(root):
        return _unavailable(f"entry {entry!r} resolves outside the asset's directory")
    if not target.is_file():
        return _unavailable(f"entry {entry!r} is not a file in the asset's directory")
    return target


def guard_environment(source: Mapping[str, str] | None = None, *, platform: str | None = None) -> dict[str, str]:
    """The minimal environment a guard runs with: PATH and locale (and SYSTEMROOT on Windows) only."""
    source = os.environ if source is None else source
    names = _INHERITED_ENV + (_WINDOWS_INHERITED_ENV if (platform or os.name) == "nt" else ())
    return {name: source[name] for name in names if name in source}


def _parse_findings(raw: object) -> tuple[AssetFinding, ...] | str:
    if not isinstance(raw, list):
        return "findings is not a list"
    findings: list[AssetFinding] = []
    for item in raw:
        if not isinstance(item, dict) or not set(item) <= _FINDING_KEYS:
            return "a finding is not an object of message, path and severity"
        message, path, severity = item.get("message"), item.get("path"), item.get("severity")
        if not isinstance(message, str) or not message:
            return "a finding has no message"
        if any(key in item and not isinstance(item[key], str) for key in ("path", "severity")):
            return "a finding's path or severity is present but not a string"
        findings.append(AssetFinding(message=message, path=path, severity=severity))
    return tuple(findings)


def parse_guard_output(stdout: bytes) -> tuple[str, tuple[AssetFinding, ...]] | str:
    """The verdict and findings of a guard/1 output, or a message saying why it is malformed."""
    try:
        document = json.loads(stdout.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        return f"output is not JSON ({error})"
    except RecursionError:
        return "output is nested too deeply to read"
    if not isinstance(document, dict) or set(document) != _OUTPUT_KEYS:
        return "output is not an object of exactly verdict and findings"
    verdict = document["verdict"]
    if not isinstance(verdict, str) or verdict not in _VERDICTS:
        return f"verdict {verdict!r} is not pass, fail or indeterminate"
    findings = _parse_findings(document["findings"])
    if isinstance(findings, str):
        return findings
    return verdict, findings


def _stderr_hint(stderr: bytes) -> str:
    lines = [line for line in stderr.decode("utf-8", "replace").splitlines() if line.strip()]
    return f": {lines[-1].strip()[:DISPLAY_MESSAGE_LIMIT]}" if lines else ""


def _interpret(result: BoundedResult, timeout_seconds: float) -> AssetGuardOutcome:
    """Map one bounded run to an outcome (``contracts/guard-runner.md``, Outcomes)."""
    if result.truncated:
        return _unavailable(f"output exceeds {OUTPUT_CAP_BYTES} bytes")
    if result.timed_out or result.returncode is None:
        return _unavailable(f"timed out after {timeout_seconds:g} s")
    code = result.returncode
    if code not in (0, 1):
        if code != 2:
            return _unavailable(f"guard exited with code {code}{_stderr_hint(result.stderr)}")
        # Exit 2 is "could not evaluate"; a well-formed output's findings say why.
        explained = parse_guard_output(result.stdout)
        findings = explained[1] if isinstance(explained, tuple) else ()
        return _unavailable(f"guard could not evaluate (exit 2){_stderr_hint(result.stderr)}", findings)
    parsed = parse_guard_output(result.stdout)
    if isinstance(parsed, str):
        return _unavailable(f"malformed output with exit code {code}: {parsed}{_stderr_hint(result.stderr)}")
    verdict, findings = parsed
    if (code, verdict) == (0, "pass"):
        return AssetGuardOutcome(kind="passed", findings=findings)
    if (code, verdict) == (1, "fail"):
        return AssetGuardOutcome(kind="failed", findings=findings)
    return _unavailable(f"verdict {verdict!r} disagrees with exit code {code}", findings)


def _encode_input(payload: Mapping[str, Any]) -> bytes | str:
    """The input object as the bytes written on stdin, or why it cannot be given."""
    try:
        stdin_bytes = json.dumps(payload, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as error:
        return f"input is not valid JSON ({error})"
    except RecursionError:
        # An authored ``config`` nested deeper than the encoder can walk: the asset cannot be given its input.
        return "input is nested too deeply to encode"
    if len(stdin_bytes) > INPUT_CAP_BYTES:
        return f"input exceeds {INPUT_CAP_BYTES} bytes"
    return stdin_bytes


def _run_entry(
    executable: AssetExecutable,
    payload: Mapping[str, Any],
    timeout: float,
    environ: Mapping[str, str] | None,
) -> BoundedResult | str:
    """Run *executable* with *payload* on stdin, bounded; or say why it could not be started."""
    interpreter = _resolve_runtime(executable)
    if isinstance(interpreter, AssetGuardOutcome):
        return interpreter.cause or "runtime unavailable"
    entry = _resolve_entry(executable)
    if isinstance(entry, AssetGuardOutcome):
        return entry.cause or "entry unavailable"
    stdin_bytes = _encode_input(payload)
    if isinstance(stdin_bytes, str):
        return stdin_bytes
    # ``-I`` (isolated mode): the entry's directory and the working directory are not put on
    # ``sys.path``, the user site directory is not added and no ``PYTHON*`` variable is read. The
    # fingerprint covers only the sidecar and the entry, so a module beside the entry is unverified
    # code and must not shadow what the asset imports. An asset that imports a sibling module of its
    # own therefore cannot find it: an asset is one self-contained entry file.
    argv: Sequence[str] = [interpreter, "-I", str(entry), *executable.args]
    try:
        return run_bounded(
            argv,
            stdin_bytes=stdin_bytes,
            cwd=executable.assets_dir,
            env=guard_environment(environ),
            timeout_s=timeout,
            stdout_cap=OUTPUT_CAP_BYTES,
        )
    except OSError as error:
        return f"could not be started ({error})"


def run_asset_guard(
    executable: AssetExecutable,
    request: GuardRequest,
    *,
    timeout_seconds: int | None = None,
    environ: Mapping[str, str] | None = None,
) -> AssetGuardOutcome:
    """Run the guard *executable* implements for *request*, and say what it came to.

    *timeout_seconds* is the guard's ``limits.timeout_seconds`` (``None``: 30 s). The guard
    is stopped within that limit plus 2 s. *environ* is the environment the minimal one is
    taken from (default: this process's).
    """
    timeout = float(timeout_seconds if timeout_seconds is not None else DEFAULT_TIMEOUT_SECONDS)
    result = _run_entry(executable, request.to_input(), timeout, environ)
    if isinstance(result, str):
        return _unavailable(result if not result.startswith("could not be started") else f"guard {result}")
    return _interpret(result, timeout)


# ---------------------------------------------------------------------------
# action/1: a ``run`` action of a lifecycle transition (Charter ADR-0096 decision 2)
# ---------------------------------------------------------------------------

#: The interface an action input names.
ACTION_INTERFACE = "action/1"
ActionOutcomeKind = Literal["done", "failed"]


@dataclass(frozen=True)
class ActionRequest:
    """The transition a ``run`` action belongs to and its inputs (the action/1 input).

    The guard/1 input's three parts with the run action in place of the guard
    (``action-1.input.schema.json``): ``definition`` names the asset and the transition,
    ``config`` is the run's authored config, ``parameters`` Core's generic execution facts.
    """

    asset: PackRef
    mission_type: PackRef
    lifecycle: PackRef
    from_state: str
    to_state: str
    event: str
    config: Mapping[str, Any] | None = None
    parameters: Mapping[str, ParameterValue] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name, value in (("from_state", self.from_state), ("to_state", self.to_state), ("event", self.event)):
            if not value:
                raise ValueError(f"an action request needs a non-empty {name}")
        for key, item in self.parameters.items():
            _check_parameter(key, item)

    def to_input(self) -> dict[str, Any]:
        """The action/1 input object, absent facts omitted."""
        definition: dict[str, Any] = {
            "asset": self.asset.to_input(),
            "mission_type": self.mission_type.to_input(),
            "lifecycle": self.lifecycle.to_input(),
            "from": self.from_state,
            "to": self.to_state,
            "event": self.event,
        }
        payload: dict[str, Any] = {"interface": ACTION_INTERFACE, "definition": definition}
        if self.config is not None:
            payload["config"] = dict(self.config)
        payload["parameters"] = {key: list(value) if isinstance(value, tuple | list) else value for key, value in self.parameters.items()}
        return payload


@dataclass(frozen=True)
class AssetActionOutcome:
    """What running one ``run`` action came to: ``done`` (exit 0) or ``failed``, with the cause of a failure."""

    kind: ActionOutcomeKind
    cause: str | None = None


def run_asset_action(
    executable: AssetExecutable,
    request: ActionRequest,
    *,
    timeout_seconds: int | None = None,
    environ: Mapping[str, str] | None = None,
) -> AssetActionOutcome:
    """Run the action *executable* implements for *request*: exit 0 is done, anything else failed.

    No verdict is read (ADR-0096 decision 2). Run like a guard: no shell, the asset's
    directory as ``cwd``, a minimal environment, killed as a tree at the timeout
    (*timeout_seconds*; ``None``: 30 s). An action that cannot be started, overruns or
    exceeds the output cap has failed, with the cause named.
    """
    timeout = float(timeout_seconds if timeout_seconds is not None else DEFAULT_TIMEOUT_SECONDS)
    result = _run_entry(executable, request.to_input(), timeout, environ)
    if isinstance(result, str):
        return AssetActionOutcome(kind="failed", cause=result)
    if result.timed_out or result.returncode is None:
        return AssetActionOutcome(
            kind="failed",
            cause=f"timed out after {timeout:g} s (an action that writes this Mission's status waits for the lock Core holds)",
        )
    if result.truncated:
        return AssetActionOutcome(kind="failed", cause=f"output exceeds {OUTPUT_CAP_BYTES} bytes")
    if result.returncode != 0:
        return AssetActionOutcome(kind="failed", cause=f"exited with code {result.returncode}{_stderr_hint(result.stderr)}")
    return AssetActionOutcome(kind="done")


__all__ = [
    "ACTION_INTERFACE",
    "ActionRequest",
    "AssetActionOutcome",
    "AssetExecutable",
    "AssetFinding",
    "AssetGuardOutcome",
    "GuardRequest",
    "PackRef",
    "run_asset_action",
    "run_asset_guard",
]
