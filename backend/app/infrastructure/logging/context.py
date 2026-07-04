"""Request-scoped logging context."""

from contextvars import ContextVar

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)


def get_request_id() -> str | None:
    """Return the request identifier bound to the current context, if any."""
    return request_id_var.get()
