import json
from unittest.mock import patch

from django.core import mail
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from notifications.forms import EMAIL_SENDER, send_emails, template_format_error
from notifications.frame_middleware import UserMiddleware
from notifications.models import CycleEmailTemplate, CycleNotification
from notifications.tests.base import factories
from notifications.tests.base.base import BaseTest


class LineBreakInRegistryValuesTests(TestCase):
    """A company/contact name with a line break used to stop the sending
    (the subject is an e-mail header): nobody got the e-mail."""

    def test_every_company_is_notified(self):
        group = factories.CompaniesGroupFactory(code="vans")
        template = factories.CycleEmailTemplateFactory(
            group=group, subject="Hello {COMPANY}", body_html="Dear {CONTACT}"
        )
        bad = factories.CompanyFactory(group=group, name="Evil\r\nBcc: x@evil.test")
        good = factories.CompanyFactory(group=group, name="Good")
        for company in (bad, good):
            factories.PersonCompanyFactory(
                person=factories.PersonFactory(email="a@b.test"), company=company
            )
        send_emails(EMAIL_SENDER, template, [bad, good])
        self.assertEqual(len(mail.outbox), 2)
        subjects = sorted(message.subject for message in mail.outbox)
        self.assertEqual(subjects, ["Hello Evil Bcc: x@evil.test", "Hello Good"])
        self.assertEqual(CycleNotification.objects.count(), 2)


class TemplateFormatTests(BaseTest):
    def test_format_errors(self):
        self.assertIsNone(template_format_error("Dear {CONTACT}, {{literal}}"))
        self.assertIn("{UNKNOWN}", template_format_error("Dear {UNKNOWN}"))
        self.assertIn("doubled", template_format_error("<style>p {margin:0}</style>"))
        self.assertIn("doubled", template_format_error("a { b"))
        self.assertIsNotNone(template_format_error("{0}"))
        self.assertIsNotNone(template_format_error("{CONTACT.nothing}"))

    def test_edit_refuses_what_cannot_be_sent(self):
        template = factories.CycleEmailTemplateFactory(body_html="Old")
        url = reverse("notifications:template:edit", kwargs={"pk": template.pk})
        resp = self.client.post(
            url, {"subject": "S {NOPE}", "body_html": "<style>p {margin:0}</style>"}
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("subject", resp.context["form"].errors)
        self.assertIn("body_html", resp.context["form"].errors)
        template.refresh_from_db()
        self.assertEqual(template.body_html, "Old")

    def test_doubled_braces_are_saved_as_written(self):
        template = factories.CycleEmailTemplateFactory(body_html="Old")
        url = reverse("notifications:template:edit", kwargs={"pk": template.pk})
        body = "<style>p {{margin:0}}</style><p>Dear {CONTACT}</p>"
        self.client.post(url, {"subject": "S", "body_html": body})
        template.refresh_from_db()
        self.assertEqual(template.body_html, body)

    def test_broken_template_is_not_sent(self):
        self.prepare_email_testing()
        self.cycle_template.body_html = "Dear {UNKNOWN}"
        self.cycle_template.save()
        url = reverse(
            "notifications:template:trigger", kwargs={"pk": self.cycle_template.pk}
        )
        resp = self.client.post(url, {"recipients": json.dumps([self.company.pk])})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(len(mail.outbox), 0)
        self.cycle_template.refresh_from_db()
        self.assertEqual(self.cycle_template.status, CycleEmailTemplate.DRAFT)

    def test_broken_template_test_page(self):
        self.prepare_email_testing()
        self.cycle_template.subject = "Hello {UNKNOWN}"
        self.cycle_template.save()
        url = reverse(
            "notifications:template:test", kwargs={"pk": self.cycle_template.pk}
        )
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("{UNKNOWN}", resp.context["info"])
        resp = self.client.post(
            url,
            {
                "email": "me@example.org",
                "company": self.company.name,
                "contact": self.persons[0].name,
            },
        )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(len(mail.outbox), 0)


class LoginLinkTests(TestCase):
    @override_settings(USE_ZOPE_LOGIN=True, BDR_SERVER_URL="https://bdr.test/")
    def test_came_from_is_encoded(self):
        with patch.dict("os.environ", {"USE_ZOPE_LOGIN": "True"}):
            resp = self.client.get(
                reverse("notifications:accounts:logout"),
                {"x": "1", "came_from": "//evil.test"},
            )
        self.assertContains(
            resp,
            "came_from=%2Faccounts%2Flogout%2F%3Fx%3D1%26came_from%3D%252F%252Fevil",
        )
        self.assertNotContains(resp, "&amp;came_from=//evil.test")

    def test_next_is_encoded(self):
        resp = self.client.get(
            reverse("notifications:accounts:logout"), {"a": "1", "next": "//evil.test"}
        )
        self.assertContains(
            resp, "?next=%2Faccounts%2Flogout%2F%3Fa%3D1%26next%3D%252F%252Fevil"
        )


@override_settings(FRAME_URL="https://frame.test/")
class FrameAnswerTests(TestCase):
    def fetch(self, answer):
        middleware = UserMiddleware(lambda request: None)
        request = RequestFactory().get("/")
        with patch(
            "notifications.frame_middleware.middleware.get_current_request",
            return_value=request,
        ), patch("notifications.frame_middleware.requests.get") as get:
            get.return_value.json.return_value = answer
            return middleware._fetch_data()

    def test_unexpected_answers_are_ignored(self):
        with self.assertLogs("notifications.frame_middleware", "ERROR"):
            self.assertEqual(self.fetch({"user_id": "x"}), {})
            self.assertEqual(self.fetch(["user_id"]), {})
            self.assertEqual(
                self.fetch({"user_id": ["x"], "user_roles": [], "groups": []}), {}
            )

    def test_answer(self):
        answer = {"user_id": "jdoe", "user_roles": ["Manager"], "groups": []}
        data = self.fetch(answer)
        self.assertEqual(data["user_id"], "jdoe")
        self.assertEqual(data["frame_html"], "")

    def test_pages_work_with_a_broken_frame(self):
        with patch("notifications.frame_middleware.requests.get") as get:
            get.return_value.json.return_value = {"unexpected": True}
            with self.assertLogs("notifications.frame_middleware", "ERROR"):
                resp = self.client.get(reverse("notifications:accounts:login"))
        self.assertEqual(resp.status_code, 200)


class NulCheckTests(BaseTest):
    def test_multipart_body_is_left_to_the_view(self):
        # not parsed by the middleware: the view (staff only) handles it
        resp = self.client.post(reverse("notifications:dashboard"), {"q": "a\x00"})
        self.assertEqual(resp.status_code, 405)
