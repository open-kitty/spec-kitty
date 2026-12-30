"""``spec-kitty mission-type add``: explicit supply of Mission Type definitions (FR-004, FR-005).

A project receives a definition only when the operator names one: a mission-type
directory or a ``.tar.gz`` / ``.zip`` archive of them. Every definition is
validated before anything is placed in ``.kittify/mission-types/<id>/``; an id
already supplied is refused and left as it is; an archive member or a symlink that
could write or read outside the supply is refused (Planning refresh, class 5,
#7299 / #7584). Each refusal is paired with the same fixture minus the planted
problem, which is supplied (the positive control), and every refusal is checked
to leave no partial tree and no staging directory behind.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import stat
import tarfile
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from specify_cli import _get_app
from tests._support.mission_definition import PINNED_DEFINITIONS

pytestmark = [pytest.mark.fast]

_SUPPLIED = Path(".kittify") / "mission-types"
_UNSAFE = "MISSION_DEFINITION_SUPPLY_UNSAFE"


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "project"
    (root / ".kittify").mkdir(parents=True)
    monkeypatch.setenv("SPECIFY_REPO_ROOT", str(root))
    monkeypatch.chdir(root)
    return root


def _add(source: Path, *, as_json: bool = True) -> tuple[int, str]:
    args = ["mission-type", "add", str(source), *(["--json"] if as_json else [])]
    result = CliRunner().invoke(_get_app(), args, catch_exceptions=False)
    return result.exit_code, result.output


def _refusal_code(output: str) -> str:
    payload = json.loads(output[output.index("{") :])
    assert payload["ok"] is False, payload
    return str(payload["error"]["code"])


def _supplied_ids(project: Path) -> list[str]:
    root = project / _SUPPLIED
    return sorted(entry.name for entry in root.iterdir()) if root.is_dir() else []


def _no_staging_left(project: Path) -> bool:
    return not [entry for entry in (project / ".kittify").iterdir() if entry.name.startswith(".mission-type-supply-")]


def _relative_files(root: Path) -> dict[str, bytes]:
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in sorted(root.rglob("*")) if path.is_file()}


# -- archives -----------------------------------------------------------------

Plant = Callable[[tarfile.TarFile], None]
ZipPlant = Callable[[zipfile.ZipFile], None]


def _tar(path: Path, *types: str, plant: Plant | None = None) -> Path:
    with tarfile.open(path, "w:gz") as archive:
        for mission_type in types:
            archive.add(PINNED_DEFINITIONS / mission_type, arcname=mission_type)
        if plant is not None:
            plant(archive)
    return path


def _tar_entry(name: str, kind: bytes, *, linkname: str = "", data: bytes = b"") -> Plant:
    def plant(archive: tarfile.TarFile) -> None:
        info = tarfile.TarInfo(name)
        info.type = kind
        info.linkname = linkname
        info.size = len(data)
        archive.addfile(info, io.BytesIO(data) if data else None)

    return plant


def _zip(path: Path, *types: str, plant: ZipPlant | None = None) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for mission_type in types:
            source = PINNED_DEFINITIONS / mission_type
            for file in sorted(source.rglob("*")):
                if file.is_file():
                    archive.write(file, f"{mission_type}/{file.relative_to(source).as_posix()}")
        if plant is not None:
            plant(archive)
    return path


def _zip_entry(name: str, mode: int, data: bytes = b"x") -> ZipPlant:
    def plant(archive: zipfile.ZipFile) -> None:
        info = zipfile.ZipInfo(name)
        info.external_attr = mode << 16
        archive.writestr(info, data)

    return plant


# -- supply -------------------------------------------------------------------


def test_a_supplied_directory_is_copied_and_validated_into_the_project(project: Path) -> None:
    code, output = _add(PINNED_DEFINITIONS / "software-dev")

    assert code == 0, output
    payload = json.loads(output[output.index("{") :])
    assert payload["ok"] is True
    assert [row["id"] for row in payload["supplied"]] == ["software-dev"]
    placed = project / _SUPPLIED / "software-dev"
    assert _relative_files(placed) == _relative_files(PINNED_DEFINITIONS / "software-dev")
    assert _no_staging_left(project)


@pytest.mark.parametrize("build", [_tar, _zip], ids=["tar.gz", "zip"])
def test_an_archive_supplies_every_mission_type_directory_it_holds(project: Path, tmp_path: Path, build: Callable[..., Path]) -> None:
    archive = build(tmp_path / ("types.tar.gz" if build is _tar else "types.zip"), "software-dev", "research")

    code, output = _add(archive)

    assert code == 0, output
    assert _supplied_ids(project) == ["research", "software-dev"]
    assert _relative_files(project / _SUPPLIED / "research") == _relative_files(PINNED_DEFINITIONS / "research")


def test_human_output_names_what_was_supplied(project: Path) -> None:
    code, output = _add(PINNED_DEFINITIONS / "software-dev", as_json=False)

    assert code == 0, output
    assert "software-dev" in output
    assert ".kittify/mission-types/software-dev" in output


# -- FR-005: a duplicate never overwrites -------------------------------------


def test_a_second_supply_of_the_same_id_is_refused_and_leaves_the_first_intact(project: Path, tmp_path: Path) -> None:
    assert _add(PINNED_DEFINITIONS / "software-dev")[0] == 0  # the control: the first supply succeeds
    placed = project / _SUPPLIED / "software-dev"
    before = _relative_files(placed)
    changed = tmp_path / "software-dev"
    shutil.copytree(PINNED_DEFINITIONS / "software-dev", changed)
    (changed / "steps" / "specify.prompt.md").write_text("REPLACEMENT-SENTINEL\n", encoding="utf-8")

    code, output = _add(changed)

    assert code == 1
    assert _refusal_code(output) == "MISSION_DEFINITION_DUPLICATE"
    assert _relative_files(placed) == before
    assert _no_staging_left(project)


def test_one_request_supplying_an_id_twice_is_refused(project: Path, tmp_path: Path) -> None:
    """``init`` takes several ``--mission-type`` sources in one request; two naming one id refuse together."""
    from runtime.next.mission_definition import MissionDefinitionDuplicateError, supply_definitions

    archive = _tar(tmp_path / "twice.tar.gz", "software-dev")
    with pytest.raises(MissionDefinitionDuplicateError, match="supplied twice"):
        supply_definitions(project, [archive, PINNED_DEFINITIONS / "software-dev"])
    assert _supplied_ids(project) == []
    assert supply_definitions(project, [archive])  # the control: either source alone is supplied


# -- id must equal its directory (NFR-003) -------------------------------------


@pytest.mark.parametrize("as_json", [True, False], ids=["json", "human"])
def test_a_definition_whose_id_differs_from_its_directory_is_refused_with_a_stable_code(project: Path, tmp_path: Path, as_json: bool) -> None:
    misnamed = tmp_path / "my-copy"
    shutil.copytree(PINNED_DEFINITIONS / "software-dev", misnamed)

    code, output = _add(misnamed, as_json=as_json)

    assert code == 1
    if as_json:
        assert _refusal_code(output) == "MISSION_DEFINITION_ID_MISMATCH"
    else:
        assert "MISSION_DEFINITION_ID_MISMATCH" in output
    assert _supplied_ids(project) == []
    renamed = misnamed.rename(tmp_path / "software-dev")
    assert _add(renamed)[0] == 0  # the control: the same definition in a directory named by its id


@pytest.mark.parametrize("as_json", [True, False], ids=["json", "human"])
def test_an_unexecuted_field_is_refused_with_its_stable_code(project: Path, tmp_path: Path, as_json: bool) -> None:
    """FR-013 / NFR-003: the closed-world refusal reaches both outputs with its code and the field's name."""
    import yaml

    carrying = tmp_path / "software-dev"
    shutil.copytree(PINNED_DEFINITIONS / "software-dev", carrying)
    path = carrying / "software-dev.mission-type.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data["work_package_lifecycle"] = {"moves": []}
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    code, output = _add(carrying, as_json=as_json)

    assert code == 1
    if as_json:
        assert _refusal_code(output) == "MISSION_DEFINITION_UNSUPPORTED_FIELD"
    else:
        assert "MISSION_DEFINITION_UNSUPPORTED_FIELD" in output
    assert "work_package_lifecycle" in output
    assert _supplied_ids(project) == []
    assert _add(PINNED_DEFINITIONS / "software-dev")[0] == 0  # the control: the same definition without the field


