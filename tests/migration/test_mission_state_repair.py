"""Tests for deterministic mission-state repair."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, cast

import pytest

from specify_cli.status import ULID_PATTERN
from specify_cli.migration.mission_state import (
    repair_repo,
)

pytestmark = [pytest.mark.integration, pytest.mark.git_repo]


def _write_json(path: Path, data: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _read_json(path: Path) -> dict[str, object]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return cast(dict[str, object], data)


def _init_git_repo(repo: Path) -> None:
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "repair-test@spec-kitty.test"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "repair test"], cwd=repo, check=True)
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "baseline"], cwd=repo, check=True)


def test_repair_canonicalizes_historical_meta_and_leaves_the_stored_status_log_alone(tmp_path: Path) -> None:
    repo = tmp_path
    mission = _historical_mission(repo)
    stored_log = (mission / "status.events.jsonl").read_bytes()

    report = repair_repo(repo)

    report_dict = cast(dict[str, Any], report.to_dict())
    assert report_dict["summary"]["missions_updated"] == 1
    assert report.missions[0].status == "updated"
    meta = _read_json(mission / "meta.json")
    assert ULID_PATTERN.match(str(meta["mission_id"]))
    # #5471: a legacy create-time ``feature_number`` (or slug prefix) is not landing evidence, so no
    # ``mission_number`` is invented; the number is assigned at consolidation.
    assert meta["mission_number"] is None
    assert meta["mission_slug"] == "042-historical-shape"
    assert meta["mission_type"] == "software-dev"
    assert "feature_slug" not in meta
    assert "feature_number" not in meta
    assert "mission" not in meta

    # A stored status log is an earlier release's archive: no repair rewrites it or writes a snapshot beside it.
    assert (mission / "status.events.jsonl").read_bytes() == stored_log
    assert not (mission / "status.json").exists()


def test_deterministic_repair_ids_follow_the_missions_own_material(tmp_path: Path) -> None:
    minted = []
    for name, created_at in (("repo-a", "2026-01-01T00:00:00+00:00"), ("repo-b", "2026-01-02T00:00:00+00:00")):
        mission = tmp_path / name / "kitty-specs" / "001-historical"
        meta: dict[str, object] = {"feature_slug": "001-historical", "friendly_name": "Historical", "mission": "software-dev", "target_branch": "main"}
        _write_json(mission / "meta.json", {**meta, "created_at": created_at})
        repair_repo(tmp_path / name)
        minted.append(_read_json(mission / "meta.json")["mission_id"])

    assert minted[0] != minted[1]


def test_repair_refuses_when_common_git_lock_is_held(tmp_path: Path) -> None:
    """A second repair attempt is refused while the canonical lock is genuinely held.

    #4811 (T017): the lock now routes through ``kernel.locks.machine_file_lock``,
    which is advisory truncate-and-reuse rather than exclusive-create. A bare
    lock-path *file* with no live OS-level lock behind it (the pre-#4811
    shape this test used to plant) is no longer "held" -- that is exactly the
    stale-lock footgun advisory reuse fixes (an orphaned file from a crashed
    holder no longer blocks every future repair forever). Real contention --
    a genuine concurrent holder with the OS lock actively held -- is still
    refused immediately via a single non-blocking attempt, which is what this
    test now proves by holding the lock for real before invoking
    ``repair_repo``.
    """
    from kernel.locks import machine_file_lock

    repo = tmp_path
    mission = repo / "kitty-specs" / "001-modern"
    mission.mkdir(parents=True)
    _write_json(
        mission / "meta.json",
        {
            "created_at": "2026-01-01T00:00:00+00:00",
            "friendly_name": "Modern",
            "mission_id": "01KQHRB8GCFJAX7HM4ZY52AQGR",
            "mission_number": 1,
            "mission_slug": "001-modern",
            "mission_type": "software-dev",
            "slug": "001-modern",
            "target_branch": "main",
        },
    )
    _init_git_repo(repo)
    lock_path = repo / ".git" / "spec-kitty-mission-state.lock"
    holder = machine_file_lock(lock_path, blocking=False)
    holder.__enter__()
    try:
        with pytest.raises(Exception, match="Another mission-state repair appears to be running"):
            repair_repo(repo)
    finally:
        holder.__exit__(None, None, None)


def test_repair_checks_dirty_relevant_paths_in_linked_worktrees(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    mission = repo / "kitty-specs" / "001-modern"
    mission.mkdir(parents=True)
    _write_json(
        mission / "meta.json",
        {
            "created_at": "2026-01-01T00:00:00+00:00",
            "friendly_name": "Modern",
            "mission_id": "01KQHRB8GCFJAX7HM4ZY52AQGR",
            "mission_number": 1,
            "mission_slug": "001-modern",
            "mission_type": "software-dev",
            "slug": "001-modern",
            "target_branch": "main",
        },
    )
    _init_git_repo(repo)
    linked = tmp_path / "linked"
    subprocess.run(["git", "worktree", "add", "-q", "-b", "linked-branch", str(linked)], cwd=repo, check=True)
    (linked / "kitty-specs" / "001-modern" / "meta.json").write_text(
        json.dumps({"mission_slug": "dirty"}, indent=2) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(Exception, match="dirty relevant paths"):
        repair_repo(repo)

    report = repair_repo(repo, allow_dirty=True)
    assert report.missions[0].status == "unchanged"


# ---------------------------------------------------------------------------
# Mission 8 (#930) — secret scrubber for repair manifest command_args
# ---------------------------------------------------------------------------


class TestScrubSecretArgs:
    """``_scrub_secret_args`` must redact every documented secret shape so
    the manifest ``command_args`` field never leaks credentials."""

    def _scrub(self, *argv: str) -> list[str]:
        from specify_cli.migration.mission_state import _scrub_secret_args

        return _scrub_secret_args(list(argv))

    def test_benign_argv_passes_through_unchanged(self) -> None:
        argv = ["doctor", "mission-state", "--fix", "--json"]
        assert self._scrub(*argv) == argv

    def test_secret_flag_value_is_redacted_pair_form(self) -> None:
        assert self._scrub("doctor", "--token", "abc123") == [
            "doctor",
            "--token",
            "<redacted>",
        ]

    def test_secret_flag_value_is_redacted_equals_form(self) -> None:
        assert self._scrub("doctor", "--token=abc123") == [
            "doctor",
            "--token=<redacted>",
        ]

    def test_api_key_flag_redacted(self) -> None:
        assert self._scrub("--api-key", "sk-real-value") == [
            "--api-key",
            "<redacted>",
        ]

    def test_auth_password_secret_flags_redacted(self) -> None:
        out = self._scrub("--auth", "u:p", "--password", "hunter2", "--secret=top")
        assert out == ["--auth", "<redacted>", "--password", "<redacted>", "--secret=<redacted>"]

    def test_authorization_header_redacted(self) -> None:
        argv = ["curl", "-H", "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abc.def"]
        out = self._scrub(*argv)
        assert "<redacted>" in out
        # The header itself is redacted as a standalone item
        assert "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abc.def" not in out

    def test_github_token_redacted(self) -> None:
        token = "ghp_" + "A" * 40
        assert self._scrub("--repo", token) == ["--repo", "<redacted>"]

    def test_slack_token_redacted(self) -> None:
        token = "xoxb-1234-5678-abcdef0123456789"
        assert self._scrub(token) == ["<redacted>"]

    def test_jwt_shape_redacted(self) -> None:
        jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c"
        assert self._scrub(jwt) == ["<redacted>"]

    def test_bare_bearer_redacted(self) -> None:
        out = self._scrub("Bearer abcdefghijklmnopqrstuvwxyz")
        assert out == ["<redacted>"]

    def test_pure_function(self) -> None:
        """Same input list yields equal output every call (no hidden state)."""
        argv = ["--token", "abc123", "ghp_" + "B" * 40]
        a = self._scrub(*argv)
        b = self._scrub(*argv)
        assert a == b

    # ---------------------------------------------------------------------
    # PR #1031 follow-up: broadened flag set + env-var-style argv items.
    # Each test below covers a real-world pattern that the original WP02
    # helper missed.
    # ---------------------------------------------------------------------

    def test_access_token_flag_pair_form_redacted(self) -> None:
        assert self._scrub("--access-token", "sk-abc123") == [
            "--access-token",
            "<redacted>",
        ]

    def test_refresh_token_flag_equals_form_redacted(self) -> None:
        assert self._scrub("--refresh-token=xyz") == ["--refresh-token=<redacted>"]

    def test_id_token_flag_redacted(self) -> None:
        assert self._scrub("--id-token", "oidc-jwt-value") == [
            "--id-token",
            "<redacted>",
        ]

    def test_client_secret_flag_redacted(self) -> None:
        assert self._scrub("--client-secret", "shh") == [
            "--client-secret",
            "<redacted>",
        ]

    def test_client_id_flag_passes_through(self) -> None:
        """``--client-id`` is a public OAuth identifier, not a secret."""
        assert self._scrub("--client-id", "public-client-123") == [
            "--client-id",
            "public-client-123",
        ]

    def test_private_key_flag_redacted(self) -> None:
        assert self._scrub("--private-key", "-----BEGIN----") == [
            "--private-key",
            "<redacted>",
        ]

    def test_ssh_key_flag_redacted(self) -> None:
        assert self._scrub("--ssh-key=/path/to/id_rsa") == ["--ssh-key=<redacted>"]

    def test_aws_secret_access_key_flag_redacted(self) -> None:
        assert self._scrub("--aws-secret-access-key", "AKIA...") == [
            "--aws-secret-access-key",
            "<redacted>",
        ]

    def test_gh_token_flag_redacted(self) -> None:
        assert self._scrub("--gh-token", "ghp_xyz") == ["--gh-token", "<redacted>"]

    def test_flag_match_is_case_insensitive_pair_form(self) -> None:
        """Mixed-case secret flags must also be redacted; casing preserved."""
        assert self._scrub("--Access-Token", "sk-abc123") == [
            "--Access-Token",
            "<redacted>",
        ]

    def test_flag_match_is_case_insensitive_equals_form(self) -> None:
        assert self._scrub("--TOKEN=abc") == ["--TOKEN=<redacted>"]

    def test_env_var_style_token_redacted(self) -> None:
        assert self._scrub("SPEC_KITTY_TOKEN=foo") == ["SPEC_KITTY_TOKEN=<redacted>"]

    def test_env_var_style_github_token_redacted(self) -> None:
        assert self._scrub("GITHUB_TOKEN=bar") == ["GITHUB_TOKEN=<redacted>"]

    def test_env_var_style_api_key_redacted(self) -> None:
        assert self._scrub("OPENAI_API_KEY=sk-live-zzz") == [
            "OPENAI_API_KEY=<redacted>",
        ]

    def test_env_var_style_secret_redacted(self) -> None:
        assert self._scrub("DJANGO_SECRET=shh") == ["DJANGO_SECRET=<redacted>"]

    def test_env_var_style_password_redacted(self) -> None:
        assert self._scrub("DB_PASSWORD=hunter2") == ["DB_PASSWORD=<redacted>"]

    def test_env_var_style_passphrase_redacted(self) -> None:
        assert self._scrub("GPG_PASSPHRASE=open-sesame") == [
            "GPG_PASSPHRASE=<redacted>",
        ]

    def test_env_var_style_non_secret_passes_through(self) -> None:
        """Control case: env-style items that don't end in a sensitive
        suffix must NOT be redacted. ``GITHUB_USERNAME`` is public."""
        assert self._scrub("GITHUB_USERNAME=robert") == ["GITHUB_USERNAME=robert"]

    def test_combined_real_world_argv(self) -> None:
        """End-to-end check from the PR #1031 acceptance criterion."""
        out = self._scrub(
            "--access-token",
            "sk-abc123",
            "--refresh-token=xyz",
            "SPEC_KITTY_TOKEN=foo",
            "GITHUB_TOKEN=bar",
            "GITHUB_USERNAME=robert",
        )
        assert out == [
            "--access-token",
            "<redacted>",
            "--refresh-token=<redacted>",
            "SPEC_KITTY_TOKEN=<redacted>",
            "GITHUB_TOKEN=<redacted>",
            "GITHUB_USERNAME=robert",
        ]


