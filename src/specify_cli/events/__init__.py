"""Event log integration package.

Public API:
    EventAdapter: Adapter for spec-kitty-events library integration.
    HAS_LIBRARY: Whether the optional spec-kitty-events library is installed.
"""

from .adapter import EventAdapter, HAS_LIBRARY

__all__ = [
    "EventAdapter",
    "HAS_LIBRARY",
]
