"""Bootstrap user-global canonical slash commands for the configured agents.

On every CLI startup, ``ensure_global_agent_commands()`` refreshes the
consumer-facing command files (the CLI-driven shims and Core's command
shells) in the
user-global command roots of the slash-command agents configured in the
current project that already hold them (none outside a project, #6470; no
first install, DL6). ``init``, ``agent config add``/``sync --create-missing``
and ``upgrade`` install them:

    ~/.claude/commands/
    ~/.gemini/commands/
    ~/.github/prompts/
    ... (one directory per configured agent)

This mirrors ``ensure_global_agent_skills()`` exactly — same version-lock
mechanism, same exclusive-lock concurrency guard, same read-only output files.

See ADR ``docs/adr/3.x/2026-04-07-1-global-slash-command-installation.md``
for the design rationale.

The prompt-driven mission-step commands render from Core's own command shells
(``specify_cli.assets.commands_root()``), not from a pack: a shell says how to
drive Spec Kitty, and the step guidance reaches the agent at run time from the
Mission's recorded definition (ADR-0007 I-2; Mission core-consumes-only-01MA3P9W,
FR-011). ``charter`` has no shell (``shims.registry.UNRENDERED_COMMANDS``).
"""

from __future__ import annotations

from collections.abc import Callable
import hashlib
import json
import logging
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from specify_cli.runtime.cli_version import get_cli_version as _get_cli_version
from specify_cli.runtime.home import get_kittify_home
from specify_cli.runtime.asset_preparation import _GlobalAssetPreparation
from specify_cli.tool_surface.operations import ApplyConsent, Disposition, FileState, OperationRoot, OwnerAssessment, OwnershipProof

if TYPE_CHECKING:
    from specify_cli.runtime.asset_preparation import AssetPreparation, RetireProof

logger = logging.getLogger(__name__)

_VERSION_FILENAME = "agent-commands.lock"
_LOCK_FILENAME = ".agent-commands.lock"
_VERSION_MARKER_PREFIX = "<!-- spec-kitty-command-version:"
_VERSION_MARKER_HEAD_LINES = 20

#: Freshness pre-check stamp (Lever C primary, operator Ruling 6 --
#: ``reviews/plan.ruling.md``). Deliberately a NEW file, never a repurposing
#: of ``_VERSION_FILENAME``: that file's on-disk shape is a plain CLI-version
#: string (``AssetPreparation.finish(stamp, _get_cli_version())`` writes
#: ``version.encode()`` verbatim) and an existing test
#: (``test_current_version_lock_does_not_mask_partial_global_commands``)
#: asserts that shape stays exactly the plain version string -- reusing that
#: filename for JSON would either break that contract or force a dual-shape
#: reader. A new file sidesteps both, and "no migration needed" already holds
#: for any new file (data-model.md's stamp contract: absence degrades to the
#: existing unconditional-render behavior).
#:
#: WP04-C1-003 (review cycle 1): the filename deliberately ends in ``.lock``,
#: NOT ``.json``, even though its content is JSON. ``asset_preparation.py``'s
#: shared ``_write_order`` sorts every apply-time write by ``(stage, depth,
#: path)``, and its stage classification -- not source-code call order --
#: is what actually determines apply sequence within one batch: a
#: ``.lock``-suffixed name is stage 6 (dead last, same bucket as
#: ``_VERSION_FILENAME`` below), while an ordinary content file is the
#: default stage 3. Measured directly (see the WP04 report): under the
#: PRIOR ``.json`` name, this stamp's destination path was consistently
#: SHALLOWER than the rendered command files' destination paths, so it sorted
#: stage 3 depth 6 -- BEFORE every stage-3 depth-7+ command-file write, not
#: after. ``_apply_retained_assets`` applies writes in that exact sorted
#: order and returns a "partial" outcome (with everything already applied to
#: disk left in place) the instant one write fails -- so a command-file write
#: failure ordered AFTER the stamp would have left a stale-but-"fresh"-looking
#: stamp on disk from a run that never actually completed, even though the
#: overall call still surfaced as a raised failure to its caller. The
#: ``.lock`` suffix is the SAME late-apply convention ``_VERSION_FILENAME``
#: already relies on (that is why IT ends in ``.lock`` despite also holding
#: plain text content, not an empty lock): it guarantees this stamp is
#: written to disk only after every other effect in the SAME batch -- every
#: rendered command file, the inventory, everything -- has already applied
#: without error, matching data-model.md's "write only after a full,
#: successful render-and-apply cycle completes" contract for real, not only
#: in code-comment discipline. See ``TestFreshnessStampAppliesLast`` in
#: ``tests/specify_cli/runtime/test_agent_commands.py`` for the red/green
#: proof (temporarily reverting this suffix back to ``.json`` reproduces the
#: pre-fix ordering hazard and fails that test).
_FRESHNESS_STAMP_FILENAME = "agent-commands-freshness.lock"

#: Freshness stamp schema (#6470, WP06). Schema 2 records the agent keys
#: proven healthy at (cli_version, template_source_signature) instead of the
#: one full-fleet key set, so a scoped call can short-circuit, and it records
#: that the retired ``~/.agent/workflows`` cleanup ran. A stamp without it
#: (schema 1, written before this change) reads as absent: the first run on
#: new code builds once, and that build runs the cleanup.
_FRESHNESS_SCHEMA = 2

