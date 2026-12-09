import json
from unittest.mock import patch

from django.core import mail
from django.test import Client, TestCase
from django.urls import reverse

from notifications.forms import format_body, format_subject
from notifications.models import CycleEmailTemplate, CycleNotification
from notifications.tests.base import factories
from notifications.tests.base.base import BaseTest

PAYLOAD = '<img src=x onerror="alert(1)">'


class AnonymousAccessTests(TestCase):
    """VG-006, VG-007: the recipient list and the sending are staff only."""

    def setUp(self):
        self.group = factories.CompaniesGroupFactory(code="vans")
        self.template = factories.CycleEmailTemplateFactory(
            body_html="Hello {CONTACT}", group=self.group
        )
        self.company = factories.CompanyFactory(group=self.group)
        person = factories.PersonFactory()
        factories.PersonCompanyFactory(person=person, company=self.company)

    def test_recipient_json_is_refused(self):
        url = reverse("notifications:template:json", kwargs={"pk": self.template.pk})
        resp = Client().post(url, {"order[0][column]": "0", "order[0][dir]": "asc"})
        self.assertEqual(resp.status_code, 403)

    def test_trigger_is_refused_and_nothing_is_sent(self):
        url = reverse("notifications:template:trigger", kwargs={"pk": self.template.pk})
        for data in ({"recipients": json.dumps([self.company.pk])}, {}):
            resp = Client().post(url, data)
            self.assertIn(resp.status_code, (302, 403))
        self.assertEqual(len(mail.outbox), 0)
        self.assertFalse(CycleNotification.objects.exists())
        self.template.refresh_from_db()
        self.assertEqual(self.template.status, CycleEmailTemplate.DRAFT)

    def test_trigger_page_needs_login(self):
        url = reverse("notifications:template:trigger", kwargs={"pk": self.template.pk})
        self.assertEqual(Client().get(url).status_code, 302)


class TriggerRecipientsTests(BaseTest):
    """VG-007: only companies of the template's group, and only once."""

    def setUp(self):
        super().setUp()
        self.prepare_email_testing()
        self.other_company = factories.CompanyFactory(
            group=factories.CompaniesGroupFactory(code="cars")
        )
        factories.PersonCompanyFactory(
            person=factories.PersonFactory(), company=self.other_company
        )
        self.url = reverse(
            "notifications:template:trigger", kwargs={"pk": self.cycle_template.pk}
        )

    def test_companies_of_another_group_are_ignored(self):
        recipients = json.dumps([self.company.pk, self.other_company.pk])
        self.client.post(self.url, {"recipients": recipients})
        notified = set(CycleNotification.objects.values_list("company", flat=True))
        self.assertEqual(notified, {self.company.pk})

    def test_sent_template_cannot_be_sent_again(self):
        self.cycle_template.status = CycleEmailTemplate.SENT
        self.cycle_template.save()
        resp = self.client.post(self.url, {"recipients": json.dumps([self.company.pk])})
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(len(mail.outbox), 0)

    def test_invalid_recipients_are_a_bad_request(self):
        resp = self.client.post(self.url, {"recipients": "not json"})
        self.assertEqual(resp.status_code, 400)


