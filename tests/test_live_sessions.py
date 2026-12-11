from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.test import Client, TestCase
from django.urls import reverse

from apps.live_sessions.models import LiveSession, Participant, Response
from apps.live_sessions.services import configure_session, create_session, presence_changed, record_response, transition
from apps.live_sessions.presence import online_count, participant_ids, remove
from apps.presentations.models import Choice, Presentation, Question
from apps.tenants.models import Membership, Tenant


class LiveSessionTests(TestCase):
    def setUp(self):
        cache.clear()
        User = get_user_model()
        self.user = User.objects.create_user("presenter@example.test", "safe-password")
        self.other = User.objects.create_user("other-live@example.test", "safe-password")
        self.tenant = Tenant.objects.create(name="Equipe A", slug="live-a")
        self.foreign = Tenant.objects.create(name="Equipe B", slug="live-b")
        self.membership = Membership.objects.create(user=self.user, tenant=self.tenant, role=Membership.Role.OWNER)
        Membership.objects.create(user=self.other, tenant=self.foreign, role=Membership.Role.OWNER)
        self.presentation = Presentation.objects.create(tenant=self.tenant, author=self.user, title="Conversa", status=Presentation.Status.READY)
        for number in range(2):
            question = Question.objects.create(presentation=self.presentation, text=f"Pergunta {number}", order=number)
            for index in range(2):
                Choice.objects.create(question=question, text=f"Alternativa {number}-{index}", order=index)
        self.client.force_login(self.user)
        session = self.client.session
        session["active_tenant_id"] = str(self.tenant.pk)
        session.save()

    def make_live(self):
        response = self.client.post(reverse("live_create", args=[self.presentation.pk]))
        self.assertEqual(response.status_code, 302)
        return LiveSession.objects.get(presentation=self.presentation)

    def join(self, live, nickname=""):
        browser = Client()
        response = browser.post(reverse("live_join", args=[live.pin]), {"pin": live.pin, "nickname": nickname})
        self.assertEqual(response.status_code, 302)
        return browser, Participant.objects.get(session=live, nickname=nickname)

    def test_create_snapshot_and_render(self):
        live = self.make_live()
        self.assertEqual(len(live.pin), 6)
        self.assertTrue(live.pin.isdigit())
        self.assertEqual(live.questions.count(), 2)
        source = self.presentation.questions.first()
        source.text = "Alterada depois"
        source.save()
        self.assertEqual(live.questions.first().text, "Pergunta 0")
        self.assertEqual(self.client.get(reverse("live_control", args=[live.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("live_stage", args=[live.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("live_list")).status_code, 200)

    def test_invalid_presentation_and_pin_collision_retry(self):
        self.presentation.status = Presentation.Status.DRAFT
        self.presentation.save()
        self.client.post(reverse("live_create", args=[self.presentation.pk]))
        self.assertFalse(LiveSession.objects.exists())
        self.presentation.status = Presentation.Status.READY
        self.presentation.save()
        first = self.make_live()
        with patch("apps.live_sessions.services.secrets.randbelow", side_effect=[int(first.pin), 123456]):
            second = create_session(self.presentation, self.user)
        self.assertEqual(second.pin, "123456")
        self.assertEqual(LiveSession.objects.filter(state=LiveSession.State.LOBBY).count(), 2)

    def test_lifecycle_and_invalid_transitions(self):
        live = self.make_live()
        with self.assertRaises(ValidationError):
            transition(live.pk, "results")
        transition(live.pk, "start")
        live.refresh_from_db()
        self.assertEqual(live.current_question.order, 0)
        with self.assertRaises(ValidationError):
            transition(live.pk, "next")
        transition(live.pk, "close")
        transition(live.pk, "results")
        transition(live.pk, "next")
        live.refresh_from_db()
        self.assertEqual(live.current_question.order, 1)
        transition(live.pk, "close")
        with self.assertRaises(ValidationError):
            transition(live.pk, "next")
        transition(live.pk, "finish")
        live.refresh_from_db()
        self.assertEqual(live.state, LiveSession.State.FINISHED)
        with self.assertRaises(ValidationError):
            transition(live.pk, "start")

    def test_join_identity_and_one_response_per_question(self):
        live = self.make_live()
        browser, participant = self.join(live, "Visitante")
        self.assertEqual(browser.get(reverse("live_room", args=[live.pin])).status_code, 200)
        self.assertEqual(Client().get(reverse("live_room", args=[live.pin])).status_code, 404)
        transition(live.pk, "start")
        live.refresh_from_db()
        choice = live.current_question.choices.first()
        vote_url = reverse("live_vote", args=[live.pin])
        self.assertEqual(browser.post(vote_url, {"choice": str(choice.pk)}).status_code, 302)
        self.assertEqual(Response.objects.filter(participant=participant).count(), 1)
        browser.post(vote_url, {"choice": str(choice.pk)})
        self.assertEqual(Response.objects.filter(participant=participant).count(), 1)
        self.assertContains(browser.get(reverse("live_room", args=[live.pin])), "Resposta registrada")

    def test_vote_invalid_choice_and_closed_question(self):
        live = self.make_live()
        browser, participant = self.join(live)
        transition(live.pk, "start")
        foreign_choice = live.questions.last().choices.first()
        browser.post(reverse("live_vote", args=[live.pin]), {"choice": str(foreign_choice.pk)})
        self.assertEqual(Response.objects.count(), 0)
        transition(live.pk, "close")
        choice = live.questions.first().choices.first()
        browser.post(reverse("live_vote", args=[live.pin]), {"choice": str(choice.pk)})
        self.assertEqual(Response.objects.count(), 0)

    def test_results_hidden_until_presenter_authorizes(self):
        live = self.make_live()
        browser, _ = self.join(live)
        transition(live.pk, "start")
        live.refresh_from_db()
        browser.post(reverse("live_vote", args=[live.pin]), {"choice": str(live.current_question.choices.first().pk)})
        transition(live.pk, "close")
        self.assertNotContains(browser.get(reverse("live_room", args=[live.pin])), "Resultados desta pergunta")
        transition(live.pk, "results")
        self.assertContains(browser.get(reverse("live_room", args=[live.pin])), "Resultados desta pergunta")

    def test_cross_tenant_and_suspended_membership(self):
        live = self.make_live()
        other_browser = Client()
        other_browser.force_login(self.other)
        session = other_browser.session
        session["active_tenant_id"] = str(self.foreign.pk)
        session.save()
        self.assertEqual(other_browser.get(reverse("live_control", args=[live.pk])).status_code, 404)
        self.assertEqual(other_browser.post(reverse("live_action", args=[live.pk, "start"])).status_code, 404)
        self.membership.is_active = False
        self.membership.save()
        self.assertEqual(self.client.get(reverse("live_control", args=[live.pk])).status_code, 404)

    def test_owner_can_reopen_direct_session_link_after_new_login(self):
        live = self.make_live()
        self.client.logout()
        self.client.force_login(self.user)
        self.assertNotIn("active_tenant_id", self.client.session)
        response = self.client.get(reverse("live_control", args=[live.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.session["active_tenant_id"], str(self.tenant.pk))
        self.assertEqual(self.client.get(reverse("live_presenter_status", args=[live.pk])).status_code, 200)

    def test_missing_tenant_does_not_grant_foreign_or_suspended_access(self):
        live = self.make_live()
        other_browser = Client()
        other_browser.force_login(self.other)
        self.assertEqual(other_browser.get(reverse("live_control", args=[live.pk])).status_code, 404)
        self.assertNotIn("active_tenant_id", other_browser.session)
        self.membership.is_active = False
        self.membership.save(update_fields=["is_active"])
        self.client.logout()
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("live_control", args=[live.pk])).status_code, 404)
        self.assertNotIn("active_tenant_id", self.client.session)

    def test_anonymous_and_csrf_writes(self):
        live = self.make_live()
        self.assertEqual(Client().post(reverse("live_action", args=[live.pk, "start"])).status_code, 302)
        browser = Client(enforce_csrf_checks=True)
        self.assertEqual(browser.post(reverse("live_join", args=[live.pin]), {"pin": live.pin}).status_code, 403)
        guarded = Client(enforce_csrf_checks=True)
        guarded.force_login(self.user)
        session = guarded.session
        session["active_tenant_id"] = str(self.tenant.pk)
        session.save()
        self.assertEqual(guarded.post(reverse("live_action", args=[live.pk, "start"])).status_code, 403)
        self.assertEqual(self.client.get(reverse("live_action", args=[live.pk, "start"])).status_code, 405)

    def test_join_rate_limit_and_closed_session(self):
        cache.clear()
        live = self.make_live()
        browser = Client()
        for _ in range(8):
            browser.post(reverse("live_join", args=[live.pin]), {"pin": "not-a-pin"})
        self.assertEqual(browser.post(reverse("live_join", args=[live.pin]), {"pin": live.pin}).status_code, 429)
        self.assertEqual(Participant.objects.count(), 0)
        transition(live.pk, "cancel")
        cache.clear()
        self.assertEqual(browser.get(reverse("live_join", args=[live.pin])).status_code, 404)

    def test_pin_lookup_get_is_rate_limited(self):
        for _ in range(8):
            self.client.get(reverse("live_join", args=["999999"]))
        self.assertEqual(self.client.get(reverse("live_join", args=["999999"])).status_code, 429)

    def test_http_controls_and_polling_use_server_revision(self):
        live = self.make_live()
        browser, _ = self.join(live)
        self.assertEqual(self.client.get(reverse("live_presenter_status", args=[live.pk])).json()["state"], "lobby")
        self.client.post(reverse("live_action", args=[live.pk, "start"]))
        live.refresh_from_db()
        self.assertEqual(live.state, LiveSession.State.OPEN)
        self.assertEqual(browser.get(reverse("live_participant_status", args=[live.pin])).json()["revision"], live.revision)
        self.assertEqual(Client().get(reverse("live_participant_status", args=[live.pin])).status_code, 404)
        self.client.post(reverse("live_action", args=[live.pk, "close"]))
        self.client.post(reverse("live_action", args=[live.pk, "results"]))
        live.refresh_from_db()
        self.assertTrue(live.show_results)

    def test_finished_control_separates_current_and_cumulative_counts(self):
        live = self.make_live()
        browser, _ = self.join(live)
        transition(live.pk, "start")
        live.refresh_from_db()
        browser.post(reverse("live_vote", args=[live.pin]), {"choice": str(live.current_question.choices.first().pk)})
        transition(live.pk, "close")
        transition(live.pk, "next")
        live.refresh_from_db()
        browser.post(reverse("live_vote", args=[live.pin]), {"choice": str(live.current_question.choices.first().pk)})
        transition(live.pk, "close")
        transition(live.pk, "finish")
        control = self.client.get(reverse("live_control", args=[live.pk]))
        self.assertEqual(control.context["answered"], 1)
        self.assertEqual(control.context["cumulative_responses"], 2)
        self.assertEqual(control.context["participants"], 1)
        self.assertContains(control, "Apresentação encerrada")
        self.assertContains(control, "Ver histórico")
        self.assertNotContains(control, "Copiar PIN")
        self.assertNotContains(control, "QR Code para entrar")
        stage = self.client.get(reverse("live_stage", args=[live.pk]))
        self.assertContains(stage, "SESSÃO ENCERRADA")
        self.assertNotContains(stage, "PIN DE ENTRADA")

    def test_landing_describes_available_sessions_and_votes(self):
        page = self.client.get(reverse("landing"))
        self.assertContains(page, "Sessões e votos estão disponíveis")
        self.assertNotContains(page, "Sessões e votos reais serão entregues")

    def test_enrolled_count_includes_participant_who_left(self):
        live = self.make_live()
        _, participant = self.join(live)
        participant.state = Participant.State.LEFT
        participant.save(update_fields=["state"])
        page = self.client.get(reverse("live_control", args=[live.pk]))
        self.assertEqual(page.context["participants"], 1)
        self.assertEqual(page.context["answered"], 0)

    def test_http_fallback_refreshes_authenticated_participant_presence(self):
        live = self.make_live()
        browser, participant = self.join(live)
        remove(live.pk, participant.pk, "http")
        self.assertNotIn(participant.pk, participant_ids(live.pk))
        status = browser.get(reverse("live_participant_status", args=[live.pin]))
        self.assertEqual(status.status_code, 200)
        self.assertIn(participant.pk, participant_ids(live.pk))
        self.assertEqual(Client().get(reverse("live_participant_status", args=[live.pin])).status_code, 404)

    def test_participant_path_needs_no_account_and_private_control_stays_closed(self):
        live = self.make_live()
        browser = Client()
        self.assertEqual(browser.get(reverse("join")).status_code, 200)
        self.assertEqual(browser.get(reverse("live_join", args=[live.pin])).status_code, 200)
        self.assertEqual(browser.get(reverse("live_control", args=[live.pk])).status_code, 302)
        self.assertEqual(browser.get(reverse("live_participant_status", args=[live.pin])).status_code, 404)
        self.assertEqual(browser.post(reverse("live_join", args=[live.pin]), {"pin": live.pin}).status_code, 302)
        self.assertContains(browser.get(reverse("live_room", args=[live.pin])), f'/ws/participant/{live.pk}/')

    def test_three_independent_http_participants_vote_and_smartflow_advances(self):
        live = self.make_live()
        configure_session(live.pk, mode="all_answered", finish_after_last=True)
        browsers = [self.join(live, f"Pessoa {index}") for index in range(3)]
        for browser, _ in browsers:
            self.assertEqual(browser.get(reverse("live_participant_status", args=[live.pin])).status_code, 200)
        self.assertEqual(online_count(live.pk), 3)
        transition(live.pk, "start")
        live.refresh_from_db()
        self.assertEqual(live.eligibilities.filter(question=live.current_question).count(), 3)
        choice = live.current_question.choices.first()
        for browser, participant in browsers:
            browser.post(reverse("live_vote", args=[live.pin]), {"choice": str(choice.pk)})
            browser.post(reverse("live_vote", args=[live.pin]), {"choice": str(choice.pk)})
            self.assertEqual(Response.objects.filter(participant=participant).count(), 1)
        live.refresh_from_db()
        self.assertEqual(live.current_question.order, 1)
        self.assertEqual(Response.objects.filter(session=live).count(), 3)

    def test_presence_and_join_do_not_change_structural_revision(self):
        live = self.make_live()
        initial = live.revision
        browser, participant = self.join(live)
        presence_changed(live.pk)
        live.refresh_from_db()
        self.assertEqual(live.revision, initial)
        self.assertEqual(browser.get(reverse("live_participant_status", args=[live.pin])).json()["revision"], initial)
        self.assertIn(participant.pk, participant_ids(live.pk))
        transition(live.pk, "start")
        live.refresh_from_db()
        self.assertEqual(live.revision, initial + 1)
        choice = live.current_question.choices.first()
        browser.post(reverse("live_vote", args=[live.pin]), {"choice": str(choice.pk)})
        live.refresh_from_db()
        self.assertEqual(live.revision, initial + 1)  # modo manual: só a contagem mudou

    def test_three_participants_complete_three_questions_without_presence_reload(self):
        self.assertEqual(self.client.post(reverse("presentation_create"), {
            "title": "Ciclo completo", "description": "Três perguntas",
        }).status_code, 302)
        presentation = Presentation.objects.get(title="Ciclo completo")
        for order in range(3):
            self.assertEqual(self.client.post(reverse("question_create", args=[presentation.pk])).status_code, 302)
            question = presentation.questions.get(order=order)
            payload = {"text": f"Pergunta {order}"}
            payload.update({f"choice_{choice.pk}": f"Alternativa {order}-{index}"
                            for index, choice in enumerate(question.choices.order_by("order"))})
            self.assertEqual(self.client.post(reverse("question_save_content", args=[presentation.pk, question.pk]), payload).status_code, 302)
        self.assertEqual(self.client.post(reverse("presentation_ready", args=[presentation.pk])).status_code, 302)
        self.assertEqual(self.client.post(reverse("live_create", args=[presentation.pk])).status_code, 302)
        live = LiveSession.objects.get(presentation=presentation)
        self.assertEqual(self.client.post(reverse("live_configure", args=[live.pk]), {
            "advance_mode": "all_answered", "publish_results": "manual", "finish_after_last": "automatic",
        }).status_code, 302)
        browsers = [self.join(live, f"Pessoa independente {index}")[0] for index in range(3)]
        live.refresh_from_db()
        self.assertEqual(live.revision, 1)  # somente configuração estrutural
        self.assertEqual(online_count(live.pk), 3)
        transition(live.pk, "start")
        for order in range(3):
            live.refresh_from_db()
            self.assertEqual(live.state, LiveSession.State.OPEN)
            self.assertEqual(live.current_question.order, order)
            self.assertEqual(live.eligibilities.filter(question=live.current_question).count(), 3)
            status = self.client.get(reverse("live_presenter_status", args=[live.pk])).json()
            self.assertEqual((status["participants"], status["connected"], status["eligible"]), (3, 3, 3))
            choice = live.current_question.choices.first()
            before = live.revision
            for index, browser in enumerate(browsers):
                room = browser.get(reverse("live_room", args=[live.pin]))
                self.assertContains(room, f"Pergunta {order}")
                self.assertEqual(browser.post(reverse("live_vote", args=[live.pin]), {"choice": str(choice.pk)}).status_code, 302)
                live.refresh_from_db()
                if index < 2:
                    self.assertEqual(live.revision, before)
        live.refresh_from_db()
        self.assertEqual(live.state, LiveSession.State.FINISHED)
        self.assertEqual(Response.objects.filter(session=live).count(), 9)

    def test_pin_limit_is_per_browser_behind_shared_proxy(self):
        live = self.make_live()
        first = Client(REMOTE_ADDR="127.0.0.1")
        second = Client(REMOTE_ADDR="127.0.0.1")
        for _ in range(9):
            status = first.get(reverse("live_join", args=[live.pin])).status_code
        self.assertEqual(status, 429)
        self.assertEqual(second.get(reverse("live_join", args=[live.pin])).status_code, 200)

    def test_empty_question_can_include_present_participants_once(self):
        live = self.make_live()
        configure_session(live.pk, mode="all_answered")
        transition(live.pk, "start")
        live.refresh_from_db()
        self.assertEqual(live.eligibilities.filter(question=live.current_question).count(), 0)
        browser, participant = self.join(live)
        self.assertContains(self.client.get(reverse("live_control", args=[live.pk])), "Incluir presentes nesta pergunta")
        response = self.client.post(reverse("live_action", args=[live.pk, "reopen_empty"]))
        self.assertEqual(response.status_code, 302)
        live.refresh_from_db()
        self.assertEqual(live.eligibilities.filter(question=live.current_question, participant=participant).count(), 1)
        self.client.post(reverse("live_action", args=[live.pk, "reopen_empty"]))
        self.assertEqual(live.eligibilities.filter(question=live.current_question).count(), 1)
        choice = live.current_question.choices.first()
        browser.post(reverse("live_vote", args=[live.pin]), {"choice": str(choice.pk)})
        live.refresh_from_db()
        self.assertEqual(live.current_question.order, 1)

    def test_lobby_configuration_is_visible_and_persisted_from_form(self):
        live = self.make_live()
        page = self.client.get(reverse("live_control", args=[live.pk]))
        self.assertContains(page, 'id="configuracao"')
        self.assertContains(page, "SmartFlow · todos os elegíveis")
        self.assertContains(page, "executor de prazos")
        response = self.client.post(reverse("live_configure", args=[live.pk]), {
            "advance_mode": "all_answered", "timeout_seconds": "30",
            "publish_results": "automatic", "finish_after_last": "manual",
        })
        self.assertEqual(response.status_code, 302)
        live.refresh_from_db()
        self.assertEqual(live.advance_mode, LiveSession.AdvanceMode.ALL_ANSWERED)
        self.assertEqual(live.timeout_seconds, 30)
        self.assertTrue(live.publish_results_automatically)
        self.assertFalse(live.finish_after_last)
        self.client.post(reverse("live_action", args=[live.pk, "start"]))
        live.refresh_from_db()
        self.assertIsNotNone(live.question_deadline)
        self.assertNotContains(self.client.get(reverse("live_control", args=[live.pk])), 'id="configuracao"')

    def test_manual_timeout_and_automatic_results_follow_saved_policy(self):
        live = self.make_live()
        self.client.post(reverse("live_configure", args=[live.pk]), {
            "advance_mode": "manual", "timeout_seconds": "15",
            "publish_results": "automatic", "finish_after_last": "manual",
        })
        live.refresh_from_db()
        self.assertEqual(live.timeout_seconds, 15)
        self.assertFalse(live.finish_after_last)
        self.client.post(reverse("live_action", args=[live.pk, "start"]))
        live.refresh_from_db()
        self.assertIsNotNone(live.question_deadline)
        self.client.post(reverse("live_action", args=[live.pk, "close"]))
        live.refresh_from_db()
        self.assertEqual(live.state, LiveSession.State.RESULTS)
        self.assertTrue(live.show_results)
