"""Celery application configuration with Redis broker and backend."""

import os

from celery import Celery

from src.core.config import settings

# Use separate Redis DBs for broker (db 0) and results backend (db 1)
_backend_url = settings.REDIS_URL.rsplit("/", 1)[0] + "/1"
celery_app = Celery(
    "ecommerce",
    broker=settings.REDIS_URL,
    backend=_backend_url,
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
    # Eager mode: run tasks synchronously without broker (set by test conftest)
    task_always_eager=os.environ.get("CELERY_TASK_ALWAYS_EAGER", "false").lower() == "true",
    task_eager_propagates=True,
)

# Task autodiscovery — notifications module provides async email tasks
celery_app.autodiscover_tasks(["src.notifications"], force=True)
