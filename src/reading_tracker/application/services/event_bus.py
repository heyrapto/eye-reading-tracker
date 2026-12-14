"""Thread-safe in-process domain event bus."""

from __future__ import annotations

import logging
import threading
from collections import defaultdict
from typing import TYPE_CHECKING, TypeVar

from reading_tracker.domain.events import DomainEvent

if TYPE_CHECKING:
    from collections.abc import Callable

logger = logging.getLogger(__name__)

E = TypeVar("E", bound=DomainEvent)


class EventBus:
    """Synchronous, thread-safe publish/subscribe dispatcher for DomainEvents."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._subscribers: dict[type[DomainEvent], list[Callable[[DomainEvent], None]]] = (
            defaultdict(list)
        )

    def subscribe(self, event_type: type[E], handler: Callable[[E], None]) -> None:
        """Register a handler for a specific DomainEvent subclass."""
        with self._lock:
            self._subscribers[event_type].append(handler)  # type: ignore[arg-type]

    def unsubscribe(self, event_type: type[E], handler: Callable[[E], None]) -> None:
        """Remove a previously registered handler."""
        with self._lock:
            handlers = self._subscribers.get(event_type)
            cb: Callable[[DomainEvent], None] = handler  # type: ignore[assignment]
            if handlers and cb in handlers:
                handlers.remove(cb)

    def publish(self, event: DomainEvent) -> None:
        """Dispatch an event to all handlers registered for its exact type."""
        with self._lock:
            handlers = list(self._subscribers.get(type(event), ()))
        for handler in handlers:
            try:
                handler(event)
            except Exception:
                logger.exception("Event handler failed for %s", type(event).__name__)
