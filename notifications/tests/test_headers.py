import re

from django.conf import settings
from django.test import TestCase, override_settings
from django.urls import reverse

from notifications.security import dsn_origin, sentry_csp_report_uri
from notifications.tests.base import factories
from notifications.tests.base.base import BaseTest

NONCE = re.compile(r"'nonce-([^']+)'")


class SecurityHeadersTests(BaseTest):
    def test_page_headers(self):
        resp = self.client.get(reverse("notifications:dashboard"))
        self.assertEqual(resp.status_code, 200)
        csp = resp["Content-Security-Policy"]
        self.assertIn("default-src 'self'", csp)
        self.assertIn("object-src 'none'", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertNotIn("'unsafe-inline'", csp.split("script-src")[1].split(";")[0])
        self.assertEqual(resp["Cache-Control"], "no-store")
        self.assertIn("camera=()", resp["Permissions-Policy"])
        self.assertEqual(resp["X-Content-Type-Options"], "nosniff")

    def test_inline_scripts_carry_the_nonce(self):
        # companies.html has an inline script (Zope layout, the default)
        factories.CompaniesGroupFactory(code="ods", title="ODS")
        resp = self.client.get(reverse("notifications:companies"))
        nonce = NONCE.search(resp["Content-Security-Policy"]).group(1)
        html = resp.content.decode()
        inline = re.findall(r"<script(?![^>]*\bsrc=)([^>]*)>", html)
        self.assertTrue(inline)
        for attributes in inline:
            self.assertIn('nonce="{}"'.format(nonce), attributes)
        # no javascript: links, the policy would block them
        self.assertNotIn("javascript:", html)

    def test_nonce_changes_per_request(self):
        # the policy has a nonce on pages that use it (inline scripts)
        factories.CompaniesGroupFactory(code="ods", title="ODS")
        url = reverse("notifications:companies")
        first = NONCE.search(self.client.get(url)["Content-Security-Policy"])
        second = NONCE.search(self.client.get(url)["Content-Security-Policy"])
        self.assertNotEqual(first.group(1), second.group(1))

    def test_json_is_not_marked_no_store_by_the_middleware(self):
        resp = self.client.get(reverse("notifications:editor_upload"))
        self.assertEqual(resp.status_code, 403)
        self.assertNotIn("Cache-Control", resp)

    def test_nul_byte_is_a_bad_request(self):
        url = reverse("notifications:dashboard")
        self.assertEqual(self.client.get(url, {"q": "a\x00b"}).status_code, 400)
        self.assertEqual(self.client.get(url, {"a\x00": "b"}).status_code, 400)
        self.assertEqual(
            self.client.post(
                url, "q=%00", content_type="application/x-www-form-urlencoded"
            ).status_code,
            400,
        )
        self.assertEqual(self.client.get(url + "%00").status_code, 400)

    def test_csrf_cookie_is_http_only(self):
        self.assertTrue(settings.CSRF_COOKIE_HTTPONLY)
        resp = self.client.get(reverse("notifications:accounts:login"))
        self.assertTrue(resp.cookies["csrftoken"]["httponly"])

    def test_session_lifetime(self):
        self.assertEqual(settings.SESSION_COOKIE_AGE, 12 * 60 * 60)


class HealthzHeadersTests(TestCase):
    def test_healthz_is_answered_first(self):
        resp = self.client.get("/healthz")
        self.assertEqual(resp.content, b"ok")


class SentryOriginTests(TestCase):
    DSN = "https://abc123@sentry.example.org/42"

    def test_origin(self):
        self.assertEqual(dsn_origin(self.DSN), "https://sentry.example.org")
        self.assertEqual(
            dsn_origin("http://k@sentry.example.org:9000/1"),
            "http://sentry.example.org:9000",
        )
        self.assertIsNone(dsn_origin(""))
        self.assertIsNone(dsn_origin(None))
        self.assertIsNone(dsn_origin("not a dsn"))
        self.assertIsNone(dsn_origin("http://[::1"))

    def test_report_uri(self):
        self.assertEqual(
            sentry_csp_report_uri(self.DSN),
            "https://sentry.example.org/api/42/security/?sentry_key=abc123",
        )
        self.assertEqual(
            sentry_csp_report_uri("https://k@sentry.example.org:9000/7"),
            "https://sentry.example.org:9000/api/7/security/?sentry_key=k",
        )
        self.assertIsNone(sentry_csp_report_uri("https://sentry.example.org/42"))
        self.assertIsNone(sentry_csp_report_uri(""))
        self.assertIsNone(sentry_csp_report_uri("http://[::1"))


class ReportOnlyTests(BaseTest):
    @override_settings(
        SECURE_CSP={}, SECURE_CSP_REPORT_ONLY={"default-src": ["'self'"]}
    )
    def test_report_only(self):
        resp = self.client.get(reverse("notifications:dashboard"))
        self.assertNotIn("Content-Security-Policy", resp)
        self.assertEqual(
            resp["Content-Security-Policy-Report-Only"], "default-src 'self'"
        )
