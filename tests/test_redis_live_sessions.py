"""Integração Redis opt-in; nunca usa o Redis compartilhado por padrão."""

import os
import subprocess
import sys
from urllib.parse import urlsplit
from unittest import skipUnless
from uuid import uuid4

from asgiref.sync import async_to_sync
from django.test import SimpleTestCase


@skipUnless(os.environ.get("MIVOTE_RUN_REDIS_INTEGRATION") == "1" and os.environ.get("MIVOTE_REDIS_TEST_ISOLATED") == "1", "Redis isolado exige autorização expressa")
class DedicatedRedisLayerTests(SimpleTestCase):
    def redis_url(self):
        url = os.environ.get("MIVOTE_REDIS_TEST_URL", "")
        parsed = urlsplit(url)
        if parsed.scheme != "redis" or parsed.hostname not in ("127.0.0.1", "localhost") or parsed.port in (None, 6379, 6380, 6381) or parsed.username or parsed.password:
            self.fail("Use somente o Redis temporário sem credenciais criado pelo script isolado")
        return url

    def test_isolated_layer_delivers_only_to_selected_group(self):
        from channels_redis.core import RedisChannelLayer

        url = self.redis_url()
        layer = RedisChannelLayer(hosts=[url], prefix=f"mivote:test:integration:{uuid4().hex}")
        group = f"test.{uuid4().hex}"
        other = f"test.{uuid4().hex}"
        channel = async_to_sync(layer.new_channel)()
        async_to_sync(layer.group_add)(group, channel)
        async_to_sync(layer.group_send)(other, {"type": "live.event", "event": "other"})
        async_to_sync(layer.group_send)(group, {"type": "live.event", "event": "selected"})
        self.assertEqual(async_to_sync(layer.receive)(channel)["event"], "selected")
        async_to_sync(layer.group_discard)(group, channel)

    def test_event_crosses_process_boundary(self):
        from channels_redis.core import RedisChannelLayer

        url = self.redis_url()
        prefix = f"mivote:test:cross:{uuid4().hex}"
        group = f"test.{uuid4().hex}"
        layer = RedisChannelLayer(hosts=[url], prefix=prefix)
        channel = async_to_sync(layer.new_channel)()
        async_to_sync(layer.group_add)(group, channel)
        child = """import os
from asgiref.sync import async_to_sync
from channels_redis.core import RedisChannelLayer
layer = RedisChannelLayer(hosts=[os.environ['MIVOTE_REDIS_TEST_URL']], prefix=os.environ['MIVOTE_REDIS_TEST_PREFIX'])
async_to_sync(layer.group_send)(os.environ['MIVOTE_REDIS_TEST_GROUP'], {'type': 'live.event', 'event': 'cross-process'})
"""
        env = dict(os.environ, MIVOTE_REDIS_TEST_PREFIX=prefix, MIVOTE_REDIS_TEST_GROUP=group)
        try:
            subprocess.run([sys.executable, "-c", child], env=env, check=True, timeout=10)
            self.assertEqual(async_to_sync(layer.receive)(channel)["event"], "cross-process")
        finally:
            async_to_sync(layer.group_discard)(group, channel)
