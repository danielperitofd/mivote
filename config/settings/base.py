import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parents[2]


def env(name, default=None):
    return os.environ.get(name, default)


def required(name):
    value = env(name)
    if not value:
        raise ImproperlyConfigured(f"Variável obrigatória ausente: {name}")
    return value


def csv_env(name, default=""):
    return [item.strip() for item in env(name, default).split(",") if item.strip()]


SECRET_KEY = required("DJANGO_SECRET_KEY")
DEBUG = False
ALLOWED_HOSTS = csv_env("DJANGO_ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = csv_env("DJANGO_CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "daphne",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "channels",
    "apps.core",
    "apps.accounts",
    "apps.tenants",
    "apps.billing",
    "apps.presentations",
    "apps.live_sessions",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.core.seo.RobotsPolicyMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.observability.SafeHttpErrorMiddleware",
]

ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.debug",
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "apps.accounts.context_processors.access_options",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"
AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]
SITE_ID = 1
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_USER_MODEL_EMAIL_FIELD = "email"
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_EMAIL_VERIFICATION = "mandatory"
ACCOUNT_ADAPTER = "apps.accounts.adapters.MiVoteAccountAdapter"
ACCOUNT_FORMS = {"signup": "apps.accounts.forms.MiVoteSignupForm"}
MIVOTE_PRESENTER_SIGNUP_OPEN = False
MIVOTE_GOOGLE_LOGIN_ENABLED = False
MIVOTE_LEGAL_TERMS_URL = ""
MIVOTE_LEGAL_PRIVACY_URL = ""
MIVOTE_LEGAL_VERSION = ""
MIVOTE_REQUIRE_COMMERCIAL_CATALOG = True
MIVOTE_STRIPE_ENABLED = env("MIVOTE_STRIPE_ENABLED", "0") == "1"
MIVOTE_STRIPE_ENVIRONMENT = env("MIVOTE_STRIPE_ENVIRONMENT", "test")
MIVOTE_STRIPE_API_VERSION = "2025-08-27.basil"
MIVOTE_STRIPE_SECRET_KEY = env("MIVOTE_STRIPE_SECRET_KEY", "")
MIVOTE_STRIPE_WEBHOOK_SECRET = env("MIVOTE_STRIPE_WEBHOOK_SECRET", "")
MIVOTE_STRIPE_RETURN_ORIGIN = env("MIVOTE_STRIPE_RETURN_ORIGIN", "")
MIVOTE_STRIPE_PORTAL_CONFIGURATION_ID = env("MIVOTE_STRIPE_PORTAL_CONFIGURATION_ID", "")
MIVOTE_STRIPE_PIX_ENABLED = env("MIVOTE_STRIPE_PIX_ENABLED", "0") == "1"
if MIVOTE_STRIPE_PIX_ENABLED:
    raise ImproperlyConfigured("PIX ainda não foi homologado para o MiVote.")
if MIVOTE_STRIPE_ENABLED:
    from importlib.util import find_spec
    from urllib.parse import urlsplit
    if find_spec("stripe") is None:
        raise ImproperlyConfigured("SDK Stripe não instalado neste ambiente.")
    origin = urlsplit(MIVOTE_STRIPE_RETURN_ORIGIN)
    if (MIVOTE_STRIPE_ENVIRONMENT not in {"test", "live"}
            or not MIVOTE_STRIPE_SECRET_KEY.startswith("sk_test_" if MIVOTE_STRIPE_ENVIRONMENT == "test" else "sk_live_")
            or not MIVOTE_STRIPE_WEBHOOK_SECRET.startswith("whsec_")
            or not MIVOTE_STRIPE_PORTAL_CONFIGURATION_ID.startswith("bpc_")
            or origin.scheme != "https" or not origin.netloc or origin.path or origin.query or origin.fragment
            or origin.hostname not in ALLOWED_HOSTS):
        raise ImproperlyConfigured("Configuração Stripe incompleta ou incompatível.")
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_ADAPTER = "apps.accounts.adapters.MiVoteSocialAccountAdapter"
SOCIALACCOUNT_EMAIL_AUTHENTICATION = False
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = False
LOGIN_REDIRECT_URL = "/workspace/"
ACCOUNT_SIGNUP_REDIRECT_URL = "/workspace/"
SOCIALACCOUNT_PROVIDERS = {"google": {
    "APP": {
        "client_id": env("GOOGLE_CLIENT_ID", ""),
        "secret": env("GOOGLE_CLIENT_SECRET", ""),
        "key": "",
    },
    "SCOPE": ["profile", "email"],
    "AUTH_PARAMS": {"access_type": "online"},
}}

DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "NAME": required("POSTGRES_DB"),
    "USER": required("POSTGRES_USER"),
    "PASSWORD": required("POSTGRES_PASSWORD"),
    "HOST": env("POSTGRES_HOST", "127.0.0.1"),
    "PORT": env("POSTGRES_PORT", "5432"),
    "CONN_MAX_AGE": 0,
}}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
TEST_RUNNER = "config.test_safety.SafeTestRunner"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
MIVOTE_PARTICIPATION_BASE_URL = env("MIVOTE_PARTICIPATION_BASE_URL", "")
MIVOTE_PRESENCE_NAMESPACE = "mivote:base:presence"
MIVOTE_PRESENCE_REDIS_URL = ""

LOGGING = {
    "version": 1, "disable_existing_loggers": False,
    "formatters": {"safe_json": {"()": "apps.core.observability.SafeJsonFormatter"}},
    "handlers": {"operations": {"class": "logging.StreamHandler", "formatter": "safe_json"}},
    "loggers": {"mivote.operations": {"handlers": ["operations"], "level": "INFO", "propagate": False}},
}
