"""The project record in ``.kittify/metadata.yaml``: the release and schema a project is at."""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass
from kernel.clock import datetime, now_utc, parse_iso
from pathlib import Path
from typing import Any

import yaml

from specify_cli.core.atomic import atomic_write
from specify_cli.core.yaml_section_lines import cut_section_keys
from specify_cli.migration.schema_version import METADATA_READ_ERRORS

logger = logging.getLogger(__name__)


def _mask_volatile_metadata(text: str) -> str:
    """Return ``text`` with the volatile ``last_upgraded_at`` timestamp
    neutralized for compare-before-write (issue #1871).

    A caller may set ``last_upgraded_at`` on every run, even a no-op; masking its
    value lets a no-op save compare equal and skip, keeping the on-disk timestamp stable.

    ``schema_version`` is intentionally NOT masked (#3334): ``ProjectMetadata``
    round-trips it like any other field (see ``load``/``save`` below), so a
    legitimate ``schema_version`` change must be visible to the
    compare-before-write and force a write rather than being silently dropped.
    """
    masked: list[str] = []
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("last_upgraded_at:"):
            indent = line[: len(line) - len(stripped)]
            masked.append(f"{indent}last_upgraded_at: <masked>")
            continue
        masked.append(line)
    return "\n".join(masked)


@dataclass
class ProjectMetadata:
    """Metadata for a Spec Kitty project stored in .kittify/metadata.yaml."""

    version: str
    initialized_at: datetime
    last_upgraded_at: datetime | None = None
    # schema_version round-trips spec_kitty.schema_version (#3334): load()
    # populates it from disk and save() writes it back unconditionally, so no
    # save() caller (success path, failed-migration recording, doctor,
    # regeneration, ...) can silently strip it. ``None`` means the field is
    # genuinely absent (a pre-3.x project that has never been migrated) and
    # must continue to write no key, preserving LEGACY classification.
    schema_version: int | None = None

    @classmethod
    def load(cls, kittify_dir: Path) -> ProjectMetadata | None:
        """Load metadata from .kittify/metadata.yaml.

        Args:
            kittify_dir: Path to the .kittify directory

        Returns:
            ProjectMetadata if file exists, None otherwise
        """
        metadata_path = kittify_dir / "metadata.yaml"
        if not metadata_path.exists():
            return None

        try:
            with open(metadata_path, encoding="utf-8-sig") as f:
                data = yaml.safe_load(f)
        except METADATA_READ_ERRORS:
            return None

        # #8152: a document that is not a mapping, or a ``spec_kitty`` value that is not one,
        # is as unreadable as invalid YAML; read either as no metadata rather than crash.
        if not data or not isinstance(data, dict):
            return None

        spec_kitty = data.get("spec_kitty", {})
        if not isinstance(spec_kitty, dict):
            return None
        initialized_at_str = spec_kitty.get("initialized_at")
        try:
            initialized_at = parse_iso(initialized_at_str) if initialized_at_str else now_utc()
        except ValueError:
            initialized_at = now_utc()

        last_upgraded_str = spec_kitty.get("last_upgraded_at")
        try:
            last_upgraded_at = parse_iso(last_upgraded_str) if last_upgraded_str else None
        except ValueError:
            last_upgraded_at = None

        raw_schema_version = spec_kitty.get("schema_version")
        schema_version: int | None
        try:
            schema_version = int(raw_schema_version) if raw_schema_version is not None else None
        except (TypeError, ValueError):
            # Malformed schema_version on disk is treated as absent rather
            # than raising, consistent with the other defensive parses above.
            schema_version = None

        return cls(
            version=spec_kitty.get("version", "unknown"),
            initialized_at=initialized_at,
            last_upgraded_at=last_upgraded_at,
            schema_version=schema_version,
        )

    def save(self, kittify_dir: Path) -> bool:
        """Save metadata to .kittify/metadata.yaml.

        Performs a masked compare-before-write (issue #1871): if the only
        difference between the rendered content and the file already on disk
        is the volatile ``last_upgraded_at`` timestamp, the write is skipped.
        This stops a run that changed nothing from churning the file/mtime or
        advancing ``last_upgraded_at``, for every ``save()`` caller.

        The write is **merge-preserving** (#5229): the file on disk is the base and
        only the keys this model owns are overwritten -- ``spec_kitty.version``,
        ``initialized_at``, ``last_upgraded_at`` and (when not ``None``)
        ``schema_version``. The Python and platform details an earlier release recorded
        under ``environment`` are removed (#7907). Every other key --
        ``project_uuid``, ``schema_capabilities``, a ``migrations:`` block an earlier
        release wrote, operator keys at any level -- is kept in place, so a save
        can no longer erase what another writer stamped. An unreadable or non-mapping file falls back to the model alone; a file that is not valid
        YAML is refused with ``ValueError`` (nothing is written).

        ``schema_version`` round-trips through this method like any other
        field (#3334): when ``self.schema_version`` is not ``None`` it is
        written into the ``spec_kitty`` block, so a caller that loads
        metadata, mutates something unrelated, and saves again can no longer silently strip the stamp
        and wedge the project into ``LEGACY`` classification. ``None`` (a
        genuinely unmigrated pre-3.x project) writes no key and leaves whatever
        the disk already has.

        Args:
            kittify_dir: Path to the .kittify directory

        Returns:
            ``True`` if the file was written; ``False`` if the write was
            skipped because nothing material changed.
        """
        metadata_path = kittify_dir / "metadata.yaml"

        existing_text: str | None = None
        if metadata_path.exists():
            try:
                existing_text = metadata_path.read_text(encoding="utf-8-sig")
            except OSError:
                existing_text = None

        merged = _without_machine_details(_merge_onto_disk(_parse_mapping_text(existing_text, metadata_path), self._model_owned_mapping()))
        buf = io.StringIO()
        buf.write(_METADATA_HEADER)
        yaml.dump(merged, buf, default_flow_style=False, sort_keys=False)
        new_content = buf.getvalue()

        if existing_text is not None and _mask_volatile_metadata(existing_text) == _mask_volatile_metadata(new_content):
            return False

        atomic_write(metadata_path, new_content, mkdir=True)
        return True

    def _model_owned_mapping(self) -> dict[str, Any]:
        """The part of ``metadata.yaml`` this model is the authority for.

        ``schema_version`` is present only when the model has one: ``None`` means
        "no opinion", so a merge neither forges nor erases the key.
        """
        spec_kitty_block: dict[str, Any] = {
            "version": self.version,
            "initialized_at": self.initialized_at.isoformat(),
            "last_upgraded_at": (self.last_upgraded_at.isoformat() if self.last_upgraded_at else None),
        }
        if self.schema_version is not None:
            spec_kitty_block["schema_version"] = self.schema_version
        return {"spec_kitty": spec_kitty_block}


