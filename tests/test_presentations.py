from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse

from apps.presentations.models import Choice, Presentation, Question
from apps.tenants.models import Membership, Tenant


class PresentationTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user("owner@example.test", "safe-password")
        self.other = User.objects.create_user("other@example.test", "safe-password")
        self.analyst = User.objects.create_user("analyst@example.test", "safe-password")
        self.tenant = Tenant.objects.create(name="Espaço A", slug="space-a")
        self.foreign = Tenant.objects.create(name="Espaço B", slug="space-b")
        self.owner_link = Membership.objects.create(tenant=self.tenant, user=self.owner, role=Membership.Role.OWNER)
        Membership.objects.create(tenant=self.foreign, user=self.other, role=Membership.Role.OWNER)
        Membership.objects.create(tenant=self.tenant, user=self.analyst, role=Membership.Role.ANALYST)
        self.client.force_login(self.owner)
        session = self.client.session
        session["active_tenant_id"] = str(self.tenant.pk)
        session.save()

    def create(self, title="Primeira apresentação"):
        response = self.client.post(reverse("presentation_create"), {"title": title, "description": "Descrição"})
        self.assertEqual(response.status_code, 302)
        return Presentation.objects.get(title=title)

    def question(self, row):
        self.client.post(reverse("question_create", args=[row.pk]))
        return Question.objects.get(presentation=row)

    def test_public_pages_and_empty_dashboard_render_without_fake_numbers(self):
        for name in ("landing", "pricing", "join"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        for name in ("account_login", "account_signup", "account_reset_password"):
            self.assertEqual(Client().get(reverse(name)).status_code, 200)
        response = self.client.get(reverse("workspace"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Nenhuma apresentação")
        self.assertContains(response, "Espaço A")
        self.assertEqual(response.context["presentation_count"], 0)
        self.assertEqual(response.context["question_count"], 0)

    def test_mobile_shell_and_first_name_render(self):
        self.owner.first_name = "Ana"
        self.owner.save(update_fields=["first_name"])
        self.assertContains(self.client.get(reverse("workspace")), "Olá, Ana.")
        row = self.create()
        self.assertContains(self.client.get(reverse("presentation_list")), 'class="table-wrap presentation-list"')
        editor = self.client.get(reverse("presentation_editor", args=[row.pk]))
        self.assertContains(editor, 'data-editor-tab="questions"')
        self.assertContains(editor, 'data-sidebar-backdrop')

    def test_create_list_edit_duplicate_delete_presentation(self):
        row = self.create()
        self.assertEqual(row.tenant, self.tenant)
        self.assertEqual(row.author, self.owner)
        self.assertContains(self.client.get(reverse("presentation_list")), row.title)
        self.assertEqual(self.client.post(reverse("presentation_update", args=[row.pk]), {"title": "Novo título", "description": "Atualizada"}).status_code, 302)
        row.refresh_from_db()
        self.assertEqual(row.title, "Novo título")
        self.client.post(reverse("presentation_duplicate", args=[row.pk]))
        self.assertEqual(Presentation.objects.filter(tenant=self.tenant).count(), 2)
        self.assertEqual(self.client.get(reverse("presentation_delete", args=[row.pk])).status_code, 200)
        self.assertTrue(Presentation.objects.filter(pk=row.pk).exists())
        self.assertEqual(self.client.post(reverse("presentation_delete", args=[row.pk])).status_code, 302)
        self.assertFalse(Presentation.objects.filter(pk=row.pk).exists())

    def test_question_and_choice_crud_and_duplication(self):
        row = self.create()
        question = self.question(row)
        self.assertEqual(question.choices.count(), 2)
        self.client.post(reverse("question_update", args=[row.pk, question.pk]), {"text": "Qual tema?"})
        question.refresh_from_db()
        self.assertEqual(question.text, "Qual tema?")
        self.client.post(reverse("choice_create", args=[row.pk, question.pk]), {"text": "Terceira"})
        choice = question.choices.get(text="Terceira")
        self.client.post(reverse("choice_update", args=[row.pk, question.pk, choice.pk]), {"text": "Alterada"})
        choice.refresh_from_db()
        self.assertEqual(choice.text, "Alterada")
        self.client.post(reverse("question_duplicate", args=[row.pk, question.pk]))
        self.assertEqual(row.questions.count(), 2)
        duplicate = row.questions.exclude(pk=question.pk).get()
        self.assertEqual(duplicate.choices.count(), 3)
        self.client.post(reverse("choice_delete", args=[row.pk, question.pk, choice.pk]))
        self.assertEqual(question.choices.count(), 2)
        self.client.post(reverse("question_delete", args=[row.pk, duplicate.pk]))
        self.assertEqual(row.questions.count(), 1)

    def test_combined_question_save_is_atomic_and_tenant_scoped(self):
        row = self.create()
        question = self.question(row)
        choices = list(question.choices.order_by("order"))
        url = reverse("question_save_content", args=[row.pk, question.pk])
        payload = {"text": "Pergunta revisada", **{f"choice_{choice.pk}": f"Opção {index}" for index, choice in enumerate(choices)}}
        self.assertEqual(self.client.post(url, payload).status_code, 302)
        question.refresh_from_db()
        self.assertEqual(question.text, "Pergunta revisada")
        self.assertEqual(list(question.choices.order_by("order").values_list("text", flat=True)), ["Opção 0", "Opção 1"])
        self.client.post(url, {**payload, f"choice_{choices[1].pk}": ""})
        question.refresh_from_db()
        self.assertEqual(question.text, "Pergunta revisada")
        self.assertEqual(question.choices.get(pk=choices[1].pk).text, "Opção 1")
        foreign_browser = Client()
        foreign_browser.force_login(self.other)
        self.assertEqual(foreign_browser.post(url, payload).status_code, 404)
        self.assertEqual(Client().post(url, payload).status_code, 302)

    def test_question_and_choice_deletion_require_confirmed_post(self):
        row = self.create()
        question = self.question(row)
        choice = question.choices.first()
        question_url = reverse("question_delete", args=[row.pk, question.pk])
        choice_url = reverse("choice_delete", args=[row.pk, question.pk, choice.pk])
        self.assertContains(self.client.get(question_url), "Confirmar exclusão")
        self.assertContains(self.client.get(choice_url), "Confirmar exclusão")
        self.assertTrue(Question.objects.filter(pk=question.pk).exists())
        self.assertTrue(Choice.objects.filter(pk=choice.pk).exists())
        self.client.post(question_url)
        self.assertFalse(Question.objects.filter(pk=question.pk).exists())

    def test_editing_ready_question_returns_to_draft(self):
        row = self.create()
        question = self.question(row)
        self.client.post(reverse("presentation_ready", args=[row.pk]))
        row.refresh_from_db()
        self.assertEqual(row.status, Presentation.Status.READY)
        self.client.post(reverse("question_update", args=[row.pk, question.pk]), {"text": "Texto novo"})
        row.refresh_from_db()
        self.assertEqual(row.status, Presentation.Status.DRAFT)

    def test_question_and_choice_reordering_and_invalid_sets(self):
        row = self.create()
        first = self.question(row)
        self.client.post(reverse("question_create", args=[row.pk]))
        second = row.questions.exclude(pk=first.pk).get()
        self.client.post(reverse("question_reorder", args=[row.pk]), {"ids": [str(second.pk), str(first.pk)]})
        self.assertEqual(list(row.questions.values_list("pk", flat=True)), [second.pk, first.pk])
        self.client.post(reverse("question_reorder", args=[row.pk]), {"ids": [str(first.pk)]})
        self.assertEqual(list(row.questions.values_list("pk", flat=True)), [second.pk, first.pk])
        choices = list(first.choices.all())
        self.client.post(reverse("choice_reorder", args=[row.pk, first.pk]), {"ids": [str(choices[1].pk), str(choices[0].pk)]})
        self.assertEqual(list(first.choices.values_list("pk", flat=True)), [choices[1].pk, choices[0].pk])
        self.client.post(reverse("question_move", args=[row.pk, first.pk]), {"direction": "up"})
        self.assertEqual(row.questions.first().pk, first.pk)

    def test_choice_minimum_and_maximum(self):
        row = self.create()
        question = self.question(row)
        initial = question.choices.first()
        self.client.post(reverse("choice_delete", args=[row.pk, question.pk, initial.pk]))
        self.assertEqual(question.choices.count(), 2)
        for number in range(4):
            self.client.post(reverse("choice_create", args=[row.pk, question.pk]), {"text": f"Nova {number}"})
        self.assertEqual(question.choices.count(), 6)
        self.client.post(reverse("choice_create", args=[row.pk, question.pk]), {"text": "Excesso"})
        self.assertEqual(question.choices.count(), 6)

    def test_validation_and_ready_state(self):
        self.assertEqual(self.client.post(reverse("presentation_create"), {"title": "  ", "description": ""}).status_code, 200)
        self.assertFalse(Presentation.objects.exists())
        row = self.create()
        self.client.post(reverse("presentation_ready", args=[row.pk]))
        row.refresh_from_db()
        self.assertEqual(row.status, Presentation.Status.DRAFT)
        self.question(row)
        self.client.post(reverse("presentation_ready", args=[row.pk]))
        row.refresh_from_db()
        self.assertEqual(row.status, Presentation.Status.READY)

    def test_unique_order_constraints(self):
        row = self.create()
        q = self.question(row)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Question.objects.create(presentation=row, text="Duplicada", order=q.order)
        c = q.choices.first()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Choice.objects.create(question=q, text="Duplicada", order=c.order)

    def test_cross_tenant_idor_for_every_nested_resource(self):
        own = self.create()
        foreign = Presentation.objects.create(tenant=self.foreign, author=self.other, title="Secreta")
        question = Question.objects.create(presentation=foreign, text="Segredo", order=0)
        choice = Choice.objects.create(question=question, text="Privado", order=0)
        self.assertEqual(self.client.get(reverse("presentation_editor", args=[foreign.pk])).status_code, 404)
        for name, args, data in [
            ("presentation_update", [foreign.pk], {"title": "Invadida"}),
            ("presentation_duplicate", [foreign.pk], {}),
            ("presentation_delete", [foreign.pk], {}),
            ("question_update", [foreign.pk, question.pk], {"text": "Invadida"}),
            ("question_delete", [foreign.pk, question.pk], {}),
            ("choice_update", [foreign.pk, question.pk, choice.pk], {"text": "Invadida"}),
            ("choice_delete", [foreign.pk, question.pk, choice.pk], {}),
            ("choice_reorder", [foreign.pk, question.pk], {"ids": [str(choice.pk)]}),
            ("question_create", [foreign.pk], {}),
        ]:
            self.assertEqual(self.client.post(reverse(name, args=args), data).status_code, 404, name)
        self.assertEqual(foreign.title, Presentation.objects.get(pk=foreign.pk).title)
        self.assertEqual(question.text, Question.objects.get(pk=question.pk).text)
        self.assertEqual(choice.text, Choice.objects.get(pk=choice.pk).text)
        self.assertEqual(own.tenant, self.tenant)

    def test_nested_resource_mismatch_within_same_tenant_is_denied(self):
        first = self.create("Primeira")
        second = self.create("Segunda")
        question = self.question(second)
        choice = question.choices.first()
        self.assertEqual(self.client.post(reverse("question_update", args=[first.pk, question.pk]), {"text": "Invadida"}).status_code, 404)
        self.assertEqual(self.client.post(reverse("choice_update", args=[first.pk, question.pk, choice.pk]), {"text": "Invadida"}).status_code, 404)
        other_question = self.question(first)
        self.assertEqual(self.client.post(reverse("choice_update", args=[first.pk, other_question.pk, choice.pk]), {"text": "Invadida"}).status_code, 404)
        self.assertEqual(Choice.objects.get(pk=choice.pk).text, choice.text)

    def test_switching_active_tenant_changes_scope(self):
        own = self.create("Visível")
        Membership.objects.create(tenant=self.foreign, user=self.owner, role=Membership.Role.PRESENTER)
        session = self.client.session
        session["active_tenant_id"] = str(self.foreign.pk)
        session.save()
        self.assertNotContains(self.client.get(reverse("presentation_list")), own.title)
        self.assertEqual(self.client.get(reverse("presentation_editor", args=[own.pk])).status_code, 404)

    def test_suspended_membership_blocks_read_and_write(self):
        row = self.create()
        self.owner_link.is_active = False
        self.owner_link.save(update_fields=["is_active"])
        self.assertEqual(self.client.get(reverse("presentation_list")).status_code, 404)
        self.assertEqual(self.client.get(reverse("presentation_editor", args=[row.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("presentation_create"), {"title": "Outra"}).status_code, 404)

    def test_analyst_can_read_but_not_write(self):
        row = self.create()
        self.client.force_login(self.analyst)
        session = self.client.session
        session["active_tenant_id"] = str(self.tenant.pk)
        session.save()
        self.assertEqual(self.client.get(reverse("presentation_editor", args=[row.pk])).status_code, 200)
        self.assertEqual(self.client.post(reverse("presentation_update", args=[row.pk]), {"title": "Alterada"}).status_code, 404)
        self.assertEqual(self.client.post(reverse("presentation_create"), {"title": "Outra"}).status_code, 404)

    def test_unauthenticated_and_http_methods(self):
        row = self.create()
        self.client.logout()
        self.assertEqual(self.client.get(reverse("presentation_list")).status_code, 302)
        self.assertEqual(self.client.post(reverse("presentation_delete", args=[row.pk])).status_code, 302)
        self.client.force_login(self.owner)
        session = self.client.session
        session["active_tenant_id"] = str(self.tenant.pk)
        session.save()
        self.assertEqual(self.client.get(reverse("presentation_update", args=[row.pk])).status_code, 405)
        self.assertEqual(self.client.get(reverse("question_create", args=[row.pk])).status_code, 405)
        self.assertEqual(self.client.get(reverse("choice_create", args=[row.pk, self.question(row).pk])).status_code, 405)

    def test_csrf_on_writes(self):
        row = self.create()
        guarded = Client(enforce_csrf_checks=True)
        guarded.force_login(self.owner)
        session = guarded.session
        session["active_tenant_id"] = str(self.tenant.pk)
        session.save()
        self.assertEqual(guarded.post(reverse("presentation_update", args=[row.pk]), {"title": "Invadida"}).status_code, 403)
        self.assertEqual(Presentation.objects.get(pk=row.pk).title, row.title)

    def test_ceo_placeholder_rejects_common_user(self):
        self.assertEqual(self.client.get(reverse("ceo_placeholder")).status_code, 403)
