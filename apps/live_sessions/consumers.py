"""Sockets somente leitura; votos e controles permanecem em POST com CSRF."""

import hashlib
import logging
from types import SimpleNamespace
from uuid import UUID

from asgiref.sync import sync_to_async
from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.utils import timezone

from .access import browser_participant, presenter_session
from apps.core.observability import increment
from .events import group_name
from .models import LiveSession
from .presence import PresenceUnavailable, remove, touch
from .services import presence_changed

logger = logging.getLogger("mivote.operations")


def authorize_scope(scope, session_id, audience):
    """Revalidação síncrona usada no connect e em cada heartbeat/evento."""
    scope_session = scope.get("session")
    if not scope_session or not scope_session.session_key:
        return False, None
    if not Session.objects.filter(session_key=scope_session.session_key, expire_date__gt=timezone.now()).exists():
        return False, None
    request = SimpleNamespace(session=scope_session, user=scope.get("user"))
    try:
        if audience == "participant":
            live = LiveSession.objects.get(pk=session_id)
            return True, browser_participant(request, live)
        presenter_session(request, session_id)
        return True, None
    except (Http404, PermissionDenied, LiveSession.DoesNotExist, ValueError, TypeError):
        return False, None


class LiveConsumer(AsyncJsonWebsocketConsumer):
    @database_sync_to_async
    def _authorized(self):
        allowed, participant = authorize_scope(self.scope, self.session_id, self.audience)
        if participant is not None:
            self.participant = participant
        return allowed

    @database_sync_to_async
    def _state(self):
        live = LiveSession.objects.get(pk=self.session_id)
        return {"type": "snapshot", "revision": live.revision, "state": live.state}

    async def connect(self):
        # O peer ASGI é o proxy em muitas instalações. Um limite amplo por peer
        # protege o handshake; o limite usual é por identidade já autorizada.
        peer = self.scope.get("client", ("unknown", 0))[0]
        peer_key = "ws_peer_attempts:" + hashlib.sha256(str(peer).encode()).hexdigest()
        allowed = await sync_to_async(self._connection_allowed, thread_sensitive=False)(peer_key, 600)
        if not allowed:
            await self.close(code=4429)
            return
        try:
            self.session_id = UUID(self.scope["url_route"]["kwargs"]["session_id"])
        except (ValueError, KeyError):
            await self.close(code=4404)
            return
        self.audience = self.scope["url_route"]["kwargs"]["audience"]
        if not await self._authorized():
            await self.close(code=4403)
            return
        identity = self.participant.pk if self.audience == "participant" else self.scope["user"].pk
        identity_key = f"ws_identity_attempts:{self.audience}:{identity}"
        if not await sync_to_async(self._connection_allowed, thread_sensitive=False)(identity_key, 30):
            await self.close(code=4429)
            return
        self.group = group_name(self.session_id, self.audience)
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()
        await sync_to_async(increment, thread_sensitive=False)("ws_connected")
        logger.info("ws_connected", extra={"event": "ws_connected", "audience": self.audience})
        if self.audience == "participant":
            try:
                await sync_to_async(touch, thread_sensitive=False)(self.session_id, self.participant.pk, self.channel_name)
                await sync_to_async(presence_changed, thread_sensitive=False)(self.session_id)
            except PresenceUnavailable:
                await self.send_json({"type": "presence.unavailable"})
        await self.send_json(await self._state())

    @staticmethod
    def _connection_allowed(key, limit):
        if cache.add(key, 1, 60):
            return True
        try:
            return cache.incr(key) <= limit
        except ValueError:
            cache.set(key, 1, 60)
            return True

    async def receive(self, text_data=None, bytes_data=None, **kwargs):
        if bytes_data is not None or (text_data and len(text_data) > 1024):
            await self.close(code=1009)
            return
        await super().receive(text_data=text_data, bytes_data=bytes_data, **kwargs)

    async def receive_json(self, content, **kwargs):
        if not await self._authorized():
            await self.close(code=4403)
            return
        if not isinstance(content, dict) or content.get("type") != "heartbeat":
            await self.close(code=4400)
            return
        if self.audience == "participant":
            try:
                await sync_to_async(touch, thread_sensitive=False)(self.session_id, self.participant.pk, self.channel_name)
            except PresenceUnavailable:
                await self.send_json({"type": "presence.unavailable"})
        await self.send_json(await self._state())

    async def live_event(self, event):
        if not await self._authorized():
            await self.close(code=4403)
            return
        message = {"type": event["event"]}
        if "revision" in event:
            message["revision"] = event["revision"]
        await self.send_json(message)

    async def disconnect(self, code):
        if hasattr(self, "group"):
            await self.channel_layer.group_discard(self.group, self.channel_name)
            await sync_to_async(increment, thread_sensitive=False)("ws_disconnected")
            logger.info("ws_disconnected", extra={"event": "ws_disconnected", "audience": self.audience})
        if getattr(self, "audience", None) == "participant" and hasattr(self, "participant"):
            try:
                await sync_to_async(remove, thread_sensitive=False)(self.session_id, self.participant.pk, self.channel_name)
                await sync_to_async(presence_changed, thread_sensitive=False)(self.session_id)
            except (PresenceUnavailable, LiveSession.DoesNotExist):
                pass
