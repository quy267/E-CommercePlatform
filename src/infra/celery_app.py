"""Celery application configuration with Redis broker and backend."""

from celery import Celery

from src.core.config import settings

celery_app = Celery(
    "ecommerce",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
)

celery_app.conf.update(
    # Reliability: acknowledge after task completes (not when received)
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    # Serialization
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    # Performance: one task per worker at a time
    worker_prefetch_multiplier=1,
    # Timezone
    timezone="UTC",
    enable_utc=True,
    # Retry defaults
    task_default_retry_delay=60,
    task_max_retries=3,
)

# Task autodiscovery — modules added as domains are implemented
# celery_app.autodiscover_tasks(["src.notifications"], force=True)  # Phase 9
