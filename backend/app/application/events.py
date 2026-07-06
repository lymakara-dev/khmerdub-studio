"""In-process event bus (part 05, Event System; part 20, IPC Events).

Synchronous publish/subscribe by design: part 10's events are lightweight
state-change notifications, not a durable message queue, and WP-2
subscribes once to bridge every event onto the single SSE endpoint
(ADR-0008). Nothing here knows about HTTP, SSE, or Electron.
"""

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Event:
    """A single published occurrence: a name and its JSON-able payload."""

    name: str
    payload: Mapping[str, object]


EventHandler = Callable[[Event], None]


class EventBus:
    """A minimal synchronous pub/sub bus for queue engine events."""

    def __init__(self) -> None:
        self._subscribers: list[EventHandler] = []

    def subscribe(self, handler: EventHandler) -> Callable[[], None]:
        """Register a handler and return a function that unsubscribes it."""
        self._subscribers.append(handler)

        def unsubscribe() -> None:
            self._subscribers.remove(handler)

        return unsubscribe

    def publish(self, name: str, payload: Mapping[str, object]) -> None:
        """Notify every subscriber; one broken handler never blocks the rest."""
        event = Event(name=name, payload=payload)
        for handler in tuple(self._subscribers):
            try:
                handler(event)
            except Exception:
                LOGGER.exception("Event handler failed for %s", name)