#: What earlier releases recorded under ``environment`` about the computer ``init`` ran on, committed
#: for everybody. Nothing read it (#7907).
_MACHINE_DETAILS = ("python_version", "platform", "platform_version")


def records_machine_details(kittify_dir: Path) -> bool:
    """Whether ``metadata.yaml`` still holds details of one person's computer; a save, or :func:`drop_machine_details`, removes them."""
    try:
        data = yaml.safe_load((kittify_dir / "metadata.yaml").read_text(encoding="utf-8-sig"))
    except METADATA_READ_ERRORS:
        return False
    return isinstance(data, dict) and _without_machine_details(data) != data


def drop_machine_details(kittify_dir: Path, *, write: bool = True) -> bool:
    """Take the machine details out of ``metadata.yaml`` and leave every other byte of it; whether that is possible.

    False, and nothing changed, where they are not written the way Spec Kitty wrote them.
    With *write* false the answer is the same and nothing is written.
    """
    path = kittify_dir / "metadata.yaml"
    with open(path, encoding="utf-8", newline="") as handle:
        text = handle.read()
    rest = cut_section_keys(text, "environment", _MACHINE_DETAILS).text
    if rest is None:
        return False
    if write:
        atomic_write(path, rest)
    return True


def _without_machine_details(data: dict[str, Any]) -> dict[str, Any]:
    """*data* without the machine details, and without an ``environment`` block that held nothing else."""
    environment = data.get("environment")
    if not isinstance(environment, dict) or not any(key in environment for key in _MACHINE_DETAILS):
        return data
    rest = {key: value for key, value in environment.items() if key not in _MACHINE_DETAILS}
    return {key: rest if key == "environment" else value for key, value in data.items() if key != "environment" or rest}


_METADATA_HEADER = "# Spec Kitty Project Metadata\n# Auto-generated by spec-kitty init/upgrade\n# DO NOT EDIT MANUALLY\n\n"


def _parse_mapping_text(text: str | None, metadata_path: Path) -> dict[str, Any]:
    """Parse ``metadata.yaml`` text into a mapping; ``{}`` when absent or not a mapping.

    Raises:
        ValueError: the text is not valid YAML. Replacing it would erase what only the disk holds
            (``project_uuid``, ``schema_capabilities``, operator keys), so the save refuses.
    """
    if text is None:
        return {}
    try:
        data = yaml.safe_load(text)
    except METADATA_READ_ERRORS as exc:
        raise ValueError(f"metadata.yaml is not valid YAML, refusing to rewrite it: {metadata_path}") from exc
    return data if isinstance(data, dict) else {}


def _merge_onto_disk(existing: dict[str, Any], owned: dict[str, Any]) -> dict[str, Any]:
    """Overlay the model-owned keys ``owned`` onto the on-disk mapping ``existing``.

    Insertion order of ``existing`` is kept and new keys are appended at the end
    of their block, so a save that changes nothing renders byte-identically.
    A block that is not a mapping on disk is replaced by the model's.
    """
    merged = dict(existing)
    for key, owned_block in owned.items():
        disk_block = merged.get(key)
        block = dict(disk_block) if isinstance(disk_block, dict) else {}
        block.update(owned_block)
        merged[key] = block
    return merged
