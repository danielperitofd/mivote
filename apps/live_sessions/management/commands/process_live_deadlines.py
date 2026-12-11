"""Processa prazos persistidos; executar periodicamente fora do request."""

from django.core.management.base import BaseCommand
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from apps.live_sessions.models import LiveSession
from apps.live_sessions.services import process_deadline
from apps.live_sessions.presence import PresenceUnavailable


class Command(BaseCommand):
    help = "Processa, uma vez, prazos vencidos de sessões interativas."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        limit = options["limit"]
        if not 1 <= limit <= 1000:
            self.stderr.write("--limit deve estar entre 1 e 1000")
            return
        now = timezone.now()
        ids = list(LiveSession.objects.filter(paused_at__isnull=True).filter(
            Q(question_deadline__lte=now, state__in=[LiveSession.State.OPEN, LiveSession.State.RESULTS, LiveSession.State.CORRECTION, LiveSession.State.PODIUM]) |
            Q(lobby_deadline__lte=now, state=LiveSession.State.LOBBY),
        ).order_by("created_at").values_list("pk", flat=True)[:limit])
        processed = 0
        for pk in ids:
            try:
                processed += bool(process_deadline(pk, now=now))
            except (ValidationError, PresenceUnavailable):
                self.stderr.write("Prazo pendente: presença indisponível; nova execução poderá tentar novamente")
        self.stdout.write(f"Prazos processados: {processed}")