# ---------------------------------------------------------------------------
# Mission 8 (#930) — expanded repair manifest fields
# ---------------------------------------------------------------------------


def _minimal_mission(repo: Path, slug: str = "999-mini") -> None:
    """Create a minimal mission directory the repair_repo will accept."""
    mission = repo / "kitty-specs" / slug
    mission.mkdir(parents=True, exist_ok=True)
    _write_json(
        mission / "meta.json",
        {
            "created_at": "2026-01-01T00:00:00+00:00",
            "friendly_name": "Mini",
            "mission_number": int(slug.split("-")[0]),
            "mission_slug": slug,
            "mission_type": "software-dev",
            "slug": slug,
            "target_branch": "main",
        },
    )
    (mission / "status.events.jsonl").write_text("", encoding="utf-8")


def test_manifest_includes_cli_version_command_args_generated_ids_policy(
    tmp_path: Path,
) -> None:
    """All four Mission-8 manifest fields must be present, typed correctly,
    and round-trip through to_json/JSON parse."""
    repo = tmp_path
    _minimal_mission(repo, "001-fields")
    _init_git_repo(repo)

    report = repair_repo(repo)

    # In-memory shape
    assert isinstance(report.cli_version, str)
    assert report.cli_version  # non-empty
    assert isinstance(report.command_args, list)
    assert all(isinstance(item, str) for item in report.command_args)
    assert isinstance(report.generated_ids, list)
    assert all(isinstance(item, str) for item in report.generated_ids)
    assert report.run_id in report.generated_ids
    assert isinstance(report.policy, dict)
    assert set(report.policy.keys()) == {"tracked", "optional", "ignored"}
    for key, value in report.policy.items():
        assert isinstance(value, list), f"policy[{key!r}] must be a list"
        assert value == sorted(value), f"policy[{key!r}] must be sorted"

    # On-disk manifest matches the in-memory report
    manifest_files = sorted((repo / ".kittify" / "mission-state-audit").glob("*.json"))
    assert manifest_files, "manifest file must be written to disk"
    persisted = _read_json(manifest_files[-1])

    assert persisted["cli_version"] == report.cli_version
    assert persisted["command_args"] == report.command_args
    assert persisted["generated_ids"] == report.generated_ids
    assert persisted["policy"] == report.policy

    # Pre-existing keys still present and shaped correctly
    for key in (
        "schema_version",
        "run_id",
        "repo_head",
        "target_missions",
        "manifest_path",
        "summary",
        "missions",
    ):
        assert key in persisted, f"pre-existing manifest key {key!r} missing"
    assert isinstance(persisted["summary"], dict)
    assert isinstance(persisted["missions"], list)


