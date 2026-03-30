"""Query counter middleware — pure ASGI, contextvars-based, no header leak."""

import contextvars
import logging

from starlette.types import ASGIApp, Receive, Scope, Send

logger = logging.getLogger("query_counter")

QUERY_THRESHOLD = 20
_query_count: contextvars.ContextVar[int] = contextvars.ContextVar("qc", default=0)


def increment_query_count(*args, **kwargs) -> None:
    """SQLAlchemy event listener to count queries per request."""
    _query_count.set(_query_count.get(0) + 1)


class QueryCounterMiddleware:
    """Count SQL queries per request and log N+1 suspects.

    Uses contextvars for isolation — no cross-request leaking.
    No response header exposed (M14).
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        _query_count.set(0)
        await self.app(scope, receive, send)
        count = _query_count.get(0)

        if count > QUERY_THRESHOLD:
            logger.warning(
                "N+1 SUSPECT: %s executed %d queries (threshold=%d)",
                scope.get("path", "?"),
                count,
                QUERY_THRESHOLD,
            )