class RecipientTableEscapingTests(BaseTest):
    """VG-011: the registry values are text in the recipient table."""

    def test_names_are_escaped(self):
        self.prepare_email_testing()
        person = self.persons[0]
        person.name = PAYLOAD
        person.save()
        url = reverse(
            "notifications:template:json", kwargs={"pk": self.cycle_template.pk}
        )
        resp = self.client.post(
            url,
            {
                "order[0][column]": "2",
                "order[0][dir]": "asc",
                "length": "100",
                "filtered_companies[]": [self.company.pk],
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = json.dumps(resp.json()["data"])
        self.assertNotIn("<img", body)
        self.assertIn("&lt;img", body)


class ParameterEscapingTests(BaseTest):
    """VG-017: {CONTACT}, {COMPANY}... are text in the HTML e-mail."""

    def setUp(self):
        super().setUp()
        self.prepare_email_testing()
        self.company.name = PAYLOAD
        self.company.save()
        self.person = self.persons[0]

    def test_body_escapes_the_values(self):
        body = format_body(self.cycle_template, self.person, self.company)
        self.assertNotIn("<img", body)
        self.assertIn("&lt;img", body)

    def test_subject_keeps_plain_text(self):
        self.cycle_template.subject = "For {COMPANY}"
        self.assertEqual(
            format_subject(self.cycle_template, self.person, self.company),
            "For " + PAYLOAD,
        )

    def test_closing_date_parameter(self):
        self.cycle_template.body_html = "Until {CLOSING_DATE}"
        body = format_body(self.cycle_template, self.person, self.company)
        expected = self.cycle_template.stage.cycle.closing_date.strftime("%d %B %Y")
        self.assertEqual(body, "Until " + expected)

    def test_sent_email_escapes_the_values(self):
        url = reverse(
            "notifications:template:trigger", kwargs={"pk": self.cycle_template.pk}
        )
        self.client.post(url, {"recipients": json.dumps([self.company.pk])})
        self.assertTrue(mail.outbox)
        for message in mail.outbox:
            html = message.alternatives[0][0]
            self.assertNotIn("<img", html)

    def test_preview_escapes_the_values(self):
        self.cycle_template.subject = "For {COMPANY}"
        self.cycle_template.save()
        url = reverse(
            "notifications:template:test", kwargs={"pk": self.cycle_template.pk}
        )
        resp = self.client.get(
            url, {"company_name": self.company.name, "person_name": self.person.name}
        )
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, "<img src=x")


class SecureCookieTests(TestCase):
    """VG-021: without DEBUG the session and CSRF cookies are Secure."""

    def test_cookies_are_secure_by_default(self):
        import importlib
        import os

        from bdr import settings as settings_module

        try:
            env = {"DEBUG": "False", "SECRET_KEY": "test-secret"}
            with patch.dict(os.environ, env), patch(
                "sys.argv", ["manage.py", "runserver"]
            ):
                fresh = importlib.reload(settings_module)
                self.assertTrue(fresh.SESSION_COOKIE_SECURE)
                self.assertTrue(fresh.CSRF_COOKIE_SECURE)
        finally:
            importlib.reload(settings_module)


class MissingSecretKeyTests(TestCase):
    """No default SECRET_KEY outside DEBUG: the app refuses to start."""

    def test_missing_secret_key_is_refused(self):
        import importlib
        import os

        from django.core.exceptions import ImproperlyConfigured

        from bdr import settings as settings_module

        environ = {k: v for k, v in os.environ.items() if k != "SECRET_KEY"}
        environ["DEBUG"] = "False"
        try:
            with patch.dict(os.environ, environ, clear=True), patch(
                "sys.argv", ["manage.py", "runserver"]
            ):
                with self.assertRaises(ImproperlyConfigured):
                    importlib.reload(settings_module)
        finally:
            importlib.reload(settings_module)


@patch("notifications.views.fetch.call_command")
class FetchTokenTests(TestCase):
    """/fetch/ needs the configured token and refuses when there is none."""

    url = "/fetch/"

    def test_no_token_configured_refuses_everything(self, call_command):
        from django.test import override_settings

        with override_settings(NOTIFICATIONS_TOKEN=None):
            for header in ("Bearer None", "Bearer ", ""):
                resp = self.client.get(self.url, HTTP_AUTHORIZATION=header)
                self.assertEqual(resp.status_code, 403)
        call_command.assert_not_called()

    def test_token(self, call_command):
        from django.test import override_settings

        call_command.return_value = None
        with override_settings(NOTIFICATIONS_TOKEN="s3cret"):
            bad = self.client.get(self.url, HTTP_AUTHORIZATION="Bearer wrong")
            good = self.client.get(self.url, HTTP_AUTHORIZATION="Bearer s3cret")
        self.assertEqual(bad.status_code, 403)
        self.assertEqual(good.status_code, 200)


class LoginRateLimitTests(TestCase):
    """Failed logins are limited per username."""

    def setUp(self):
        from django.core.cache import caches

        caches["ratelimit"].clear()
        self.user = factories.UserFactory(username="staff", is_staff=True)
        self.user.set_password("right-password")
        self.user.save()

    def login(self, password):
        return self.client.post(
            reverse("notifications:accounts:login"),
            {"username": "staff", "password": password},
        )

    def test_correct_password_refused_after_too_many_failures(self):
        from django.test import override_settings

        with override_settings(LOGIN_FAILURES_LIMIT=3):
            for _ in range(3):
                self.assertEqual(self.login("wrong").status_code, 200)
            resp = self.login("right-password")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Too many failed login attempts")

    def test_successful_login(self):
        self.login("wrong")
        self.assertEqual(self.login("right-password").status_code, 302)


class SmallFixesTests(TestCase):
    def test_healthz(self):
        resp = self.client.get("/healthz", HTTP_HOST="not-an-allowed-host")
        self.assertEqual(resp.status_code, 200)

    def test_frame_request_has_timeout_and_verifies_tls(self):
        from django.test import RequestFactory, override_settings

        from notifications.frame_middleware import UserMiddleware

        request = RequestFactory().get("/")
        frame = override_settings(
            FRAME_URL="https://frame.example/", FRAME_VERIFY_SSL=True, FRAME_TIMEOUT=10
        )
        with frame, patch(
            "notifications.frame_middleware.requests.get"
        ) as get, patch(
            "notifications.frame_middleware.middleware.get_current_request",
            return_value=request,
        ):
            get.return_value.json.return_value = {"user_id": None}
            UserMiddleware(lambda r: None)._fetch_data()
        self.assertTrue(get.call_args.kwargs["verify"])
        self.assertEqual(get.call_args.kwargs["timeout"], 10)

    def test_side_menu_failure_is_not_a_crash(self):
        import requests

        from notifications.templatetags.notifications_extras import get_sidebar

        with patch(
            "notifications.templatetags.notifications_extras.requests.get",
            side_effect=requests.ConnectionError,
        ):
            self.assertEqual(get_sidebar(factories.UserFactory()), "")


class TemplateEditorTests(BaseTest):
    """The template body is edited with CKEditor 5, without file uploads."""

    def test_edit_page_uses_ckeditor5(self):
        template = factories.CycleEmailTemplateFactory(
            body_html='<p style="text-align:center">Hello {CONTACT}</p>'
        )
        url = reverse("notifications:template:edit", kwargs={"pk": template.pk})
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "django_ckeditor_5/dist/bundle.js")
        self.assertContains(resp, reverse("notifications:editor_upload"))
        # the existing HTML is given to the editor as it is
        self.assertContains(resp, "text-align:center")

    def test_uploads_are_refused(self):
        resp = self.client.post(reverse("notifications:editor_upload"))
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(
            Client().post(reverse("notifications:editor_upload")).status_code, 403
        )
