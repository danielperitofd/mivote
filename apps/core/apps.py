from django.apps import AppConfig
import sys


class CoreConfig(AppConfig):
    name = "apps.core"

    def ready(self):
        # Cobre django-admin e python -m django, inclusive --testrunner alternativo.
        if "test" in sys.argv[1:]:
            from config.test_safety import validate_configured_test_target

            validate_configured_test_target()
