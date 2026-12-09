from django.conf import settings


def access_options(request):
    return {
        "presenter_signup_open": getattr(settings, "MIVOTE_PRESENTER_SIGNUP_OPEN", True),
        "google_login_enabled": getattr(settings, "MIVOTE_GOOGLE_LOGIN_ENABLED", True),
    }
