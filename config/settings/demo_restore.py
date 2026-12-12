"""Only the fixed, disposable DEMO restore-test database."""
import os
from django.core.exceptions import ImproperlyConfigured

if os.environ.get("MIVOTE_DEMO_RESTORE_TEST") != "1":
    raise ImproperlyConfigured("Settings de restauração exigem contexto explícito")
password = os.environ.get("MIVOTE_DEMO_RESTORE_DB_PASSWORD", "")
if not password or password.startswith("REPLACE_WITH_"):
    raise ImproperlyConfigured("Credencial exclusiva de restauração ausente")

from .demo import *  # noqa: E402,F403

DATABASES["default"]["NAME"] = "mivote_demo_restore_test"
DATABASES["default"]["USER"] = "mivote_demo_restore_user"
DATABASES["default"]["PASSWORD"] = password
os.environ["POSTGRES_DB"] = "mivote_demo_restore_test"
os.environ["POSTGRES_USER"] = "mivote_demo_restore_user"
os.environ["POSTGRES_PASSWORD"] = password
MIVOTE_PRESENCE_NAMESPACE = "mivote:demo:restore-test:presence"
MIVOTE_PRESENCE_REDIS_URL = ""
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                      "LOCATION": "mivote-demo-restore-test"}}
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
