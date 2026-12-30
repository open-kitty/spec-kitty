"""#5229 -- ``ProjectMetadata.save`` keeps the keys of ``.kittify/metadata.yaml`` it does not own.

Unit level (``tmp_path`` only, no subprocess). Each case names the mutant it kills.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from specify_cli.migration.schema_version import CURRENT_SCHEMA_CAPABILITIES, CURRENT_SCHEMA_VERSION
from specify_cli.core.project_metadata import ProjectMetadata

pytestmark = [pytest.mark.unit, pytest.mark.fast]

_UUID = "01HZZZZZZZZZZZZZZZZZZZZZZZ"


def _write(kdir: Path, data: dict[str, object]) -> Path:
    kdir.mkdir(parents=True, exist_ok=True)
    path = kdir / "metadata.yaml"
    path.write_text(yaml.dump(data, sort_keys=False), encoding="utf-8")
    return path


def _read(kdir: Path) -> dict[str, object]:
    data = yaml.safe_load((kdir / "metadata.yaml").read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _base_block(**extra: object) -> dict[str, object]:
    return {"version": "2.1.0", "initialized_at": "2026-01-01T00:00:00", **extra}


def _loaded(kdir: Path) -> ProjectMetadata:
    metadata = ProjectMetadata.load(kdir)
    assert metadata is not None
    return metadata


# --------------------------------------------------------------------------- save()


def test_save_keeps_keys_the_model_does_not_own(tmp_path: Path) -> None:
    """Kills: save() rebuilds the whole file from the fixed dict."""
    kdir = tmp_path / ".kittify"
    caps = {**CURRENT_SCHEMA_CAPABILITIES, "my_cap": False}
    _write(
        kdir,
        {
            "spec_kitty": _base_block(project_uuid=_UUID, custom_flag=True, schema_capabilities=caps),
            "operator_note": "keep-me",
            "environment": {"python_version": "3.12", "platform": "linux", "platform_version": "x", "editor": "vim"},
            "migrations": {"applied": [], "operator_extra": 1},
        },
    )
    metadata = _loaded(kdir)

    assert metadata.save(kdir) is True

    data = _read(kdir)
    block = data["spec_kitty"]
    assert isinstance(block, dict)
    assert data["operator_note"] == "keep-me"
    assert block["project_uuid"] == _UUID
    assert block["custom_flag"] is True
    assert block["schema_capabilities"] == caps
    assert data["environment"]["editor"] == "vim"  # type: ignore[index]
    assert data["migrations"]["operator_extra"] == 1  # type: ignore[index]
    # ``migrations`` is not a model-owned block: a list an earlier release wrote is kept as it was.
    assert [m["id"] for m in data["migrations"]["applied"]] == []  # type: ignore[index]


def test_save_with_stale_none_model_keeps_the_schema_version_on_disk(tmp_path: Path) -> None:
    """Kills: a merge that pops schema_version whenever the model says None (re-creates 'the upgrade erased the stamp')."""
    kdir = tmp_path / ".kittify"
    _write(kdir, {"spec_kitty": _base_block()})
    metadata = _loaded(kdir)
    assert metadata.schema_version is None
    _write(kdir, {"spec_kitty": _base_block(schema_version=CURRENT_SCHEMA_VERSION)})
    metadata.version = "9.9.9"

    metadata.save(kdir)

    assert _read(kdir)["spec_kitty"]["schema_version"] == CURRENT_SCHEMA_VERSION  # type: ignore[index]


def test_save_with_none_model_and_no_key_on_disk_writes_no_schema_version(tmp_path: Path) -> None:
    """Over-correction guard (green on the base too). Kills: a merge that forges a schema stamp."""
    kdir = tmp_path / ".kittify"
    _write(kdir, {"spec_kitty": _base_block(custom_flag=True)})
    metadata = _loaded(kdir)
    metadata.version = "9.9.9"

    metadata.save(kdir)

    assert "schema_version" not in _read(kdir)["spec_kitty"]  # type: ignore[operator]


def test_save_lets_the_model_win_for_the_fields_it_owns(tmp_path: Path) -> None:
    """Kills: a 'disk wins' merge."""
    kdir = tmp_path / ".kittify"
    record = {"id": "old_one", "applied_at": "2026-01-01T00:00:00+00:00", "result": "success", "notes": None}
    _write(
        kdir,
        {
            "spec_kitty": _base_block(),
            "migrations": {"applied": [record, {**record, "id": "gone_from_model"}]},
        },
    )
    metadata = _loaded(kdir)
    metadata.version = "new"
    metadata.platform = "plan9"

    metadata.save(kdir)

    data = _read(kdir)
    assert data["spec_kitty"]["version"] == "new"  # type: ignore[index]
    assert data["environment"]["platform"] == "plan9"  # type: ignore[index]
    # The model wins for the fields it OWNS (version, environment). ``migrations``
    # is not model-owned, so the on-disk block is preserved untouched.
    assert [m["id"] for m in data["migrations"]["applied"]] == ["old_one", "gone_from_model"]  # type: ignore[index]


@pytest.mark.parametrize("garbage", ["just a string\n", "- a\n- list\n", ""])
def test_save_over_an_unusable_existing_file_writes_the_model(tmp_path: Path, garbage: str) -> None:
    kdir = tmp_path / ".kittify"
    _write(kdir, {"spec_kitty": _base_block()})
    metadata = _loaded(kdir)
    (kdir / "metadata.yaml").write_text(garbage, encoding="utf-8")
    metadata.version = "9.9.9"

    assert metadata.save(kdir) is True

    assert _read(kdir)["spec_kitty"]["version"] == "9.9.9"  # type: ignore[index]


def test_save_refuses_to_replace_unparseable_yaml_and_leaves_it_untouched(tmp_path: Path) -> None:
    """Replacing a file that is not valid YAML would erase project_uuid and operator keys only the disk holds."""
    kdir = tmp_path / ".kittify"
    _write(kdir, {"spec_kitty": _base_block()})
    metadata = _loaded(kdir)
    broken = "project_uuid: keep-me\nkey: [unclosed\n"
    (kdir / "metadata.yaml").write_text(broken, encoding="utf-8")

    with pytest.raises(ValueError, match="refusing to rewrite"):
        metadata.save(kdir)

    assert (kdir / "metadata.yaml").read_text(encoding="utf-8") == broken


@pytest.mark.parametrize("bad_block", ["a string", ["a", "list"]])
def test_save_replaces_a_non_mapping_spec_kitty_block(tmp_path: Path, bad_block: object) -> None:
    kdir = tmp_path / ".kittify"
    _write(kdir, {"spec_kitty": _base_block(), "operator_note": "keep-me"})
    metadata = _loaded(kdir)
    _write(kdir, {"spec_kitty": bad_block, "operator_note": "keep-me", "migrations": "nope"})
    metadata.version = "9.9.9"

    metadata.save(kdir)

    data = _read(kdir)
    assert data["spec_kitty"]["version"] == "9.9.9"  # type: ignore[index]
    assert data["operator_note"] == "keep-me"
    # ``migrations`` is not model-owned (WP04 cutover, C-001); the non-mapping
    # on-disk value is preserved as-is rather than replaced by the model.
    assert data["migrations"] == "nope"


def test_save_skips_a_timestamp_only_change(tmp_path: Path) -> None:
    """Over-correction guard (green on the base too). Kills: a merge that always rewrites (#1871 churn)."""
    kdir = tmp_path / ".kittify"
    _write(kdir, {"spec_kitty": _base_block(custom_flag=True), "operator_note": "keep-me"})
    metadata = _loaded(kdir)
    metadata.version = "3.0.0"
    metadata.last_upgraded_at = schema_clock("2026-02-01T00:00:00+00:00")
    assert metadata.save(kdir) is True
    first = (kdir / "metadata.yaml").read_bytes()

    metadata.last_upgraded_at = schema_clock("2026-03-01T00:00:00+00:00")

    assert metadata.save(kdir) is False
    assert (kdir / "metadata.yaml").read_bytes() == first


def schema_clock(iso: str):  # noqa: ANN201 - tiny helper
    from kernel.clock import parse_iso

    return parse_iso(iso)


def test_save_is_byte_stable_across_two_identical_saves(tmp_path: Path) -> None:
    """Kills: a merge that reorders keys between saves (byte churn)."""
    kdir = tmp_path / ".kittify"
    _write(kdir, {"zeta": 1, "spec_kitty": _base_block(project_uuid=_UUID, aaa=2), "operator_note": "x"})
    metadata = _loaded(kdir)
    metadata.version = "3.0.0"
    metadata.save(kdir)
    first = (kdir / "metadata.yaml").read_bytes()

    assert metadata.save(kdir) is False
    assert (kdir / "metadata.yaml").read_bytes() == first
    assert list(_read(kdir))[:2] == ["zeta", "spec_kitty"]
