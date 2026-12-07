from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.core.exceptions import ImmediateHttpResponse
from django.contrib import messages
from django.shortcuts import redirect


class MiVoteSocialAccountAdapter(DefaultSocialAccountAdapter):
    def pre_social_login(self, request, sociallogin):
        # Um provedor não pode reativar uma conta local ou vinculá-la por e-mail.
        if sociallogin.is_existing and not sociallogin.user.is_active:
            messages.error(request, "Esta conta está desativada.")
            raise ImmediateHttpResponse(redirect("account_login"))

    def is_auto_signup_allowed(self, request, sociallogin):
        # Auto cadastro só para uma identidade cuja propriedade do e-mail foi
        # confirmada pelo provedor. O Allauth ainda verifica unicidade de e-mail.
        return bool(
            not sociallogin.is_existing
            and sociallogin.email_addresses
            and sociallogin.email_addresses[0].verified
            and sociallogin.email_addresses[0].email.casefold() == sociallogin.user.email.casefold()
            and super().is_auto_signup_allowed(request, sociallogin)
        )
