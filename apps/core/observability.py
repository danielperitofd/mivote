"""Small, privacy-safe operational counters and structured logs."""
import json
import logging
from datetime import datetime, timezone

from django.core.cache import cache

COUNTERS = ("ws_connected", "ws_disconnected", "participant_status_http", "import_rejected", "http_error")


def increment(name):
    if name not in COUNTERS:
        return
    key = f"ops:hour:{datetime.now(timezone.utc):%Y%m%d%H}:{name}"
    try:
        cache.add(key, 0, 7200)
        cache.incr(key)
    except Exception:
        pass  # Metrics failure must not reject a vote, join, or import.


def counters():
    prefix = f"ops:hour:{datetime.now(timezone.utc):%Y%m%d%H}:"
    try:
        return {name: cache.get(prefix + name, 0) for name in COUNTERS}
    except Exception:
        return {name: None for name in COUNTERS}


class SafeJsonFormatter(logging.Formatter):
    ALLOWED = ("event", "status", "route", "audience", "processed", "failed", "pending", "duration_ms")

    def format(self, record):
        output = {"time": datetime.now(timezone.utc).isoformat(), "level": record.levelname,
                  "event": getattr(record, "event", "application_event")}
        for name in self.ALLOWED:
            value = getattr(record, name, None)
            if value is not None and isinstance(value, (str, int, float, bool)):
                output[name] = value
        return json.dumps(output, ensure_ascii=False, separators=(",", ":"))


class SafeHttpErrorMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.logger = logging.getLogger("mivote.operations")

    def __call__(self, request):
        response = self.get_response(request)
        if response.status_code >= 400:
            increment("http_error")
            match = getattr(request, "resolver_match", None)
            route = match.url_name if match and match.url_name else "unmatched"
            self.logger.warning("http_error", extra={"event": "http_error", "status": response.status_code, "route": route})
        return response