def test_manifest_command_args_are_scrubbed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Hostile sys.argv must never make it into the manifest verbatim."""
    repo = tmp_path
    _minimal_mission(repo, "002-scrub")
    _init_git_repo(repo)

    hostile = [
        "spec-kitty",
        "doctor",
        "mission-state",
        "--fix",
        "--token",
        "supersecret",
        "--api-key=sk-live-AAAAAAAAAAAAAAAA",
        "ghp_" + "C" * 40,
    ]
    monkeypatch.setattr("sys.argv", hostile)

    report = repair_repo(repo)

    # No raw secret should appear anywhere in command_args
    joined = "\n".join(report.command_args)
    assert "supersecret" not in joined
    assert "sk-live-AAAAAAAAAAAAAAAA" not in joined
    assert "ghp_CCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCC" not in joined
    # The scrubbed marker must be present in at least one slot
    assert any("<redacted>" in arg for arg in report.command_args)
    # The flag names themselves are preserved so reviewers know what was passed
    assert "--token" in report.command_args
    assert any(arg.startswith("--api-key") for arg in report.command_args)


def test_manifest_top_level_keys_remain_sorted(tmp_path: Path) -> None:
    """``to_json`` must emit top-level keys in sorted order."""
    repo = tmp_path
    _minimal_mission(repo, "003-sortkeys")
    _init_git_repo(repo)

    report = repair_repo(repo)
    rendered = report.to_json()
    parsed = json.loads(rendered)
    assert list(parsed.keys()) == sorted(parsed.keys())


# ---------------------------------------------------------------------------
# #4928 -- the audit trail is tracked
# ---------------------------------------------------------------------------


def _historical_mission(repo: Path) -> Path:
    """Seed a mission whose repair quarantines one row (writes manifest + quarantine)."""
    mission = repo / "kitty-specs" / "042-historical-shape"
    mission.mkdir(parents=True)
    _write_json(
        mission / "meta.json",
        {
            "created_at": "2026-01-01T00:00:00+00:00",
            "feature_number": "042",
            "feature_slug": "042-historical-shape",
            "friendly_name": "Historical Shape",
            "mission": "software-dev",
            "slug": "042-historical-shape",
            "target_branch": "main",
        },
    )
    status_row = {
        "actor": "Claude Code",
        "at": "2026-01-01T00:00:00+00:00",
        "event_id": "01KQHRB8GCFJAX7HM4ZY52AQGR",
        "execution_mode": "worktree",
        "feature_slug": "042-historical-shape",
        "force": False,
        "from_lane": "doing",
        "legacy_aggregate_id": "feature:042-historical-shape",
        "to_lane": "in_review",
        "work_package_id": "WP01",
    }
    duplicate_row = dict(status_row)
    (mission / "status.events.jsonl").write_text(
        "\n".join(json.dumps(row, sort_keys=True) for row in (status_row, duplicate_row)) + "\n",
        encoding="utf-8",
    )
    return mission


def _check_ignored(repo: Path, rel: str) -> bool:
    """True when git check-ignore reports ``rel`` as ignored."""
    result = subprocess.run(["git", "check-ignore", rel], cwd=repo, capture_output=True, text=True)
    return result.returncode == 0


def test_audit_trail_written_to_tracked_root_not_ignored(tmp_path: Path) -> None:
    """#4928: the manifest lands under a git check-ignore-clean root."""
    repo = tmp_path
    _historical_mission(repo)
    _init_git_repo(repo)

    repair_repo(repo)

    # Manifest under the tracked audit root, NOT the legacy gitignored path.
    manifests = sorted((repo / ".kittify" / "mission-state-audit").glob("*.json"))
    assert manifests, "manifest must be written under .kittify/mission-state-audit/"
    assert not (repo / ".kittify" / "migrations" / "mission-state").exists(), "no artifact may be written to the legacy gitignored path"

    # check-ignore: the manifest is trackable (NOT ignored).
    manifest_rel = manifests[-1].relative_to(repo).as_posix()
    assert not _check_ignored(repo, manifest_rel), f"{manifest_rel} must not be gitignored"