def test_a_duplicate_is_refused_with_its_stable_code_in_human_output(project: Path) -> None:
    assert _add(PINNED_DEFINITIONS / "software-dev", as_json=False)[0] == 0  # the control: the first supply succeeds

    code, output = _add(PINNED_DEFINITIONS / "software-dev", as_json=False)

    assert code == 1
    assert "MISSION_DEFINITION_DUPLICATE" in output


def test_a_missing_source_is_refused_as_not_found(project: Path, tmp_path: Path) -> None:
    code, output = _add(tmp_path / "nowhere")

    assert code == 1
    assert _refusal_code(output) == "MISSION_DEFINITION_NOT_FOUND"


def test_an_archive_with_one_invalid_definition_places_none(project: Path, tmp_path: Path) -> None:
    broken = _tar_entry("research/research.mission-type.yaml", tarfile.REGTYPE, data=b"schema_version: '1.0'\nid: research\n")
    code, output = _add(_tar(tmp_path / "mixed.tar.gz", "software-dev", plant=broken))

    assert code == 1
    assert _refusal_code(output) == "MISSION_DEFINITION_MALFORMED"
    assert _supplied_ids(project) == []  # software-dev was valid, and still nothing is placed
    assert _no_staging_left(project)


# -- class 5: unsafe archive members and escaping symlinks --------------------