#: The retired Antigravity slash-command row, frozen here for ONE purpose:
#: re-rendering what the old writer put in ``~/.agent/workflows`` so a file
#: with no inventory record can be proven ours by byte equality before it is
#: removed (#6470). Antigravity no longer has an ``AGENT_COMMAND_CONFIG`` row
#: (it is a command-skill agent), so ``get_global_command_dir("antigravity")``
#: raises ``KeyError``; nothing else may read this constant.
_RETIRED_ANTIGRAVITY_KEY = "antigravity"
_RETIRED_ANTIGRAVITY_ROW: dict[str, str] = {"dir": ".agent/workflows", "ext": "md", "arg_format": "$ARGUMENTS"}
_COMMAND_FILE_PREFIX = "spec-kitty."

#: sha256 of the global command file stable 3.2.7 wrote for each command this release no
#: longer renders, by output format: one byte sequence for every Markdown agent and one for
#: the TOML agents (Gemini, Qwen). 3.2.7 kept no inventory, so these bytes are the only proof
#: that such a file is Spec Kitty's own unedited output; a name or a version marker proves
#: nothing for a removal (#8818; plan A-M8, R-M5). Read from a ``spec-kitty-cli==3.2.7``
#: install on Linux: the bytes are in ``tests/upgrade/fixtures/retirement/global-commands-3.2.7/``.
#: 3.2.7 wrote these files in text mode, so on Windows they have CRLF line endings and
#: other digests: there they are kept and named, never removed.
#: Release candidates are not listed: what they wrote is removed by its inventory record.
_RETIRED_COMMAND_RENDERS: dict[str, dict[str, str]] = {
    "merge": {
        "md": "5d5be00a242003a54622af7e46a982b48f983ec5c44ac0bfe9455dfe285677a0",
        "toml": "0bc4a158ed0de5966922a3a8a95f9548edd82b4e61c34a7e8557348fb69bb371",
    },
    "charter": {
        "md": "edc20f859e5c3290002339383bb088d25d796dd3d1f83fab5b2142dabc6156be",
        "toml": "8c8eb312904e150b16b02aa5d700494cc488af33dd05a7ac1ee8a4c524581153",
    },
    "dashboard": {
        "md": "6906f7a781c41d8883ec1090adbc89a7748ad83a704ee00c734517bbabd969a1",
        "toml": "49ae2e4dd7b5617ad6892dc2c62322896087ad7143f3eba61352117efe1afd2a",
    },
}

#: Slash-command agents added after 3.2.7: it never wrote a file into their directories.
_AGENTS_ADDED_AFTER_3_2_7 = frozenset({"llxprt"})


def retired_command_files(agent_key: str) -> dict[str, tuple[str, str]]:
    """``{filename: (command, sha256)}`` of the retired commands' 3.2.7 files for *agent_key*.

    The filename is the one 3.2.7 wrote into that agent's global command directory, and
    the digest is that of the bytes it wrote there. Empty for an agent 3.2.7 wrote no
    command files for: one without a slash-command row, or one added since.
    """
    from specify_cli.core.config import AGENT_COMMAND_CONFIG

    config = AGENT_COMMAND_CONFIG.get(agent_key)
    if config is None or agent_key in _AGENTS_ADDED_AFTER_3_2_7:
        return {}
    render = "toml" if config["ext"] == "toml" else "md"
    return {_compute_output_filename(command, agent_key): (command, digests[render]) for command, digests in _RETIRED_COMMAND_RENDERS.items()}


def _retired_command_proof(prepared: AssetPreparation, agent_key: str, existing: Path) -> RetireProof | None:
    """The byte proof for *existing* when it is a regular file named as a retired command's, else ``None``.

    ``None`` leaves ``retire`` with the inventory record as its only proof. It is given
    for every other name on purpose: with a byte proof ``retire`` judges an unrecorded
    directory by its children, so an empty directory of the user's would be removed.
    A directory or a link under a retired command's name gets no proof either.
    """
    retired = retired_command_files(agent_key).get(existing.name)
    if retired is None or prepared.observe(existing, role="destination_probe").kind != "file":
        return None
    expected = retired[1]
    return lambda _path, sha256: sha256 == expected


# ---------------------------------------------------------------------------
# Path helpers
# ---------------------------------------------------------------------------


def get_global_command_dir(agent_key: str) -> Path:
    """Return the user-global command directory for *agent_key*.

    Mirrors the project-local ``AGENT_COMMAND_CONFIG[agent_key]["dir"]`` path
    beneath the user's home directory unless the agent has a documented
    user-global config root.  For example::

        "claude" → ~/.claude/commands/ ($CLAUDE_CONFIG_DIR/commands/ when set)
        "gemini" → ~/.gemini/commands/
        "copilot" → ~/.github/prompts/
        "opencode" → ~/.config/opencode/commands/
        "llxprt" → ~/Library/Preferences/llxprt-code/commands/ (macOS)
    """
    from specify_cli.core.config import AGENT_COMMAND_CONFIG, agent_user_config_root

    # Every agent with a documented config root keeps its global commands in
    # ``<root>/commands`` (the single authority, ``agent_user_config_root``).
    root = agent_user_config_root(agent_key)
    if root is not None:
        return root / "commands"

    config = AGENT_COMMAND_CONFIG[agent_key]
    return Path.home() / str(config["dir"])


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _compute_output_filename(command: str, agent_key: str) -> str:
    """Return the on-disk filename for *command* rendered for *agent_key*."""
    from specify_cli.core.config import AGENT_COMMAND_CONFIG

    config = AGENT_COMMAND_CONFIG.get(agent_key)
    if config is None:
        return f"spec-kitty.{command}.md"

    ext: str = config["ext"]
    stem = command
    if ext:
        return f"spec-kitty.{stem}.{ext}"
    return f"spec-kitty.{stem}"