def test_second_fix_not_blocked_by_own_uncommitted_audit_trail(tmp_path: Path) -> None:
    """#4928/FR-009: a prior run's uncommitted (now tracked) audit trail must not
    make the next --fix refuse. Regression guard for the _assert_git_safe self-block
    that only becomes live once the audit root is tracked."""
    repo = tmp_path
    _historical_mission(repo)
    _init_git_repo(repo)

    # Run 1: canonicalizes the mission and writes the audit trail.
    repair_repo(repo)
    # Operator commits ONLY the mission changes, leaving the audit trail
    # uncommitted+tracked (the exact state that trips a self-block).
    subprocess.run(["git", "add", "kitty-specs"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "canonicalized mission"], cwd=repo, check=True)

    audit_status = subprocess.run(
        ["git", "status", "--porcelain", "--", ".kittify/mission-state-audit"],
        cwd=repo,
        capture_output=True,
        text=True,
    ).stdout
    assert audit_status.strip(), "precondition: audit trail is tracked-but-uncommitted"

    # Run 2 must NOT raise "dirty relevant paths" on the audit root — it is the
    # repair's own output, dropped from the safety-checked set.
    report = repair_repo(repo)
    assert report.missions[0].status == "unchanged"


# ---------------------------------------------------------------------------
# #5974 -- the repair holds the Mission write lock across its meta.json read-to-replace window
# ---------------------------------------------------------------------------

