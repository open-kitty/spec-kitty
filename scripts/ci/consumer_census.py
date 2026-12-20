"""Derived consumer census (#6173, mission derived-consumer-census-01M4V5P5).

The single authority for "which test module consumes which fan-out ``src/**``
path" — the data against which ``gate_selection.GROUP_MODULE_FANOUT``'s hand sets
are compared (``derive_group_module_fanout``, tests/ci/test_fanout_derivation.py).

It replaces the drift-prone *hand-curated module sets* in the fan-out: a new test
module that imports ``cli/commands/lifecycle.py`` shows up here automatically,
instead of staying invisible until it reddens ``main`` (the #6166 class).

Detection is **static**: each test file's imports (including dynamic
``importlib.import_module("...")`` string literals) resolved to their ``src/**``
files. This is how ``tests/agent`` is seen to consume ``cli/commands/lifecycle.py``
(a dynamic import — a plain AST ``import`` scan misses it).

The former **runtime** half (resolver-driven ``packs/built-in/missions/**`` reads
captured under an ``open`` audit hook) was retired with the pack tree and the
governance package that resolved it (mission core-consumes-only-01MA3P9W,
FR-001/FR-002): core no longer ships, pins or reads packs, so there is no pack
consumer left to record.

Module attribution reuses ``gate_selection`` (the one routing authority): a test
file is attributed to the modules ``_modules_for_test_paths`` maps it to, and the
module universe is ``_registry_module_names()`` — both read the registry/router at
runtime, so a module-set change (e.g. #6164) flows through without editing a module
list (NFR-002). The census is deterministic and offline (NFR-003): sorted output,
no network.

Regenerate with ``python scripts/ci/consumer_census.py --write``; check drift with
``--check``.
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import json
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]

# Put the repo root on sys.path so ``scripts.ci.gate_selection`` resolves whether this
# module is imported (pytest / ``-m``, repo root already on path — a no-op then) or run
# directly as ``python scripts/ci/consumer_census.py`` (only scripts/ci is on path).
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.ci.gate_selection import (  # noqa: E402 — needs the sys.path bootstrap above
    DEFAULT_REGISTRY_PATH,
    DEFAULT_ROUTER_PATH,
    FANOUT_GROUPS,
    Router,
    _modules_for_test_paths,
    _registry_module_names,
    fanout_group_globs,
    load_router,
    select_gates,
)

__all__ = [
    "CENSUS_PATH",
    "ConsumedPath",
    "build_census",
    "load_census",
    "main",
]

CENSUS_PATH = _REPO_ROOT / ".github" / "ci-consumer-census.json"

_SCHEMA_VERSION = 1

# Top-level src packages (the layout under ``src/``). A dotted import whose head
# is one of these resolves to a file under ``src/<dotted-as-path>``.
_SRC_TOP_PACKAGES = frozenset({"specify_cli", "kernel", "runtime", "mission_runtime"})

# Provenance vocabulary (data-model.md).
_STATIC_IMPORT = "static-import"


# ---------------------------------------------------------------------------
# Static scan.
# ---------------------------------------------------------------------------
def _dotted_to_src_file(dotted: str) -> str | None:
    """Resolve a dotted module name to its ``src/**`` file, or ``None``."""
    head = dotted.split(".", 1)[0]
    if head not in _SRC_TOP_PACKAGES:
        return None
    rel = dotted.replace(".", "/")
    module_py = _REPO_ROOT / "src" / f"{rel}.py"
    if module_py.is_file():
        return f"src/{rel}.py"
    pkg_init = _REPO_ROOT / "src" / rel / "__init__.py"
    if pkg_init.is_file():
        return f"src/{rel}/__init__.py"
    return None


class _TestFileScan:
    """The static facts a test file yields: imported dotted modules (incl. dynamic
    ``importlib`` string literals), the ``src/**`` files they resolve to, and every
    referenced name.

    Deliberately NOT recorded: bare path string literals. A path appearing as a
    string in a test is far more often test DATA (an example edit path, a routing
    assertion, a fixture) than genuine consumption; recording literals also made the
    census's own CI-tooling tests spurious ``ci``-module consumers (self-referential
    churn). The #6166 lifecycle.py pin is a static import, never a literal.
    """

    def __init__(self) -> None:
        self.imports: set[str] = set()
        self.src_files: set[str] = set()
        self.names: set[str] = set()


def _scan_test_file(path: Path) -> _TestFileScan:
    scan = _TestFileScan()
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return scan

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                scan.imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            scan.imports.add(node.module)
            # ``from pkg import name`` may import a SUBMODULE (e.g.
            # ``from specify_cli.cli.commands import lifecycle``) — resolve
            # ``pkg.name`` too, else the lifecycle.py consumer is missed (#6161).
            for alias in node.names:
                scan.imports.add(f"{node.module}.{alias.name}")
        elif isinstance(node, ast.Name):
            scan.names.add(node.id)
        elif isinstance(node, ast.Attribute):
            scan.names.add(node.attr)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            # Dotted module string (dynamic import target, e.g.
            # importlib.import_module("specify_cli.cli.commands.lifecycle")).
            value = node.value
            if "." in value and " " not in value and "/" not in value:
                src_file = _dotted_to_src_file(value)
                if src_file is not None:
                    scan.imports.add(value)
                    scan.src_files.add(src_file)

    for dotted in scan.imports:
        src_file = _dotted_to_src_file(dotted)
        if src_file is not None:
            scan.src_files.add(src_file)
    return scan


def _iter_test_files(repo_root: Path) -> Iterator[Path]:
    yield from sorted((repo_root / "tests").rglob("*.py"))


class ConsumedPath:
    """A single ``(path, provenance, via)`` census entry for a module."""

    __slots__ = ("path", "provenance", "via")

    def __init__(self, path: str, provenance: str, via: str) -> None:
        self.path = path
        self.provenance = provenance
        self.via = via

    def as_dict(self) -> dict[str, str]:
        return {"path": self.path, "provenance": self.provenance, "via": self.via}


# ---------------------------------------------------------------------------
# The census build — orchestrated from small, individually-testable phases.
# ---------------------------------------------------------------------------
def _group_globs(router: Router, groups: Iterable[str]) -> tuple[str, ...]:
    """The census-attribution globs of a set of fan-out groups, flattened (the router
    filters, ``gate_selection.fanout_group_globs``)."""
    group_globs = fanout_group_globs(router)
    return tuple(pattern for group in groups for pattern in group_globs.get(group, ()))


def _attribute_test_files(
    repo_root: Path, router: Router, registry: Path | None, modules: frozenset[str]
) -> tuple[dict[str, frozenset[str]], dict[str, _TestFileScan]]:
    """Map each test file to its owning modules (per the routing authority) and
    statically scan it. Only files that map to >=1 module are kept — an unrouted
    tree cannot force any module selection.

    ``_modules_for_test_paths`` re-reads the registry YAML per call and its answer
    depends only on a path's DIRECTORY, so owner resolution is memoized per
    directory (~550 dirs vs ~4000 files).
    """
    owners_by_dir: dict[str, frozenset[str]] = {}
    file_modules: dict[str, frozenset[str]] = {}
    file_scans: dict[str, _TestFileScan] = {}
    for test_path in _iter_test_files(repo_root):
        rel = test_path.relative_to(repo_root).as_posix()
        directory = rel.rsplit("/", 1)[0]
        owners = owners_by_dir.get(directory)
        if owners is None:
            owners = _modules_for_test_paths([rel], router=router, registry_path=registry, modules=modules)
            owners_by_dir[directory] = owners
        if not owners:
            continue
        file_modules[rel] = owners
        file_scans[rel] = _scan_test_file(test_path)
    return file_modules, file_scans


class _DomainRecorder:
    """Records (module, path, provenance) consumption scoped to the INDIRECT-CONSUMPTION
    FAN-OUT DOMAIN and to consumption base routing misses.

    Domain: a ``src/**`` path a FANOUT_GROUPS glob names (today ``cli_lifecycle`` -> lifecycle.py). A module's own
    src imports and general cross-module src imports are out of scope (base routing
    covers the former; fanning out every cross-module import is the deferred #6166
    command-module class, not this mission).

    Base-routing filter: a (module, path) is recorded only when base routing (src
    groups + the tests-only mirror, WITHOUT the fan-out) does NOT already select the
    module — i.e. only genuine indirect consumption the fan-out must cover.
    """

    def __init__(self, router: Router, registry: Path | None, modules: frozenset[str]) -> None:
        self._router = router
        self._registry = registry
        self._modules = modules
        self._fanout_globs = _group_globs(router, FANOUT_GROUPS)
        self._base_cache: dict[str, frozenset[str]] = {}
        self.raw: dict[str, dict[tuple[str, str], str]] = {m: {} for m in sorted(modules)}

    def _base_select(self, path: str) -> frozenset[str]:
        cached = self._base_cache.get(path)
        if cached is None:
            selection = select_gates([path], router=self._router)
            if selection.unmatched_src:
                cached = self._modules
            else:
                test = _modules_for_test_paths([path], router=self._router, registry_path=self._registry, modules=self._modules)
                cached = (selection.matched_groups & self._modules) | test
            self._base_cache[path] = cached
        return cached

    def _in_domain(self, path: str) -> bool:
        return any(fnmatch.fnmatch(path, pattern) for pattern in self._fanout_globs)

    def record(self, module: str, path: str, provenance: str, via: str) -> None:
        if module not in self.raw or not self._in_domain(path) or module in self._base_select(path):
            return
        self.raw[module].setdefault((path, provenance), via)


def _record_consumption(
    recorder: _DomainRecorder,
    file_modules: dict[str, frozenset[str]],
    file_scans: dict[str, _TestFileScan],
) -> None:
    """Record static (import) consumption."""
    for rel, owners in file_modules.items():
        scan = file_scans[rel]
        for module in owners:
            for src_file in scan.src_files:
                recorder.record(module, src_file, _STATIC_IMPORT, rel)


def _assemble_modules(raw: dict[str, dict[tuple[str, str], str]]) -> dict[str, dict[str, list[dict[str, str]]]]:
    """Group by (module, provenance) and sort for deterministic output."""
    out_modules: dict[str, dict[str, list[dict[str, str]]]] = {}
    for module in sorted(raw):
        entries = raw[module]
        if not entries:
            continue
        by_prov: dict[str, dict[str, str]] = {}
        for (path, provenance), via in entries.items():
            by_prov.setdefault(provenance, {})[path] = via
        consumes = [
            {"path": path, "provenance": provenance, "via": by_prov[provenance][path]} for provenance in sorted(by_prov) for path in sorted(by_prov[provenance])
        ]
        consumes.sort(key=lambda e: (e["path"], e["provenance"], e["via"]))
        if consumes:
            out_modules[module] = {"consumes": consumes}
    return out_modules


def build_census(
    *,
    repo_root: Path = _REPO_ROOT,
    router: Router | None = None,
    registry_path: Path | None = None,
) -> dict[str, object]:
    """Build the consumer census (deterministic, offline).

    Returns the artifact mapping (schema in data-model.md). Reused by the CLI
    (``--write``/``--check``), by ``test_consumer_census.py`` and by the
    derived-vs-hand analysis in ``gate_selection.derive_group_module_fanout``.
    """
    router = router or load_router(DEFAULT_ROUTER_PATH)
    registry = registry_path or DEFAULT_REGISTRY_PATH
    modules = _registry_module_names(registry)

    file_modules, file_scans = _attribute_test_files(repo_root, router, registry, modules)
    recorder = _DomainRecorder(router, registry, modules)
    _record_consumption(recorder, file_modules, file_scans)

    return {
        "schema_version": _SCHEMA_VERSION,
        "description": (
            "Derived consumer census (#6173): per test module, the fan-out src/** "
            "paths its tests consume (static import). "
            "Regenerate with `python scripts/ci/consumer_census.py --write`."
        ),
        "generated_by": "scripts/ci/consumer_census.py",
        "modules": _assemble_modules(recorder.raw),
    }


def load_census(path: Path = CENSUS_PATH) -> dict[str, object]:
    """Load the committed census artifact."""
    data: dict[str, object] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _serialize(census: dict[str, object]) -> str:
    return json.dumps(census, indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build/check the derived consumer census (#6173).")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--write", action="store_true", help="Regenerate and write the census artifact.")
    group.add_argument("--check", action="store_true", help="Fail if the committed artifact is stale.")
    args = parser.parse_args(argv)

    census = build_census()
    serialized = _serialize(census)

    if args.write:
        CENSUS_PATH.parent.mkdir(parents=True, exist_ok=True)
        CENSUS_PATH.write_text(serialized, encoding="utf-8")
        print(f"wrote {CENSUS_PATH.relative_to(_REPO_ROOT)} ({len(census['modules'])} modules)")  # type: ignore[arg-type]
        return 0

    if args.check:
        if not CENSUS_PATH.is_file():
            print(f"census artifact missing: {CENSUS_PATH}", file=sys.stderr)
            return 1
        committed = CENSUS_PATH.read_text(encoding="utf-8")
        if committed != serialized:
            print(
                "consumer census is stale — run `python scripts/ci/consumer_census.py --write`",
                file=sys.stderr,
            )
            return 1
        print("consumer census is up to date")
        return 0

    # Default: print a summary.
    for module in sorted(census["modules"]):  # type: ignore[call-overload]
        consumes = census["modules"][module]["consumes"]  # type: ignore[index]
        print(f"{module}: {len(consumes)} consumed path(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
