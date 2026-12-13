import os

os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-key-not-for-deployment")
os.environ.setdefault("POSTGRES_DB", "unused_test_database")
os.environ.setdefault("POSTGRES_USER", "unused_test_user")
os.environ.setdefault("POSTGRES_PASSWORD", "unused_test_password")

from .base import *  # noqa: E402,F403

SECRET_KEY = "test-only-key-not-for-deployment"
ALLOWED_HOSTS = ["testserver", "localhost"]
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
MIVOTE_PRESENTER_SIGNUP_OPEN = True
MIVOTE_GOOGLE_LOGIN_ENABLED = True
MIVOTE_REQUIRE_COMMERCIAL_CATALOG = False  # Compatibilidade de fixtures legadas sem init_plans.
MIVOTE_PARTICIPATION_BASE_URL = "http://localhost:8000"
MIVOTE_PRESENCE_NAMESPACE = "mivote:test:presence"
MIVOTE_PRESENCE_REDIS_URL = ""
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