_HANG_GUARD_SECONDS = 30.0
_LEGACY_ROW = {
    "actor": "Claude Code",
    "at": "2026-01-01T00:00:00+00:00",
    "event_id": "01KQHRB8GCFJAX7HM4ZY52AQA1",
    "execution_mode": "worktree",
    "feature_slug": "999-mini",
    "force": False,
    "from_lane": "genesis",
    "to_lane": "planned",
    "work_package_id": "WP01",
}


def _seed_legacy_log(mission: Path, slug: str) -> None:
    """A stored log of an earlier release."""
    row = {**_LEGACY_ROW, "feature_slug": slug}
    (mission / "status.events.jsonl").write_text(json.dumps(row, sort_keys=True) + "\n", encoding="utf-8")


def _lock_is_free(repo: Path, key: str) -> bool:
    """Whether another thread acquires the Mission lock *key* at once (``timeout=0``, one attempt)."""
    import threading

    from specify_cli.status import FeatureStatusLockTimeoutError
    from specify_cli.status.locking import feature_status_lock

    outcome: list[bool] = []

    def _probe() -> None:
        try:
            with feature_status_lock(repo, key, timeout=0):
                outcome.append(True)
        except FeatureStatusLockTimeoutError:
            outcome.append(False)

    thread = threading.Thread(target=_probe)
    thread.start()
    thread.join(_HANG_GUARD_SECONDS)
    assert not thread.is_alive()
    return outcome == [True]


