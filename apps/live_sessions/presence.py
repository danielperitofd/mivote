"""Presença temporária; nunca usada como fonte de votos ou resultados."""

import threading
import time
from uuid import UUID

from django.conf import settings


TTL = 35
HTTP_TTL = 90
_memory = {}
_lock = threading.RLock()


class PresenceUnavailable(Exception):
    pass


def _key(session_id):
    return f"{settings.MIVOTE_PRESENCE_NAMESPACE}:session:{session_id}:connections"


def _client():
    url = getattr(settings, "MIVOTE_PRESENCE_REDIS_URL", "")
    if not url:
        return None
    import redis
    return redis.Redis.from_url(url, socket_connect_timeout=1, socket_timeout=1)


def touch(session_id, participant_id, connection_id, *, now=None, ttl=TTL):
    now = time.time() if now is None else now
    key = _key(session_id)
    member = f"{participant_id}:{connection_id}"
    client = _client()
    if client:
        try:
            with client.pipeline(transaction=True) as pipe:
                pipe.zremrangebyscore(key, "-inf", now)
                pipe.zadd(key, {member: now + ttl})
                pipe.expire(key, max(TTL, HTTP_TTL) * 2)
                pipe.execute()
        except Exception as exc:
            raise PresenceUnavailable("Presença Redis indisponível") from exc
    else:
        with _lock:
            entries = _memory.setdefault(key, {})
            for stale, expiry in list(entries.items()):
                if expiry <= now:
                    del entries[stale]
            entries[member] = now + ttl


def remove(session_id, participant_id, connection_id):
    key = _key(session_id)
    member = f"{participant_id}:{connection_id}"
    client = _client()
    if client:
        try:
            client.zrem(key, member)
        except Exception as exc:
            raise PresenceUnavailable("Presença Redis indisponível") from exc
    else:
        with _lock:
            _memory.get(key, {}).pop(member, None)


def participant_ids(session_id, *, now=None):
    now = time.time() if now is None else now
    key = _key(session_id)
    client = _client()
    if client:
        try:
            with client.pipeline(transaction=True) as pipe:
                pipe.zremrangebyscore(key, "-inf", now)
                pipe.zrange(key, 0, -1)
                values = pipe.execute()[1]
        except Exception as exc:
            raise PresenceUnavailable("Presença Redis indisponível") from exc
        members = [item.decode("ascii") for item in values]
    else:
        with _lock:
            entries = _memory.get(key, {})
            for stale, expiry in list(entries.items()):
                if expiry <= now:
                    del entries[stale]
            members = list(entries)
    return {UUID(member.split(":", 1)[0]) for member in members}


def online_count(session_id, *, now=None):
    return len(participant_ids(session_id, now=now))