def _expected_command_filenames(agent_key: str) -> set[str]:
    """Return the complete managed command filename set for *agent_key* (the CLI-driven shims)."""
    from specify_cli.shims.registry import RENDERED_SLASH_COMMANDS

    return {_compute_output_filename(command, agent_key) for command in sorted(RENDERED_SLASH_COMMANDS)}


def _file_has_current_version_marker(path: Path, cli_version: str) -> bool:
    """Return True when *path* has this CLI version's managed marker."""
    expected = f"{_VERSION_MARKER_PREFIX} {cli_version} -->"
    try:
        content = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False

    return any(line.strip() == expected for line in content.splitlines()[:_VERSION_MARKER_HEAD_LINES])


#: One managed marker line, capturing the CLI version it names. Byte-level
#: twin of ``_VERSION_MARKER_PREFIX`` so the predecessor check compares the
#: exact bytes the renderers emit (including the TOML agents, whose marker
#: sits inside the ``prompt = """..."""`` body rather than after frontmatter).
_VERSION_MARKER_LINE = re.compile(rb"(?m)^<!-- spec-kitty-command-version: ([^\r\n]+?) -->\r?\n")


def _is_canonical_predecessor(existing: bytes, desired: bytes, current_version: str) -> bool:
    """Return True when *existing* command-file bytes provably came from a spec-kitty release.

    #4609: a file whose managed marker names a DIFFERENT CLI version carries
    spec-kitty's own provenance stamp from that other release, so upgrading it
    in place is provenance-safe even when the rendered content changed between
    the two releases. Without this, a 3.2.7 -> 4.x upgrade silently left every
    content-changed command file (specify/plan/tasks/analyze) at the old
    version: the pre-4.x install wrote no asset inventory, so ``asset()``
    could prove neither ownership nor equality and preserved each file as an
    "Unproven existing asset" -- permanently, with no warning.

    A marker naming the CURRENT version only qualifies when the bytes are
    otherwise identical: current-version marker plus drifted content is a
    user edit of this release's own output, which stays preserved.
    """
    match = _VERSION_MARKER_LINE.search(existing)
    if match is None:
        return False
    declared = match.group(1).decode("utf-8", "replace").strip()
    if declared != current_version:
        return True
    return _VERSION_MARKER_LINE.sub(b"", existing) == _VERSION_MARKER_LINE.sub(b"", desired)


def _agent_commands_healthy(agent_key: str, cli_version: str) -> bool:
    """Return True when one agent's global command directory is complete."""
    expected = _expected_command_filenames(agent_key)
    if not expected:
        return False

    output_dir = get_global_command_dir(agent_key)
    if not output_dir.is_dir():
        return False

    existing = {path.name for path in output_dir.iterdir() if path.is_file() and path.name.startswith("spec-kitty.")}
    if existing != expected:
        return False

    return all(_file_has_current_version_marker(output_dir / filename, cli_version) for filename in expected)


def _all_global_agent_commands_healthy(
    cli_version: str,
    agent_keys: list[str] | None = None,
) -> bool:
    """Return True when every command-layer agent has a complete command set."""
    from specify_cli.core.config import AGENT_COMMAND_CONFIG

    keys = agent_keys if agent_keys is not None else list(AGENT_COMMAND_CONFIG.keys())
    return all(_agent_commands_healthy(agent_key, cli_version) for agent_key in keys)


def _render_agent_commands(agent_key: str) -> tuple[tuple[str, bytes], ...]:
    """Render the complete agent bundle: the CLI-driven shims and Core's command shells."""
    from specify_cli.assets import commands_root
    from specify_cli.core.config import AGENT_COMMAND_CONFIG
    from specify_cli.shims.generator import generate_shim_content_for_agent
    from specify_cli.shims.registry import CLI_DRIVEN_COMMANDS, RENDERED_SLASH_COMMANDS
    from specify_cli.template.asset_generator import render_command_template

    config = AGENT_COMMAND_CONFIG[agent_key]
    rendered: list[tuple[str, bytes]] = []
    for command in sorted(RENDERED_SLASH_COMMANDS):
        if command in CLI_DRIVEN_COMMANDS:
            content = generate_shim_content_for_agent(command, agent_key)
        else:
            content = render_command_template(
                template_path=commands_root() / f"{command}.md",
                script_type="sh",  # a shell names no script; the type selects nothing
                agent_key=agent_key,
                arg_format=config["arg_format"],
                extension=config["ext"],
            )
        rendered.append((_compute_output_filename(command, agent_key), content.encode("utf-8")))
    return tuple(rendered)


def _command_effect_owners(path: Path, roots: dict[str, Path]) -> tuple[str, ...]:
    """Attribute members/parents physically; shared cache supports the batch."""
    owners = tuple(key for key, directory in roots.items() if path == directory or path.parent == directory or path in directory.parents)
    return owners or tuple(roots)


