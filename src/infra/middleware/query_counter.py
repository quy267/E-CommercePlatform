"""Query counter middleware — detects N+1 query patterns per request."""

import logging

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger("query_counter")

# Warn when a single request executes more than this many SQL statements
QUERY_THRESHOLD = 20


class QueryCounterMiddleware(BaseHTTPMiddleware):
    """Count SQL queries per request and warn on suspected N+1 patterns.

    Attaches X-Query-Count response header for observability.
    Never blocks the request — logging only.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        query_count: dict[str, int] = {"count": 0}

        # SQLAlchemy async engine exposes sync events on its sync_engine proxy
        try:
            from src.infra.database import engine as db_engine

            sync_engine = db_engine.sync_engine

            def _before_cursor_execute(
                conn, cursor, statement, parameters, context, executemany
            ) -> None:
                query_count["count"] += 1

            from sqlalchemy import event as sa_event

            sa_event.listen(sync_engine, "before_cursor_execute", _before_cursor_execute)
            try:
                response = await call_next(request)
            finally:
                sa_event.remove(sync_engine, "before_cursor_execute", _before_cursor_execute)

        except Exception:
            # If engine is unavailable (e.g. during early startup), pass through
            response = await call_next(request)

        count = query_count["count"]
        if count > QUERY_THRESHOLD:
            logger.warning(
                "N+1 SUSPECT: %s %s executed %d queries (threshold=%d)",
                request.method,
                request.url.path,
                count,
                QUERY_THRESHOLD,
            )

        response.headers["X-Query-Count"] = str(count)
        return response