def _legacy_mission(repo: Path, slug: str = "999-mini") -> Path:
    _minimal_mission(repo, slug)
    mission = repo / "kitty-specs" / slug
    _seed_legacy_log(mission, slug)
    return mission


def _timeout_error() -> Exception:
    from specify_cli.status import FeatureStatusLockTimeoutError

    error: Exception = FeatureStatusLockTimeoutError("lock held (test)", timeout=0.0)
    return error


def test_repair_lock_timeout_is_a_per_mission_error_without_writes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """#5974 FR-006 (ratchet): a lock timeout is one Mission's error, writes nothing, and other Missions still run."""
    from contextlib import contextmanager

    from specify_cli.migration import mission_state

    blocked = _legacy_mission(tmp_path, "998-blocked")
    other = _legacy_mission(tmp_path, "999-other")
    _init_git_repo(tmp_path)
    before = {name: (blocked / name).read_bytes() for name in ("meta.json", "status.events.jsonl")}
    real_lock = mission_state.mission_write_lock

    @contextmanager
    def _lock(feature_dir: Path, **kwargs: Any) -> Any:
        if feature_dir.name == blocked.name:
            raise _timeout_error()
        with real_lock(feature_dir, **kwargs) as held:
            yield held

    monkeypatch.setattr(mission_state, "mission_write_lock", _lock)

    report = repair_repo(tmp_path)

    results = {m.mission_slug: m for m in report.missions}
    assert results[blocked.name].status == "error"
    assert not results[blocked.name].file_changes
    assert {name: (blocked / name).read_bytes() for name in before} == before
    assert not (blocked / "status.json").exists()
    assert results[other.name].status == "updated"


def test_repair_of_canonical_mission_is_unchanged_under_hold(tmp_path: Path) -> None:
    """#5974 FR-007 (ratchet): an already-canonical Mission stays ``unchanged`` with byte-identical files."""
    mission = _legacy_mission(tmp_path)
    _init_git_repo(tmp_path)
    assert repair_repo(tmp_path).missions[0].status == "updated"
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "repaired"], cwd=tmp_path, check=True)
    files = ("meta.json", "status.events.jsonl")
    before = {name: (mission / name).read_bytes() for name in files}

    report = repair_repo(tmp_path)

    assert report.missions[0].status == "unchanged"
    assert {name: (mission / name).read_bytes() for name in files} == before


