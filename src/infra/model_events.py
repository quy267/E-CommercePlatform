"""SQLAlchemy event hooks for automatic updated_at timestamps and query counting."""

from datetime import datetime, timezone

from sqlalchemy import event
from sqlalchemy.orm import Session

from src.infra.database import Base, engine
from src.infra.middleware.query_counter import increment_query_count


@event.listens_for(Session, "before_flush")
def set_updated_at(session: Session, flush_context, instances) -> None:
    """Automatically set updated_at on dirty objects that have the column."""
    now = datetime.now(timezone.utc)
    for obj in session.dirty:
        if isinstance(obj, Base) and hasattr(obj, "updated_at"):
            obj.updated_at = now


# Register query counter on the sync engine proxy
event.listen(engine.sync_engine, "before_cursor_execute", increment_query_count)