#: Staging sits at ``<project>/.kittify/.mission-type-supply-*/<n>/``: the five ``..`` after
#: ``software-dev/`` climb to the directory holding the project, ``tmp_path``. An unguarded
#: extraction would write ``tmp_path / "planted-escape"``, outside staging and the project.
_ESCAPE = "software-dev/" + "../" * 5 + "planted-escape"

#: Each plant is built against the test's own ``tmp_path``, so the absolute-path member names a
#: location only that test owns: an unguarded extraction would write ``tmp_path / "planted-absolute"``.
_TAR_PLANTS: dict[str, Callable[[Path], Plant]] = {
    "absolute path": lambda root: _tar_entry((root / "planted-absolute").as_posix(), tarfile.REGTYPE, data=b"x"),
    "parent traversal": lambda _root: _tar_entry(_ESCAPE, tarfile.REGTYPE, data=b"x"),
    "symlink": lambda _root: _tar_entry("software-dev/link", tarfile.SYMTYPE, linkname="/etc/passwd"),
    "hard link": lambda _root: _tar_entry("software-dev/hard", tarfile.LNKTYPE, linkname="software-dev/README.md"),
    "character device": lambda _root: _tar_entry("software-dev/dev", tarfile.CHRTYPE),
    "block device": lambda _root: _tar_entry("software-dev/blk", tarfile.BLKTYPE),
    "FIFO": lambda _root: _tar_entry("software-dev/fifo", tarfile.FIFOTYPE),
}


@pytest.mark.parametrize("plant", list(_TAR_PLANTS), ids=list(_TAR_PLANTS))
def test_an_unsafe_tar_member_is_refused_and_nothing_is_placed(project: Path, tmp_path: Path, plant: str) -> None:
    code, output = _add(_tar(tmp_path / "planted.tar.gz", "software-dev", plant=_TAR_PLANTS[plant](tmp_path)))

    assert not (tmp_path / "planted-escape").exists()  # checked first: nothing was written outside the project
    assert not (tmp_path / "planted-absolute").exists()
    assert code == 1, output
    assert _refusal_code(output) == _UNSAFE
    assert _supplied_ids(project) == []
    assert _no_staging_left(project)
    assert _add(_tar(tmp_path / "clean.tar.gz", "software-dev"))[0] == 0  # the control: the same archive, unplanted


_ZIP_PLANTS: dict[str, Callable[[Path], ZipPlant]] = {
    "absolute path": lambda root: _zip_entry((root / "planted-absolute").as_posix(), stat.S_IFREG | 0o644),
    "parent traversal": lambda _root: _zip_entry(_ESCAPE, stat.S_IFREG | 0o644),
    "windows drive": lambda _root: _zip_entry("C:\\planted", stat.S_IFREG | 0o644),
    "symlink": lambda _root: _zip_entry("software-dev/link", stat.S_IFLNK | 0o777, b"/etc/passwd"),
    "character device": lambda _root: _zip_entry("software-dev/dev", stat.S_IFCHR | 0o644),
    "FIFO": lambda _root: _zip_entry("software-dev/fifo", stat.S_IFIFO | 0o644),
}


