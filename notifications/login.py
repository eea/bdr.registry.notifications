import logging

from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import LoginView
from django.core.exceptions import ValidationError

from notifications import ratelimit

logger = logging.getLogger(__name__)

SCOPE = "login"


class RateLimitedAuthenticationForm(AuthenticationForm):
    """Refuses to check the password (against LDAP) once a username had
    LOGIN_FAILURES_LIMIT failed logins in the last RATELIMIT_WINDOW seconds."""

    error_messages = dict(
        AuthenticationForm.error_messages,
        rate_limited="Too many failed login attempts. Please try again later.",
    )

    rate_limited = False

    def clean(self):
        username = self.cleaned_data.get("username") or ""
        if ratelimit.is_limited(SCOPE, username, settings.LOGIN_FAILURES_LIMIT):
            self.rate_limited = True
            logger.warning("Login refused, too many failed attempts: %s", username)
            raise ValidationError(
                self.error_messages["rate_limited"], code="rate_limited"
            )
        try:
            cleaned_data = super().clean()
        except ValidationError:
            if username:
                ratelimit.hit(SCOPE, username)
            raise
        ratelimit.reset(SCOPE, username)
        return cleaned_data


class RateLimitedLoginView(LoginView):
    form_class = RateLimitedAuthenticationForm
    template_name = "notifications/login.html"
