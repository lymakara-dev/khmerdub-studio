"""Server-sent event stream bridging the queue engine's event bus.

ADR-0008: a single ``GET /api/v1/events`` endpoint carries every event
(``queue.updated``, ``job.*``, ``stage.*``, ``progress.updated``, ...) as
named SSE events with JSON data. The Electron main process holds the one
connection and fans events out to renderers over IPC; renderers never
connect to this stream directly.
"""

import asyncio
import json
import logging
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from backend.app.application.events import Event
from backend.app.application.queue.engine import get_event_bus

LOGGER = logging.getLogger(__name__)

router = APIRouter(tags=["events"])

# How often the generator wakes up with no event to check for client
# disconnection. Part 20, Timeouts: "Streaming: unlimited while active" —
# this bounds only how quickly a dead connection is noticed, never the
# overall stream lifetime.
_DISCONNECT_POLL_SECONDS = 15.0


def _format_event(event: Event) -> bytes:
    """Render one queue-engine event as a named SSE frame."""
    return f"event: {event.name}\ndata: {json.dumps(event.payload)}\n\n".encode()


async def _stream_events(request: Request) -> AsyncIterator[bytes]:
    """Yield every event published on the queue engine's bus as SSE frames."""
    queue: asyncio.Queue[Event] = asyncio.Queue()
    unsubscribe = get_event_bus().subscribe(queue.put_nowait)
    LOGGER.info("SSE client connected: %s", request.client)
    try:
        while True:
            if await request.is_disconnected():
                break
            try:
                event = await asyncio.wait_for(
                    queue.get(), timeout=_DISCONNECT_POLL_SECONDS
                )
            except TimeoutError:
                continue
            yield _format_event(event)
    finally:
        unsubscribe()
        LOGGER.info("SSE client disconnected: %s", request.client)


@router.get("/events", summary="Stream every queue engine event over SSE")
async def stream_events(request: Request) -> StreamingResponse:
    """Expose the queue engine's event bus as the ADR-0008 SSE stream."""
    return StreamingResponse(
        _stream_events(request),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )
