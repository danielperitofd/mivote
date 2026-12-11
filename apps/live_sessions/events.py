"""Notificações pós-commit; payload público contém só revisão e tipo."""

import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction


logger = logging.getLogger(__name__)


def group_name(session_id, audience):
    return f"live.{session_id.hex if hasattr(session_id, 'hex') else session_id}.{audience}"


def publish_after_commit(session_id, revision, event):
    def send():
        layer = get_channel_layer()
        if layer is None:
            return
        payload = {"type": "live.event", "event": event, "revision": revision}
        for audience in ("presenter", "participant", "stage"):
            try:
                async_to_sync(layer.group_send)(group_name(session_id, audience), payload)
            except Exception:
                # O cliente recupera o estado oficial no snapshot ou fallback HTTP.
                logger.warning("Falha ao publicar revisão da sessão", extra={"session_id": str(session_id), "revision": revision})

    transaction.on_commit(send)


def publish_transient_after_commit(session_id, event, audiences=("presenter",)):
    """Notificação sem revisão: contagens/presença não mudam a tela estrutural."""
    def send():
        layer = get_channel_layer()
        if layer is None:
            return
        payload = {"type": "live.event", "event": event}
        for audience in audiences:
            try:
                async_to_sync(layer.group_send)(group_name(session_id, audience), payload)
            except Exception:
                logger.warning("Falha ao publicar evento transitório", extra={"session_id": str(session_id), "event": event})

    transaction.on_commit(send)