@pytest.mark.parametrize("plant", list(_ZIP_PLANTS), ids=list(_ZIP_PLANTS))
def test_an_unsafe_zip_member_is_refused_and_nothing_is_placed(project: Path, tmp_path: Path, plant: str) -> None:
    code, output = _add(_zip(tmp_path / "planted.zip", "software-dev", plant=_ZIP_PLANTS[plant](tmp_path)))

    assert not (tmp_path / "planted-escape").exists()  # checked first: nothing was written outside the project
    assert not (tmp_path / "planted-absolute").exists()
    assert code == 1, output
    assert _refusal_code(output) == _UNSAFE
    assert _supplied_ids(project) == []
    assert _no_staging_left(project)
    assert _add(_zip(tmp_path / "clean.zip", "software-dev"))[0] == 0  # the control: the same archive, unplanted


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
def test_a_symlink_leaving_a_supplied_directory_is_refused(project: Path, tmp_path: Path) -> None:
    secret = tmp_path / "outside.txt"
    secret.write_text("OUTSIDE-SENTINEL\n", encoding="utf-8")
    supplied = tmp_path / "software-dev"
    shutil.copytree(PINNED_DEFINITIONS / "software-dev", supplied)
    (supplied / "templates" / "leak.md").symlink_to(secret)

    code, output = _add(supplied)

    assert code == 1
    assert _refusal_code(output) == _UNSAFE
    assert _supplied_ids(project) == []
    assert _no_staging_left(project)

    (supplied / "templates" / "leak.md").unlink()
    (supplied / "templates" / "inside.md").symlink_to(supplied / "README.md")
    assert _add(supplied)[0] == 0  # the control: a symlink that stays inside is copied as a plain file
    placed = project / _SUPPLIED / "software-dev" / "templates" / "inside.md"
    assert not placed.is_symlink()
    assert placed.read_bytes() == (PINNED_DEFINITIONS / "software-dev" / "README.md").read_bytes()


@pytest.mark.skipif(os.name == "nt", reason="symlinks need privileges on Windows")
@pytest.mark.parametrize("linked", [".kittify/mission-types", ".kittify"])
def test_a_symlinked_destination_is_refused_and_nothing_is_written_outside_the_project(project: Path, tmp_path: Path, linked: str) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    link = project / linked
    if link.exists():
        link.rmdir()  # the fixture's empty .kittify
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(outside, target_is_directory=True)

    code, output = _add(PINNED_DEFINITIONS / "software-dev")

    assert list(outside.iterdir()) == []  # neither the definition nor a staging directory went outside
    assert code == 1, output
    assert _refusal_code(output) == _UNSAFE
    link.unlink()
    assert _add(PINNED_DEFINITIONS / "software-dev")[0] == 0  # the control: a real directory receives the supply


# -- refusals name the supply, never the staging copy ---------------------------


def _refusal_message(output: str) -> str:
    return str(json.loads(output[output.index("{") :])["error"]["message"])


def test_a_supplied_directory_without_a_definition_is_refused_naming_the_directory(project: Path, tmp_path: Path) -> None:
    empty = tmp_path / "software-dev"
    empty.mkdir()
    (empty / "README.md").write_text("no definition here\n", encoding="utf-8")

    code, output = _add(empty)

    assert code == 1
    assert _refusal_code(output) == "MISSION_DEFINITION_NOT_FOUND"
    message = _refusal_message(output)
    assert message.startswith(f"{empty} holds no "), message
    assert ".mission-type-supply-" not in message


def test_a_definition_problem_in_an_archive_names_the_archive_and_its_directory(project: Path, tmp_path: Path) -> None:
    readme_only = _tar_entry("research/README.md", tarfile.REGTYPE, data=b"no definition here\n")
    archive = _tar(tmp_path / "mixed.tar.gz", "software-dev", plant=readme_only)

    code, output = _add(archive)

    assert code == 1
    message = _refusal_message(output)
    assert message.startswith(f"{archive}: research/ holds no "), message
    assert ".mission-type-supply-" not in message


def test_a_duplicate_archive_member_is_refused_naming_the_member_in_the_archive(project: Path, tmp_path: Path) -> None:
    twice = _tar_entry("software-dev/README.md", tarfile.REGTYPE, data=b"second copy\n")
    archive = _tar(tmp_path / "twice.tar.gz", "software-dev", plant=twice)

    code, output = _add(archive)

    assert code == 1
    assert _refusal_code(output) == "MISSION_DEFINITION_MALFORMED"
    message = _refusal_message(output)
    assert message.startswith(f"{archive}: member 'software-dev/README.md' appears twice"), message
    assert ".mission-type-supply-" not in message
    assert _supplied_ids(project) == []


