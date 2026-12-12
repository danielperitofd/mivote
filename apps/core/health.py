"""Bounded, non-disclosing operational probes."""
import logging
from datetime import timedelta

from django.conf import settings
from django.db import connection, transaction
from django.db.models import Min
from django.utils import timezone

from apps.core.models import OperationalHeartbeat
from apps.live_sessions.management.commands.process_live_deadlines import due_deadlines

logger = logging.getLogger("mivote.operations")


def database_probe():
    try:
        with transaction.atomic():
            with connection.cursor() as cursor:
                if connection.vendor == "postgresql":
                    cursor.execute("SET LOCAL statement_timeout = 1500")
                cursor.execute("SELECT 1")
                return cursor.fetchone() == (1,)
    except Exception:
        logger.warning("health_database_failed", extra={"event": "health_database_failed"})
        return False


def redis_probe():
    url = getattr(settings, "MIVOTE_PRESENCE_REDIS_URL", "")
    if not url:
        # In-memory layers are useful for isolated tests, never a production readiness signal.
        return settings.SETTINGS_MODULE == "config.settings.test"
    try:
        import redis
        return bool(redis.Redis.from_url(url, socket_connect_timeout=1, socket_timeout=1).ping())
    except Exception:
        logger.warning("health_redis_failed", extra={"event": "health_redis_failed"})
        return False


def operational_snapshot():
    now = timezone.now()
    database = database_probe()
    redis = redis_probe()
    heartbeat = None
    backlog = None
    oldest_age_seconds = None
    if database:
        try:
            heartbeat = OperationalHeartbeat.objects.filter(name="deadlines").first()
            due = due_deadlines(now)
            backlog = due.count()
            if backlog:
                values = due.aggregate(question=Min("question_deadline"), lobby=Min("lobby_deadline"))
                deadline = min(value for value in values.values() if value is not None)
                oldest_age_seconds = max(0, int((now - deadline).total_seconds()))
        except Exception:
            database = False
            logger.warning("health_operational_query_failed", extra={"event": "health_operational_query_failed"})
    max_age = getattr(settings, "MIVOTE_DEADLINE_HEARTBEAT_MAX_AGE", 30)
    worker_ok = bool(heartbeat and heartbeat.last_success_at and
                     now - heartbeat.last_success_at <= timedelta(seconds=max_age) and
                     (not heartbeat.last_failure_at or heartbeat.last_failure_at <= heartbeat.last_success_at))
    backlog_limit = getattr(settings, "MIVOTE_DEADLINE_MAX_BACKLOG", 100)
    lag_limit = getattr(settings, "MIVOTE_DEADLINE_MAX_LAG_SECONDS", 15)
    ready = database and redis and worker_ok and backlog is not None and backlog <= backlog_limit and (oldest_age_seconds is None or oldest_age_seconds <= lag_limit)
    return {"ready": ready, "database": database, "redis": redis, "deadlines": worker_ok,
            "pending_deadlines": backlog, "oldest_deadline_age_seconds": oldest_age_seconds,
            "last_deadline_success_at": heartbeat.last_success_at.isoformat() if heartbeat and heartbeat.last_success_at else None,
            "last_deadline_failure_at": heartbeat.last_failure_at.isoformat() if heartbeat and heartbeat.last_failure_at else None,
            "deadline_batch_duration_ms": heartbeat.duration_ms if heartbeat else None,
            "deadline_batch_failed": heartbeat.failed_count if heartbeat else None}