def test_repair_releases_mission_lock_when_the_meta_phase_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """#5974 (ratchet): the Mission lock is free after a phase that raises under it."""
    from specify_cli.migration import mission_state

    mission = _legacy_mission(tmp_path)

    def _boom(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("phase exploded")

    monkeypatch.setattr(mission_state, "_canonicalize_meta", _boom)

    result = repair_repo(tmp_path).missions[0]
    assert result.status == "error"
    assert any("phase exploded" in e for e in result.validation_errors)
    assert _lock_is_free(tmp_path, mission.name)


# ---------------------------------------------------------------------------
# #6833 — a Mission whose worktree meta.json lost its mission_id must keep
# the identity git tracks for it, never mint a second one.
# ---------------------------------------------------------------------------

_TRACKED_MISSION_ID = "01TRACKED00000000000000000"


def _seed_6833_mission(repo: Path, mission_id: str = _TRACKED_MISSION_ID) -> Path:
    mission = repo / "kitty-specs" / "tracked-id-6833"
    mission.mkdir(parents=True)
    _write_json(
        mission / "meta.json",
        {
            "created_at": "2026-01-01T00:00:00+00:00",
            "friendly_name": "tracked id",
            "mission_id": mission_id,
            "mission_slug": "tracked-id-6833",
            "mission_type": "software-dev",
            "slug": "tracked-id-6833",
            "target_branch": "main",
        },
    )
    (mission / "status.events.jsonl").write_text(
        json.dumps(
            {
                "actor": "Claude Code",
                "at": "2026-01-01T00:00:00+00:00",
                "event_id": "01KQHRB8GCFJAX7HM4ZY52AQGR",
                "execution_mode": "worktree",
                "feature_slug": "tracked-id-6833",
                "force": False,
                "from_lane": "doing",
                "to_lane": "in_review",
                "work_package_id": "WP01",
            },
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    _init_git_repo(repo)
    return mission


def test_repair_keeps_tracked_mission_id_when_worktree_meta_is_deleted(tmp_path: Path) -> None:
    """#6833 (the issue's exact scenario): the worktree copy of ``meta.json`` is
    gone (accidental ``rm``, sparse checkout) while git holds a valid
    ``mission_id``. The repair used to mint a fresh deterministic ULID, giving
    the Mission a second identity and forking its history; it must rebuild the
    file around the identity git tracks."""
    mission = _seed_6833_mission(tmp_path)
    (mission / "meta.json").unlink()

    # The deleted worktree copy leaves the repo dirty by construction; that is
    # exactly the accidental-``rm`` state the repair runs against.
    report = repair_repo(tmp_path, allow_dirty=True)

    result = report.missions[0]
    assert result.status == "updated", result.validation_errors
    meta = _read_json(mission / "meta.json")
    assert meta["mission_id"] == _TRACKED_MISSION_ID
    assert "mission_id_kept_from_tracked_meta" in (result.meta_actions or ())


def test_repair_restores_tracked_mission_id_when_worktree_meta_lost_it(tmp_path: Path) -> None:
    """#6833 variant: the worktree ``meta.json`` is PRESENT but id-less (an
    edit that dropped ``mission_id``), unstaged, while HEAD still holds the
    identity. The repair must write the tracked id back, not mint."""
    mission = _seed_6833_mission(tmp_path)
    meta = _read_json(mission / "meta.json")
    del meta["mission_id"]
    _write_json(mission / "meta.json", meta)

    report = repair_repo(tmp_path, allow_dirty=True)

    result = report.missions[0]
    assert result.status == "updated", result.validation_errors
    assert _read_json(mission / "meta.json")["mission_id"] == _TRACKED_MISSION_ID


def test_repair_remints_a_non_ulid_tracked_mission_id(tmp_path: Path) -> None:
    """#6833 boundary (operator ruling): only a canonical ULID is reused from the
    tracked copy. A legacy non-ULID tracked ``mission_id`` is re-minted
    deterministically, as the repair did before #6833."""
    mission = _seed_6833_mission(tmp_path, mission_id="legacy-mission-6833")
    (mission / "meta.json").unlink()

    report = repair_repo(tmp_path, allow_dirty=True)

    result = report.missions[0]
    assert result.status == "updated", result.validation_errors
    minted = _read_json(mission / "meta.json")["mission_id"]
    assert minted != "legacy-mission-6833"
    assert ULID_PATTERN.match(minted)
    assert "mission_id_deterministically_backfilled" in (result.meta_actions or ())
    assert "mission_id_kept_from_tracked_meta" not in (result.meta_actions or ())


def test_repair_refuses_to_mint_when_tracked_meta_cannot_give_the_id_back(tmp_path: Path) -> None:
    """#6833 refusal: the worktree copy is id-less and the tracked copy cannot
    supply the identity (here: a staged edit differs from HEAD, so writing
    HEAD's bytes would discard it). Minting would fork the Mission, so the
    repair must refuse loudly -- status ``error`` with the tracked-meta
    notice -- and leave the file untouched."""
    mission = _seed_6833_mission(tmp_path)
    meta = _read_json(mission / "meta.json")
    del meta["mission_id"]
    _write_json(mission / "meta.json", meta)
    subprocess.run(["git", "add", "kitty-specs/tracked-id-6833/meta.json"], cwd=tmp_path, check=True, capture_output=True)
    before = (mission / "meta.json").read_bytes()

    report = repair_repo(tmp_path, allow_dirty=True)

    result = report.missions[0]
    assert result.status == "error"
    assert any("mission_id" in e for e in result.validation_errors), result.validation_errors
    assert (mission / "meta.json").read_bytes() == before  # untouched: no mint, no rewrite


def test_repair_does_not_invent_a_mission_type_and_stays_deterministic(tmp_path: Path) -> None:
    """An untyped Mission is not stamped ``software-dev`` (Afterimage R1).

    The minted id stays a function of the Mission's own material: two identical
    copies repaired separately get the same id.
    """
    minted: list[str] = []
    for name in ("repo-a", "repo-b"):
        mission = tmp_path / name / "kitty-specs" / "007-untyped"
        mission.mkdir(parents=True)
        _write_json(
            mission / "meta.json",
            {"created_at": "2026-01-01T00:00:00+00:00", "feature_slug": "007-untyped", "friendly_name": "Untyped", "target_branch": "main"},
        )
        (mission / "status.events.jsonl").write_text(
            json.dumps(
                {
                    "actor": "codex",
                    "at": "2026-01-01T00:00:00+00:00",
                    "event_id": "01KQHRB8GCFJAX7HM4ZY52AQGR",
                    "from_lane": "planned",
                    "to_lane": "claimed",
                    "work_package_id": "WP01",
                },
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )

        report = repair_repo(tmp_path / name)

        meta = _read_json(mission / "meta.json")
        assert "mission_type" not in meta
        assert "feature_slug" not in meta, "the repair ran"
        assert report.missions[0].status == "updated"
        assert report.missions[0].mission_type_indeterminate is True
        minted.append(meta["mission_id"])

    assert minted[0] == minted[1]


def test_repair_takes_an_untyped_missions_type_from_its_recorded_definition(tmp_path: Path) -> None:
    """The definition recorded in the Mission at create is evidence of its type (Afterimage R1)."""
    from runtime.next.mission_definition import freeze_definition, load_mission_definition
    from tests._support.mission_definition import write_definition

    mission = tmp_path / "kitty-specs" / "008-recorded"
    mission.mkdir(parents=True)
    _write_json(
        mission / "meta.json", {"created_at": "2026-01-01T00:00:00+00:00", "feature_slug": "008-recorded", "friendly_name": "Recorded", "target_branch": "main"}
    )
    source = write_definition(tmp_path / "research-definition", "research", ["scoping"])
    freeze_definition(load_mission_definition(source), mission, {"source": "project"})

    report = repair_repo(tmp_path)

    assert _read_json(mission / "meta.json")["mission_type"] == "research"
    assert report.missions[0].mission_type_indeterminate is False
    assert "mission_type_from_recorded_definition" in report.missions[0].meta_actions