# -- supply from a pack root (plan D9, FR-001) ---------------------------------

_LIFECYCLE_PACKS = Path(__file__).resolve().parents[3] / "next" / "fixtures" / "lifecycles"
_FOUNDATION = _LIFECYCLE_PACKS / "foundation"


def _add_from_pack(pack: Path, mission_type: str) -> tuple[int, str]:
    args = ["mission-type", "add", str(pack), "--mission-type", mission_type, "--json"]
    result = CliRunner().invoke(_get_app(), args, catch_exceptions=False)
    return result.exit_code, result.output


@pytest.mark.parametrize("mission_type", ["software-dev", "renamed-dev"])
def test_a_type_is_supplied_from_its_pack_with_the_lifecycle_and_guards_it_references(project: Path, mission_type: str) -> None:
    """Open Packs foundation 4.1.0 keeps the lifecycle beside missions/: the supplied copy carries it."""
    from runtime.next.mission_definition import supplied_definition

    code, output = _add_from_pack(_FOUNDATION, mission_type)

    assert code == 0, output
    placed = project / _SUPPLIED / mission_type
    assert sorted(path.relative_to(placed).as_posix() for path in placed.glob("[lg]*/*")) == [
        "guards/dependency-ready.guard.yaml",
        "guards/implementation-ready.guard.yaml",
        "guards/review-approved.guard.yaml",
        "guards/review-ref.guard.yaml",
        "guards/spec-kitty-pre-review.guard.yaml",
        "lifecycles/work-package.lifecycle.yaml",
    ]
    definition = supplied_definition(project, mission_type)
    assert definition is not None and definition.lifecycle is not None and definition.lifecycle.id == "work-package"


def test_the_type_directory_alone_is_refused_naming_the_pack_root_supply(project: Path) -> None:
    """Before the pack-root supply, missions/software-dev/ of foundation 4.1.0 could not be added at all."""
    code, output = _add(_FOUNDATION / "missions" / "software-dev")

    assert code == 1
    assert _refusal_code(output) == "LIFECYCLE_REFERENCE_UNRESOLVED"
    assert "--mission-type" in _refusal_message(output)
    assert _supplied_ids(project) == []
    assert _no_staging_left(project)


def test_a_type_the_pack_does_not_hold_is_not_found(project: Path) -> None:
    code, output = _add_from_pack(_FOUNDATION, "research")

    assert code == 1
    assert _refusal_code(output) == "MISSION_DEFINITION_NOT_FOUND"
    assert _supplied_ids(project) == []


def test_a_lifecycle_with_states_of_its_own_is_supplied(project: Path, tmp_path: Path) -> None:
    """#8712: no state of the Crossroads research-inquiry lifecycle is one of the foundation's; its guards' assets are not carried, so they are left out."""
    pack = tmp_path / "pack"
    shutil.copytree(_LIFECYCLE_PACKS / "research-inquiry", pack)
    (lifecycle,) = (pack / "lifecycles").glob("*.yaml")
    data = yaml.safe_load(lifecycle.read_text(encoding="utf-8"))
    for transition in data["transitions"]:
        transition.pop("guard", None)
    lifecycle.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")

    code, output = _add_from_pack(pack, "architectural-research")

    assert code == 0, output
    from runtime.next.mission_definition import supplied_definition

    definition = supplied_definition(project, "architectural-research")
    assert definition is not None and definition.lifecycle is not None and definition.lifecycle.initial == "proposed"


def test_a_type_directory_carrying_a_different_lifecycle_from_its_pack_is_refused(project: Path, tmp_path: Path) -> None:
    pack = tmp_path / "pack"
    shutil.copytree(_FOUNDATION, pack)
    own = pack / "missions" / "software-dev" / "lifecycles"
    own.mkdir()
    (own / "work-package.lifecycle.yaml").write_text("schema_version: '1.0'\nid: work-package\n", encoding="utf-8")

    code, output = _add_from_pack(pack, "software-dev")

    assert code == 1
    assert _refusal_code(output) == "MISSION_DEFINITION_MALFORMED"
    assert "differs from the pack's" in _refusal_message(output)
    assert _supplied_ids(project) == []
