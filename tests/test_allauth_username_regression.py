from allauth.account.forms import SignupForm as AccountSignupForm
from allauth.socialaccount.forms import SignupForm as SocialSignupForm
from allauth.socialaccount.models import SocialAccount, SocialLogin
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase


class AllauthUsernameRegressionTests(SimpleTestCase):
    def test_email_only_user_model_and_allauth_mapping(self):
        user_model = get_user_model()
        self.assertEqual(user_model.USERNAME_FIELD, "email")
        self.assertEqual(user_model._meta.get_field("email").name, "email")
        self.assertFalse(any(field.name == "username" for field in user_model._meta.fields))
        self.assertIsNone(settings.ACCOUNT_USER_MODEL_USERNAME_FIELD)
        self.assertEqual(settings.ACCOUNT_USER_MODEL_EMAIL_FIELD, "email")

    def test_conventional_signup_form_initializes_without_username(self):
        form = AccountSignupForm()
        self.assertIn("email", form.fields)
        self.assertNotIn("username", form.fields)

    def test_social_signup_form_initializes_without_username(self):
        user = get_user_model()(email="social@example.test")
        sociallogin = SocialLogin(user=user, account=SocialAccount(provider="google"))
        form = SocialSignupForm(sociallogin=sociallogin)
        self.assertIn("email", form.fields)
        self.assertNotIn("username", form.fields)
        self.assertEqual(form.initial["email"], "social@example.test")
