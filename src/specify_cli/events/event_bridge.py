"""The EventBridge port's adapter: what a work-package status door hands its rows to (ADR 2026-10-14-1 D-2).

The doors (``status.emit`` and ``coordination.transaction.BookkeepingTransaction``) build a
:class:`~runtime.next.event_bridge.WorkPackageTransition` and hand it to :func:`work_package_transition_port`.
Unless a caller bound another adapter, that is :class:`~specify_cli.events.service_bridge.ServiceEventBridge`,
the client of the Events write service. There is no local writer and no fallback (ADR 2026-10-22-1).
"""

from __future__ import annotations

from runtime.next.event_bridge import WorkPackageTransitionPort, bound_work_package_transition_port
from specify_cli.events.service_bridge import ServiceEventBridge

__all__ = ["work_package_transition_port"]

_SERVICE = ServiceEventBridge()


def work_package_transition_port() -> WorkPackageTransitionPort:
    """The bound EventBridge adapter, or the write service's when none is bound."""
    return bound_work_package_transition_port() or _SERVICE
