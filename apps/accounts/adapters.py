from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.account.adapter import DefaultAccountAdapter
from django.conf import settings
from allauth.core.exceptions import ImmediateHttpResponse
from django.contrib import messages
from django.shortcuts import redirect
from django.db import transaction

from .models import CustomerProfile


class MiVoteSocialAccountAdapter(DefaultSocialAccountAdapter):
    def is_open_for_signup(self, request, sociallogin):
        return getattr(settings, "MIVOTE_PRESENTER_SIGNUP_OPEN", True) and super().is_open_for_signup(request, sociallogin)

    def pre_social_login(self, request, sociallogin):
        if not getattr(settings, "MIVOTE_GOOGLE_LOGIN_ENABLED", True):
            messages.error(request, "Entrada Google indisponível nesta Beta privada.")
            raise ImmediateHttpResponse(redirect("account_login"))
        # Um provedor não pode reativar uma conta local ou vinculá-la por e-mail.
        if sociallogin.is_existing and not sociallogin.user.is_active:
            messages.error(request, "Esta conta está desativada.")
            raise ImmediateHttpResponse(redirect("account_login"))

    def is_auto_signup_allowed(self, request, sociallogin):
        # Auto cadastro só para uma identidade cuja propriedade do e-mail foi
        # confirmada pelo provedor. O Allauth ainda verifica unicidade de e-mail.
        return bool(
            getattr(settings, "MIVOTE_PRESENTER_SIGNUP_OPEN", True)
            and getattr(settings, "MIVOTE_GOOGLE_LOGIN_ENABLED", True)
            and
            not sociallogin.is_existing
            and sociallogin.email_addresses
            and sociallogin.email_addresses[0].verified
            and sociallogin.email_addresses[0].email.casefold() == sociallogin.user.email.casefold()
            and super().is_auto_signup_allowed(request, sociallogin)
        )

    @transaction.atomic
    def save_user(self, request, sociallogin, form=None):
        user = super().save_user(request, sociallogin, form=form)
        CustomerProfile.objects.get_or_create(user=user)
        return user


class MiVoteAccountAdapter(DefaultAccountAdapter):
    def is_open_for_signup(self, request):
        return getattr(settings, "MIVOTE_PRESENTER_SIGNUP_OPEN", True) and super().is_open_for_signup(request)
