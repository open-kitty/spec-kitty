"""Retired Spec Kitty skill package names."""

from __future__ import annotations

RETIRED_STANDALONE_SKILL_NAMES = frozenset(
    {
        "spec-kitty.advise",
    }
)

RETIRED_CANONICAL_SKILL_NAMES = (
    frozenset(
        {
            "debugger-debbie",
            "paula-patterns",
            # Removed by PR #2312 — internal kittyfooding, relocated to spec-kitty-saas#370.
            "spk-team-upsun-cli-sync",
            # Removed with the bundled dashboard (#5530).
            "spk-admin-dashboard",
            # Renamed to spk-gate-consolidate by the merge -> consolidate rename (#3080, #7702).
            "spk-gate-merge",
            # Renamed to spk-start-first-mission (#7725, Terminology Canon).
            "spk-start-first-feature",
            # Retired with the hosted Team Kitty surface (ADR 2026-10-06-1).
            "spk-team-auth",
            "spk-team-connectors",
            "spk-team-sync",
            "spk-team-tracker",
            # Renamed/folded by #3732 (FR-008): spk-charter-* / spk-practice-*.
            "ad-hoc-profile-load",
            "spec-kitty-bulk-edit-classification",
            "spec-kitty-charter-doctrine",
            "spec-kitty-constitution-doctrine",
            "spec-kitty-glossary-context",
            "spec-kitty-spdd-reasons",
            "spk-doctrine-bulk-edit",
            "spk-doctrine-charter",
            "spk-doctrine-glossary",
            "spk-doctrine-profile-load",
            "spk-doctrine-semantic-compression",
            "spk-doctrine-show-me",
            "spk-doctrine-spdd-reasons",
            # Not moved into Core's assets when the governance package was deleted
            # (core-consumes-only WP01): retire the copies earlier installs left.
            "spec-kitty",
            "spec-kitty-mission-system",
            "spec-kitty-runtime-next",
            "spk-admin-agent-config",
            "spk-charter-governance",
            "spk-charter-profile-load",
            "spk-practice-semantic-compression",
            # Taught the `spec-kitty glossary` group, which left Core (Operator round 7);
            # retired by Operator round 9, 2026-12-19.
            "spk-charter-glossary",
            # Whether SPDD/REASONS applies is governance, decided through the provider;
            # its guidance belongs in Open Packs. Retired by Operator round 10, 2026-12-19.
            "spk-charter-spdd-reasons",
            # Taught the `spec-kitty orchestrator-api` group, which is withdrawn with no
            # replacement (Operation Ghost Protocol, #8569).
            "spec-kitty-orchestrator-api-operator",
            "spk-integrate-orchestrator-api",
        }
    )
    | RETIRED_STANDALONE_SKILL_NAMES
)