# ---------------------------------------------------------------------------
# Freshness pre-check (Lever C primary, operator Ruling 6)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _FreshnessStamp:
    """The SOURCE-side fields of the schema-2 freshness stamp.

    ``healthy_keys`` names the agents a completed build rendered at this
    ``cli_version`` and ``template_source_signature``. It is a claim about
    the source side only (PLAN-ARCH-001 in ``data-model.md``): destination
    health is still verified separately, for the requested keys, via
    ``_all_global_agent_commands_healthy()``. Only schema-2 stamps are read,
    and schema 2 means the retired ``~/.agent/workflows`` cleanup has run.
    """

    cli_version: str
    template_source_signature: str
    healthy_keys: tuple[str, ...]


def _rendering_pipeline_signature() -> bytes:
    """Return a content hash of the rendering CODE this output depends on.

    WP04-C1-004 (review cycle 1): ``_get_cli_version()`` returns the static
    ``pyproject.toml`` version string, not a build/commit-scoped value, so on
    an editable/dev install -- the exact install shape this mission's own WP
    agents and reviewers run under -- a contributor changing the rendering
    code without touching template content and without bumping
    ``pyproject.toml``'s version would otherwise go completely undetected by
    both the stamp comparison and the destination-health marker check (the
    marker only encodes ``cli_version``, unchanged). Hashing this module's own
    source plus the renderer modules it actually calls
    (``template.asset_generator.render_command_template`` /
    ``render_template_text``, ``shims.generator.generate_shim_content_for_agent``)
    folds that code surface into the freshness stamp's signature so a
    same-version rendering-code change is detected too. Deliberately not
    caught here, matching ``_template_source_signature``: a rendering module
    that cannot be located/read is a genuine failure the caller must fall
    through on, never mask as "unchanged".

    Landing fold (PR #4992): ``core.config.AGENT_COMMAND_CONFIG`` (each
    agent's ``arg_format``/``ext``) is itself a rendered-content input --
    ``render_command_template(arg_format=config["arg_format"],
    extension=config["ext"])`` reads it directly -- but was not part of this
    signature, so a same-version ``arg_format``-only edit changed rendered
    content while leaving the freshness stamp matching, wrongly skipping the
    re-render. A stable, sorted JSON dump of the config dict is folded into
    the hash below to close that hole.
    """
    from specify_cli.core.config import AGENT_COMMAND_CONFIG
    from specify_cli.shims import generator as shim_generator
    from specify_cli.template import asset_generator

    module_files: list[str] = [f for f in (__file__, asset_generator.__file__, shim_generator.__file__) if f]
    hasher = hashlib.sha256()  # noqa: TID251 -- raw code-signature integrity hash, not charter hashing
    for module_file in sorted(module_files):
        hasher.update(module_file.encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(Path(module_file).read_bytes())
        hasher.update(b"\0")
    hasher.update(json.dumps(AGENT_COMMAND_CONFIG, sort_keys=True).encode("utf-8"))
    return hasher.digest()


def _template_source_signature() -> str:
    """Return a content-based signature of what the rendered output depends on.

    Cheap relative to a full render: one pass hashing every command shell's
    relative path and bytes (``specify_cli.assets.commands_root()``), plus the
    rendering pipeline's own code (:func:`_rendering_pipeline_signature`). Any
    content or filename change of a shell, or any change to the rendering code,
    changes the digest; that lets the freshness pre-check detect a shell change
    without rendering anything. Deliberately not caught here: a shell directory
    that cannot be walked or read is a genuine failure the caller must fall
    through on, never mask as "unchanged".
    """
    from specify_cli.assets import commands_root

    shells = commands_root()
    hasher = hashlib.sha256()  # noqa: TID251 -- raw source-tree integrity signature, not charter hashing
    for path in sorted(p for p in shells.rglob("*") if p.is_file()):
        hasher.update(path.relative_to(shells).as_posix().encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(path.read_bytes())
        hasher.update(b"\0")
    hasher.update(_rendering_pipeline_signature())
    return hasher.hexdigest()


def _read_freshness_stamp(path: Path) -> _FreshnessStamp | None:
    """Read the freshness stamp; anything unreadable or malformed reads as absent.

    Narrowly scoped to the READ only (data-model.md's PLAN-ARCH-002): a
    missing file, a torn/partial write, legacy content, or a schema this
    version does not recognise are all treated identically to "no stamp" --
    degrading back to today's unconditional render, never raising. This is
    REQUIRED regardless of filename choice (see the module-level comment on
    ``_FRESHNESS_STAMP_FILENAME``): the very first read of a freshly
    introduced stamp file is also just "absent", handled by the same path.
    A schema-1 stamp (no ``schema`` field, one ``agent_keys`` list) is such
    an unrecognised schema: it forces one build, which also runs the retired
    ``~/.agent/workflows`` cleanup (#6470). Render/write errors are handled
    separately and must NOT be caught here.
    """
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return None
    try:
        payload = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(payload, dict) or payload.get("schema") != _FRESHNESS_SCHEMA:
        return None
    cli_version = payload.get("cli_version")
    signature = payload.get("template_source_signature")
    healthy_keys = payload.get("healthy_keys")
    if not isinstance(cli_version, str) or not isinstance(signature, str):
        return None
    if not isinstance(healthy_keys, list) or not all(isinstance(key, str) for key in healthy_keys):
        return None
    return _FreshnessStamp(cli_version, signature, tuple(healthy_keys))


def _freshness_stamp_matches(stamp: _FreshnessStamp | None, *, cli_version: str, template_source_signature: str, agent_keys: tuple[str, ...]) -> bool:
    """Return True when *stamp* matches current sources and covers every requested key.

    Conditions 1-3 of data-model.md's four-condition contract, with the key
    condition widened from equality to coverage (#6470, WP06): a scoped call
    is fresh when each of its *agent_keys* is among the stamp's
    ``healthy_keys``. An empty request is covered by any matching stamp.
    The fourth, destination-health condition is checked separately by the
    caller so this function stays pure/testable.
    """
    return (
        stamp is not None
        and stamp.cli_version == cli_version
        and stamp.template_source_signature == template_source_signature
        and set(agent_keys) <= set(stamp.healthy_keys)
    )


def _freshness_short_circuit(
    batch: _GlobalAssetPreparation | None,
    home: Path,
    root: OperationRoot,
    consent: ApplyConsent,
    requested_keys: tuple[str, ...],
) -> OwnerAssessment | None:
    """Return the short-circuit assessment when fresh+healthy; else ``None``.

    ``None`` means "fall through to the unconditional render path" -- the
    only two outcomes this function has. It never itself decides to skip on
    uncertainty: an unreadable/malformed stamp, a source tree that cannot be
    walked, or a destination-health check that cannot complete all read as
    "not fresh" (``None``), never as "fresh" (Ruling 6's binding condition:
    a missed refresh must never be silent). Runs entirely without
    constructing an ``AssetPreparation`` -- see
    ``assess_global_agent_commands``'s docstring for the SK-243 rationale.

    The caller decides eligibility (``assess_global_agent_commands``: a
    full-fleet call or one that opts in); *requested_keys* is the resolved
    key set, full-fleet or scoped. A batched call
    (``batch is not None``) returns ``None`` unconditionally, deferring to
    the render path exactly as before. Destination health is checked for the
    requested keys only; the retired ``~/.agent/workflows`` folder is never
    looked at here (a schema-2 stamp records that its cleanup already ran).
    """
    if batch is not None:
        return None
    cli_version = _get_cli_version()
    try:
        signature = _template_source_signature()
    except OSError:
        return None
    stamp = _read_freshness_stamp(home / "cache" / _FRESHNESS_STAMP_FILENAME)
    if not _freshness_stamp_matches(stamp, cli_version=cli_version, template_source_signature=signature, agent_keys=requested_keys):
        return None
    try:
        healthy = _all_global_agent_commands_healthy(cli_version, list(requested_keys))
    except OSError:
        return None
    if not healthy:
        return None
    return OwnerAssessment("slash_commands", root, consent=consent)


def _stamp_payload(home: Path, built_keys: tuple[str, ...]) -> bytes:
    """Return the schema-2 stamp bytes a successful build of *built_keys* certifies.

    Prior ``healthy_keys`` are kept when the prior stamp names the same
    ``cli_version`` and signature (a scoped build adds to the fleet another
    scope already proved); otherwise only *built_keys* are claimed.
    """
    cli_version = _get_cli_version()
    signature = _template_source_signature()
    prior = _read_freshness_stamp(home / "cache" / _FRESHNESS_STAMP_FILENAME)
    healthy = set(built_keys)
    if prior is not None and prior.cli_version == cli_version and prior.template_source_signature == signature:
        healthy.update(prior.healthy_keys)
    return json.dumps(
        {
            "schema": _FRESHNESS_SCHEMA,
            "cli_version": cli_version,
            "template_source_signature": signature,
            "healthy_keys": sorted(healthy),
            "retired_surfaces_cleaned": True,
        },
        sort_keys=True,
    ).encode("utf-8")


# ---------------------------------------------------------------------------
# Retired ``~/.agent/workflows`` cleanup (#6470, WP06)
# ---------------------------------------------------------------------------


def _retired_workflows_dir() -> Path:
    """Return the retired Antigravity global workflows folder (hard-coded, never via the config row)."""
    return Path.home() / _RETIRED_ANTIGRAVITY_ROW["dir"]


def _is_real_directory_below_home(path: Path) -> bool:
    """Return True when every component of *path* below the home folder is a real directory.

    A symlink anywhere below home (``~/.agent`` or ``~/.agent/workflows``),
    a non-directory, or an absent component returns False: the cleanup is
    refused, so it can never follow a link out of the home folder.
    """
    current = Path.home()
    for part in path.relative_to(current).parts:
        current = current / part
        if current.is_symlink() or not current.is_dir():
            return False
    return True


def _with_agent_upgrade_check(rendered: str) -> str:
    """Re-insert the agent upgrade-check block the old Antigravity render carried.

    ``render_command_template`` prepends that block only for agents with an
    ``AGENT_COMMAND_CONFIG`` row, which Antigravity no longer has. The old
    writer's Markdown output was frontmatter, marker line, blank line, body, the
    body starting with the block, so it is re-applied to the text after the
    first marker line and its blank separator.
    """
    from specify_cli.agent_upgrade_prompt import prepend_agent_upgrade_check

    match = re.search(r"(?m)^<!-- spec-kitty-command-version: [^\n]+ -->\n\n", rendered)
    if match is None:
        return rendered
    # Typed pin: ``specify_cli.*`` is ``follow_imports = "skip"``, so the helper reads as ``Any``.
    body: str = prepend_agent_upgrade_check(rendered[match.end() :])
    return rendered[: match.end()] + body


def _retired_antigravity_command_bytes(command: str) -> bytes | None:
    """Return what the old writer rendered into ``~/.agent/workflows`` for *command* at this version.

    The old writer rendered every command this version renders: the CLI-driven
    shims and, from Core's command shells, the prompt-driven ones. ``None`` for
    a name that is not a current command (it cannot be proven by a current
    render and is kept).
    """
    from specify_cli.assets import commands_root
    from specify_cli.shims.generator import generate_shim_content
    from specify_cli.shims.registry import CLI_DRIVEN_COMMANDS, SHELL_COMMANDS
    from specify_cli.template.asset_generator import render_command_template

    row = _RETIRED_ANTIGRAVITY_ROW
    if command in SHELL_COMMANDS:
        rendered = render_command_template(
            template_path=commands_root() / f"{command}.md",
            script_type="sh",  # a shell names no script; the type selects nothing
            agent_key=_RETIRED_ANTIGRAVITY_KEY,
            arg_format=row["arg_format"],
            extension=row["ext"],
        )
        return _with_agent_upgrade_check(rendered).encode("utf-8")
    if command in CLI_DRIVEN_COMMANDS:
        shim: str = generate_shim_content(command, _RETIRED_ANTIGRAVITY_KEY, row["arg_format"])
        return shim.encode("utf-8")
    return None


def _retire_antigravity_workflows(prepared: AssetPreparation) -> None:
    """Stage removal of Spec Kitty's own ``spec-kitty.*.md`` files in ``~/.agent/workflows``.

    Proof is one of two, never a name or a marker alone (plan A-M8):

    * an inventory record (``prepared.retire``, which also keeps an edited
      recorded file), or
    * for a file with no record, the exact CURRENT-version marker line AND
      byte equality with a render from the frozen retired row. A marker
      naming another version is never deletion proof (R-M5): the
      ``_is_canonical_predecessor`` different-version branch is for in-place
      upgrades, not removal.

    Other files and the folder itself are never touched; a symlinked or
    non-directory component refuses the whole cleanup.
    """
    workflows = _retired_workflows_dir()
    if not _is_real_directory_below_home(workflows):
        return
    if prepared.observe(workflows, members=True, role="destination_probe").kind != "directory":
        return
    cli_version = _get_cli_version()
    suffix = "." + _RETIRED_ANTIGRAVITY_ROW["ext"]
    for name in sorted(child.name for child in workflows.iterdir()):
        if not (name.startswith(_COMMAND_FILE_PREFIX) and name.endswith(suffix)):
            continue
        child = workflows / name
        if child.relative_to(prepared.root.path).as_posix() in prepared.previous:
            prepared.retire(child)
            continue
        if prepared.observe(child, role="destination_probe").kind != "file" or not _file_has_current_version_marker(child, cli_version):
            continue
        canonical = _retired_antigravity_command_bytes(name[len(_COMMAND_FILE_PREFIX) : -len(suffix)])
        if canonical is not None:
            prepared.retire_canonical(child, canonical, "retired-antigravity-render")


# ---------------------------------------------------------------------------
# Startup scope (#6470, #3048 context)
# ---------------------------------------------------------------------------


def _project_slash_agent_scope() -> list[str]:
    """The configured slash-command agents whose global command root holds Spec Kitty's commands.

    The configured set comes from the project at the working directory
    (``startup_assets.configured_agents_in_working_project``); outside a
    project, without ``.kittify/config.yaml``, or with an unreadable config it
    is empty: nothing is written. An empty list never means "all agents". An
    agent whose global command root holds no ``spec-kitty.*`` file was never
    installed there and is not first-installed by startup (DL6): ``init``,
    ``agent config add``, ``agent config sync --create-missing`` and
    ``upgrade`` install it.
    """
    from specify_cli.core.config import configured_slash_agents
    from specify_cli.runtime.startup_assets import configured_agents_in_working_project

    configured = configured_slash_agents(configured_agents_in_working_project())
    return [agent for agent in configured if _has_installed_commands(get_global_command_dir(agent))]


def _has_installed_commands(output_dir: Path) -> bool:
    """Whether *output_dir* holds a ``spec-kitty.*`` command file (an earlier install)."""
    try:
        return any(child.name.startswith(_COMMAND_FILE_PREFIX) for child in output_dir.iterdir())
    except OSError:
        return False


def assess_global_agent_commands(
    *,
    agent_keys: list[str] | None = None,
    consent: ApplyConsent = ApplyConsent(),
    _batch: _GlobalAssetPreparation | None = None,
    _short_circuit: bool = False,
) -> OwnerAssessment:
    """Read/render the entire selected agent bundle without installing sources.

    ``agent_keys=None`` selects every slash-command agent; a list (including
    an empty one, which selects none) selects exactly those agents. A scoped
    call never updates the all-agent version stamp. Unknown prefixed paths
    and edited generated files are preserved, independent of marker freshness;
    a managed marker naming a *different* CLI version proves canonical
    provenance and migrates in place even when the content changed between
    releases (#4609). Canonical command files that still cannot be migrated
    are never silent: one warning names them.

    Every build also stages removal of Spec Kitty's own files from the
    retired ``~/.agent/workflows`` folder (``_retire_antigravity_workflows``,
    #6470) and writes the schema-2 freshness stamp for the keys it built.

    **Freshness pre-check (Lever C primary, operator Ruling 6).** For a
    non-batched call (``_batch=None``) that is either full-fleet
    (``agent_keys=None``) or opts in with ``_short_circuit=True`` -- what
    ``ensure_global_agent_commands()`` passes, scoped or project-scoped, on
    every non-fast-pathed CLI startup -- this reads a small on-disk stamp and,
    only when (cli_version, template_source_signature) match, every
    requested key is among the stamp's ``healthy_keys``, AND every requested
    agent's rendered destination is independently verified healthy, returns
    immediately with an empty assessment -- no
    render, no ``AssetPreparation`` construction at all. Both checks run
    strictly before any ``AssetPreparation`` object exists (data-model.md's
    SK-243 immunity property: this path never calls ``observe()`` on an
    ``AssetPreparation``, so it can never enter ``check_assets()``'s
    drift-recheck machinery). Any uncertainty -- an unreadable/malformed
    stamp, a source tree that cannot be walked, an unhealthy destination --
    falls through to the unconditional render-then-diff path below, never to
    a skip; a missed refresh must never be silent (Ruling 6's binding
    condition). A scoped call that does not opt in always builds: its
    callers (the tool-surface provider) recheck and apply the returned
    assessment, which needs the retained preparation a build carries.
    """
    from specify_cli.core.config import AGENT_COMMAND_CONFIG
    from specify_cli.runtime.asset_preparation import AssetPreparation, build_serialized, digest, global_asset_root, incomplete

    home = get_kittify_home()
    all_roots = tuple(get_global_command_dir(key) for key in AGENT_COMMAND_CONFIG)
    root = global_asset_root("slash_commands", (home, *all_roots))

    requested_keys = tuple(sorted(set(AGENT_COMMAND_CONFIG if agent_keys is None else agent_keys)))
    eligible = agent_keys is None or _short_circuit
    short_circuit = _freshness_short_circuit(_batch, home, root, consent, requested_keys) if eligible else None
    if short_circuit is not None:
        return short_circuit

    def _build() -> tuple[AssetPreparation, OwnerAssessment]:
        prepared = AssetPreparation("slash_commands", root, home / "cache", _LOCK_FILENAME, consent, known_roots=all_roots)
        keys = requested_keys
        selected_roots: dict[str, Path] = {}
        canonical_names: set[str] = set()
        for key in keys:
            if key not in AGENT_COMMAND_CONFIG:
                raise ValueError(f"Unknown slash-command agent: {key}")
            output = get_global_command_dir(key)
            selected_roots[key] = output
            # #4017 rescope: ``output`` is this owner's OWN managed
            # destination, never a source read -- see the identical
            # rationale on ``assess_global_agent_skills``'s
            # ``destination_root`` probe. Without this tag, an untagged
            # probe here (and the untagged ``target`` probe below) defaults
            # to "source_read", which only ever upgrades and never
            # downgrades -- permanently poisoning this whole tree's role
            # and turning a concurrent peer's legitimate destination
            # materialization into unretractable "source drift".
            state = prepared.observe(output, members=True, role="destination_probe")
            if state.kind not in {"directory", "absent"}:
                prepared.preserve(output, "Unproven command directory replacement")
                continue
            rendered = _render_agent_commands(key)
            canonical = {name for name, _content in rendered}
            canonical_names.update(canonical)
            for name, content in rendered:
                target = output / name
                predecessor = False
                if prepared.observe(target, role="destination_probe").kind == "file":
                    # #4174 landing-pass: read these EXISTING DESTINATION bytes
                    # directly, never via `prepared.source()` -- that helper's
                    # default role is "source_read", and re-observing `target`
                    # under that role here would silently downgrade both
                    # `target` and (via observe()'s ancestor walk) `output`
                    # itself from "destination_probe" to "source_read",
                    # permanently disabling Concern 2's peer-tolerance for the
                    # whole destination tree on any WARM reassess where
                    # existing command files are already present. The
                    # `observe()` call just above already confirmed this is a
                    # regular file under the owner's own managed destination.
                    existing_bytes = target.read_bytes()
                    # #4609: a managed marker naming a different CLI version
                    # proves the bytes are an older release's canonical output
                    # (the pre-4.x line wrote no inventory to prove it with),
                    # so they are a canonical predecessor even when the
                    # rendered content changed between the two releases.
                    predecessor = _is_canonical_predecessor(existing_bytes, content, _get_cli_version())
                prepared.asset(target, content, 0o444, canonical_predecessor=predecessor)
            if state.kind == "directory":
                for existing in output.iterdir():
                    if existing.name not in canonical:
                        prepared.retire(existing, proven=_retired_command_proof(prepared, key, existing))
        _retire_antigravity_workflows(prepared)
        # Written into the SAME AssetPreparation batch as the rendered
        # command files above, staged, locked and applied atomically
        # together with the render it describes (data-model.md's "write
        # only after a full, successful render-and-apply cycle
        # completes" contract): a partial/failed run never reaches here
        # with a *different* set of effects than what actually gets
        # applied, and a torn write cannot poison the stamp into
        # claiming freshness the destination files don't back up.
        #
        # Deliberately ``prepared.overwrite_internal()`` (the public
        # counterpart of the same primitive ``finish()`` uses for
        # ``_VERSION_FILENAME`` below -- PR-BOUNDARY-001), NEVER
        # ``prepared.asset()``: ``asset()``'s drift-preservation logic
        # is correct for USER-facing command files (never clobber an
        # edit it cannot prove is unowned) but wrong for this internal
        # cache-only bookkeeping file -- a hand-corrupted or torn-write
        # stamp is never "owned" by the prior inventory entry, so
        # ``asset()`` would PRESERVE it forever (a verified failure mode:
        # every subsequent read stays malformed, degrading this whole
        # mechanism back to "always slow" permanently instead of
        # self-healing on the very next successful render, contradicting
        # data-model.md's explicit "overwrite with a fresh,
        # correctly-shaped stamp on success" requirement).
        freshness_path = home / "cache" / _FRESHNESS_STAMP_FILENAME
        prepared.parents(freshness_path)
        freshness_payload = _stamp_payload(home, keys)
        prepared.overwrite_internal(
            freshness_path,
            FileState("file", sha256=digest(freshness_payload), mode=0o644),
            freshness_payload,
            OwnershipProof("managed_path", f"{prepared.owner}:freshness-stamp"),
        )
        stamp = home / "cache" / _VERSION_FILENAME if agent_keys is None else None
        assessment = prepared.finish(stamp, _get_cli_version())
        if selected_roots:
            # With no agent selected (a project-scoped startup outside a
            # project) the effects keep the owner itself as logical owner:
            # an empty owner tuple is not a valid effect.
            assessment = replace(
                assessment,
                effects=tuple(replace(effect, logical_owners=_command_effect_owners(effect.destination, selected_roots)) for effect in assessment.effects),
            )
        retired_prefix = _retired_workflows_dir().relative_to(root.path).as_posix() + "/"
        _warn_unmigrated_commands(tuple(d for d in assessment.dispositions if not (d.path or "").startswith(retired_prefix)), canonical_names)
        return prepared, assessment

    try:
        # #4017 rescope: escalate ONLY the local build (never `_batch.include()`,
        # called once below on the stabilized result) so an escalated rebuild
        # can never replay stale partial mutations into a shared, cross-owner
        # batch.
        prepared, assessment = build_serialized(_build, logger=logger)
        if _batch is not None:
            _batch.include(prepared, assessment.effects)
        return assessment
    except (OSError, ValueError, KeyError) as exc:
        return incomplete("slash_commands", root, exc)


def _warn_unmigrated_commands(dispositions: tuple[Disposition, ...], canonical_names: set[str]) -> None:
    """Name every canonical command file this assessment could not migrate (#4609).

    ``asset()`` deliberately preserves an existing file it cannot prove is
    unedited canonical output -- that refusal is the safe half of the
    contract; this warning is the other half: the ones it refused are never
    silent. Scoped to the canonical filename set so a user's own unrelated
    ``spec-kitty.*`` file or an unproven command directory is not reported
    here (those keeps are deliberate too, and ``retire()`` already keeps them
    namelessly).
    """
    unmigrated = sorted(
        f"{disposition.path} ({disposition.reason})"
        for disposition in dispositions
        if disposition.state in {"preserve", "consent_required"} and (disposition.path or "").rsplit("/", 1)[-1] in canonical_names
    )
    if not unmigrated:
        return
    logger.warning(
        "spec-kitty could not migrate %d global command file(s) and left them unchanged: %s. "
        "Their contents differ from this version's canonical command output and could not be "
        "proven unedited; remove the named files and run any spec-kitty command to reinstall them.",
        len(unmigrated),
        ", ".join(unmigrated),
    )


def _apply_command_assessment(assessment: OwnerAssessment, *, rebuild: Callable[[], OwnerAssessment]) -> None:
    """Mirror ``bootstrap.ensure_runtime()``'s re-assess-under-lock (#4017 WP03)
    via the shared ``asset_preparation.apply_with_reassess`` helper (#4174
    landing-pass) -- see its docstring for the full mechanism.
    """
    from specify_cli.runtime.asset_preparation import apply_with_reassess, startup_asset_error

    if not assessment.complete:
        raise startup_asset_error(assessment.owner_key, assessment.diagnostics)
    if not assessment.effects:
        return
    result = apply_with_reassess(
        assessment,
        rebuild,
        ApplyConsent(automatic=True),
        converged_log_message="global agent commands already materialized by a concurrent peer; nothing applied.",
        logger=logger,
    )
    if result.outcome not in {"applied", "skipped"}:
        raise startup_asset_error(result.owner_key, result.diagnostics)


def _sync_agent_commands(agent_key: str) -> None:
    """Retain the existing scoped owner entry point using prepared output."""
    _apply_command_assessment(
        assess_global_agent_commands(agent_keys=[agent_key]),
        rebuild=lambda: assess_global_agent_commands(agent_keys=[agent_key]),
    )


def ensure_global_agent_commands(*, agent_keys: list[str] | None = None) -> None:
    """Ensure actual global command health, retaining unchanged bytes and mtimes.

    Without *agent_keys* (the CLI startup call) the scope is the slash-command
    agents configured in the project at the working directory whose global
    command root already holds Spec Kitty's commands, and none outside a
    project (#6470, #3048 context, DL6): startup refreshes, it never makes a
    first install. Pass *agent_keys* to name the agents explicitly (an
    explicit install: ``init``, ``agent config add``/``sync``, doctor repair).
    """
    keys = _project_slash_agent_scope() if agent_keys is None else agent_keys
    _apply_command_assessment(
        assess_global_agent_commands(agent_keys=keys, _short_circuit=True),
        rebuild=lambda: assess_global_agent_commands(agent_keys=keys),
    )
