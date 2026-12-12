"""Process persisted deadlines once; external scheduler provides cadence."""
import logging
import time

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from django.utils import timezone

from apps.core.models import OperationalHeartbeat
from apps.live_sessions.models import LiveSession
from apps.live_sessions.presence import PresenceUnavailable
from apps.live_sessions.services import process_deadline

logger = logging.getLogger("mivote.operations")


def due_deadlines(now):
    return LiveSession.objects.filter(paused_at__isnull=True).filter(
        Q(question_deadline__lte=now, state__in=[LiveSession.State.OPEN, LiveSession.State.RESULTS, LiveSession.State.CORRECTION, LiveSession.State.PODIUM]) |
        Q(lobby_deadline__lte=now, state=LiveSession.State.LOBBY),
    )


class Command(BaseCommand):
    help = "Processa uma vez prazos vencidos e registra progresso durável."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        limit = options["limit"]
        if not 1 <= limit <= 1000:
            raise CommandError("--limit deve estar entre 1 e 1000")
        started = time.monotonic()
        processed = failed = 0
        try:
            now = timezone.now()
            ids = list(due_deadlines(now).order_by("created_at").values_list("pk", flat=True)[:limit])
            for pk in ids:
                try:
                    processed += bool(process_deadline(pk, now=now))
                except (ValidationError, PresenceUnavailable):
                    failed += 1
                    logger.warning("deadline_transition_failed", extra={"event": "deadline_transition_failed"})
            pending = due_deadlines(timezone.now()).count()
            duration = max(0, int((time.monotonic() - started) * 1000))
            fields = {"duration_ms": duration, "processed_count": processed,
                      "pending_count": pending, "failed_count": failed}
            if failed:
                fields["last_failure_at"] = timezone.now()
            else:
                fields["last_success_at"] = timezone.now()
            OperationalHeartbeat.objects.update_or_create(name="deadlines", defaults=fields)
            logger.info("deadline_batch", extra={"event": "deadline_batch", "processed": processed,
                                                  "failed": failed, "pending": pending, "duration_ms": duration})
            if failed:
                raise CommandError("Uma ou mais transições de prazo falharam; verifique indicadores privados.")
            self.stdout.write(f"Prazos processados: {processed}")
        except CommandError:
            raise
        except Exception as exc:
            # Never log exception text: driver errors may include connection details.
            logger.error("deadline_batch_failed", extra={"event": "deadline_batch_failed"})
            try:
                OperationalHeartbeat.objects.update_or_create(
                    name="deadlines", defaults={"last_failure_at": timezone.now(), "failed_count": 1},
                )
            except Exception:
                pass
            raise CommandError("Falha no processamento de prazos; consulte o estado operacional.") from exc
