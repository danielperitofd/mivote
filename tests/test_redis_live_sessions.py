"""Integração Redis opt-in; nunca usa o Redis compartilhado por padrão."""

import os
from unittest import skipUnless
from uuid import uuid4

from asgiref.sync import async_to_sync
from django.test import SimpleTestCase


@skipUnless(os.environ.get("MIVOTE_RUN_REDIS_INTEGRATION") == "1", "Redis isolado exige autorização expressa")
class DedicatedRedisLayerTests(SimpleTestCase):
    def test_isolated_layer_delivers_only_to_selected_group(self):
        from channels_redis.core import RedisChannelLayer

        url = os.environ.get("MIVOTE_REDIS_TEST_URL", "")
        if not url or not url.startswith(("redis://127.0.0.1:", "redis://localhost:")):
            self.fail("Configure MIVOTE_REDIS_TEST_URL para instância Redis local dedicada")
        layer = RedisChannelLayer(hosts=[url], prefix=f"mivote:test:integration:{uuid4().hex}")
        group = f"test.{uuid4().hex}"
        other = f"test.{uuid4().hex}"
        channel = async_to_sync(layer.new_channel)()
        async_to_sync(layer.group_add)(group, channel)
        async_to_sync(layer.group_send)(other, {"type": "live.event", "event": "other"})
        async_to_sync(layer.group_send)(group, {"type": "live.event", "event": "selected"})
        self.assertEqual(async_to_sync(layer.receive)(channel)["event"], "selected")
        async_to_sync(layer.group_discard)(group, channel)
