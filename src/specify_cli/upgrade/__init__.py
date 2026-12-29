"""Spec Kitty upgrade system for migrating projects between versions."""

from __future__ import annotations

from .detector import VersionDetector
from .registry import MigrationRegistry, register
from .runner import MigrationRunner, UpgradeResult

__all__ = [
    "VersionDetector",
    "MigrationRegistry",
    "MigrationRunner",
    "UpgradeResult",
    "register",
]
