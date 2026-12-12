from django.db import models


class OperationalHeartbeat(models.Model):
    """Durable progress of a recurring worker, independent of process existence."""
    name = models.CharField(max_length=40, unique=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    last_failure_at = models.DateTimeField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    processed_count = models.PositiveIntegerField(default=0)
    pending_count = models.PositiveIntegerField(default=0)
    failed_count = models.PositiveIntegerField(default=0)
