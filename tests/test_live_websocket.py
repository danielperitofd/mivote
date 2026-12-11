from uuid import uuid4
import asyncio
from unittest.mock import AsyncMock

from channels.security.websocket import AllowedHostsOriginValidator
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core.cache import cache
from django.test import Client, SimpleTestCase, TestCase
from django.urls import reverse

from apps.live_sessions.consumers import LiveConsumer, authorize_scope
from apps.live_sessions.events import group_name
from apps.live_sessions.routing import websocket_urlpatterns
from apps.live_sessions.services import create_session
from apps.presentations.models import Choice, Presentation, Question
from apps.tenants.models import Membership, Tenant


class LiveWebSocketProtocolTests(SimpleTestCase):
    def test_transient_event_has_no_structural_revision(self):
        consumer = LiveConsumer()
        consumer._authorized = AsyncMock(return_value=True)
        consumer.send_json = AsyncMock()
        asyncio.run(consumer.live_event({"event": "participant.presence_changed"}))
        consumer.send_json.assert_awaited_once_with({"type": "participant.presence_changed"})

    def test_authenticated_socket_limit_is_per_identity(self):
        cache.clear()
        for _ in range(30):
            self.assertTrue(LiveConsumer._connection_allowed("ws_identity_attempts:participant:one", 30))
        self.assertFalse(LiveConsumer._connection_allowed("ws_identity_attempts:participant:one", 30))
        self.assertTrue(LiveConsumer._connection_allowed("ws_identity_attempts:participant:two", 30))

    def test_audiences_have_distinct_groups(self):
        live_id = uuid4()
        self.assertEqual(len({group_name(live_id, audience) for audience in ("presenter", "participant", "stage")}), 3)

    def test_participant_route_and_origin_policy(self):
        live_id = uuid4()
        self.assertIsNotNone(websocket_urlpatterns[0].pattern.regex.fullmatch(f"ws/participant/{live_id}/"))
        self.assertEqual(websocket_urlpatterns[0].default_args["audience"], "participant")
        self.assertIsNone(websocket_urlpatterns[0].pattern.regex.fullmatch(f"ws/live/{live_id}/presenter/"))
        self.assertIsNotNone(websocket_urlpatterns[1].pattern.regex.fullmatch(f"ws/live/{live_id}/presenter/"))
        self.assertIsNone(websocket_urlpatterns[1].pattern.regex.fullmatch(f"ws/live/{live_id}/participant/"))
        validator = AllowedHostsOriginValidator(None)
        from urllib.parse import urlparse
        self.assertTrue(validator.valid_origin(urlparse("http://localhost:8095")))
        self.assertFalse(validator.valid_origin(urlparse("https://evil.example")))




class LiveWebSocketAuthorizationTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user("ws-owner@example.test", "safe-password")
        self.other = get_user_model().objects.create_user("ws-other@example.test", "safe-password")
        tenant = Tenant.objects.create(name="Sala", slug="ws-room")
        foreign = Tenant.objects.create(name="Outra", slug="ws-other")
        self.membership = Membership.objects.create(user=self.owner, tenant=tenant, role=Membership.Role.OWNER)
        Membership.objects.create(user=self.other, tenant=foreign, role=Membership.Role.OWNER)
        presentation = Presentation.objects.create(tenant=tenant, author=self.owner, title="WebSocket", status=Presentation.Status.READY)
        question = Question.objects.create(presentation=presentation, text="Pergunta", order=0)
        Choice.objects.create(question=question, text="Sim", order=0)
        Choice.objects.create(question=question, text="Não", order=1)
        self.live = create_session(presentation, self.owner)
        self.presenter = Client()
        self.presenter.force_login(self.owner)
        session = self.presenter.session
        session["active_tenant_id"] = str(tenant.pk)
        session.save()

    def test_presenter_revalidated_and_cross_tenant_denied(self):
        scope = {"session": self.presenter.session, "user": self.owner}
        self.assertTrue(authorize_scope(scope, self.live.pk, "presenter")[0])
        self.assertTrue(authorize_scope(scope, self.live.pk, "stage")[0])
        foreign_browser = Client()
        foreign_browser.force_login(self.other)
        foreign_session = foreign_browser.session
        foreign_session["active_tenant_id"] = str(Tenant.objects.get(slug="ws-other").pk)
        foreign_session.save()
        self.assertFalse(authorize_scope({"session": foreign_session, "user": self.other}, self.live.pk, "presenter")[0])
        self.membership.is_active = False
        self.membership.save(update_fields=["is_active"])
        self.assertFalse(authorize_scope(scope, self.live.pk, "stage")[0])

    def test_participant_requires_http_identity_and_reconnects(self):
        browser = Client()
        browser.post(reverse("live_join", args=[self.live.pin]), {"pin": self.live.pin})
        scope = {"session": browser.session, "user": AnonymousUser()}
        allowed, participant = authorize_scope(scope, self.live.pk, "participant")
        self.assertTrue(allowed)
        self.assertEqual(authorize_scope(scope, self.live.pk, "participant")[1].pk, participant.pk)
        self.assertFalse(authorize_scope({"session": Client().session, "user": AnonymousUser()}, self.live.pk, "participant")[0])
