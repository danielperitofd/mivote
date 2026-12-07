#!/usr/bin/env python3
import os
import sys


if __name__ == "__main__":
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")
    if "test" in sys.argv[1:]:
        settings_override = next((arg.split("=", 1)[1] for arg in sys.argv if arg.startswith("--settings=")), None)
        if settings_override is None and "--settings" in sys.argv:
            position = sys.argv.index("--settings")
            settings_override = sys.argv[position + 1] if position + 1 < len(sys.argv) else None
        selected = settings_override or os.environ["DJANGO_SETTINGS_MODULE"]
        if selected not in {"config.settings.test", "config.settings.test_postgresql"}:
            raise SystemExit("Testes exigem configurações isoladas")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)
