import json
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from notifications.layout import layout_context_processor
from notifications.models import Cycle, CycleEmailTemplate, Stage
from notifications.tests.base import factories
from notifications.tests.base.base import BaseTest
from notifications.views import handler500


class LogoutTests(BaseTest):
    url = reverse("notifications:accounts:logout")

    def test_get_only_asks(self):
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'method="post"')
        # still logged in
        resp = self.client.get(reverse("notifications:dashboard"))
        self.assertEqual(resp.status_code, 200)

    def test_post_logs_out(self):
        resp = self.client.post(self.url)
        self.assertRedirects(
            resp, reverse("notifications:dashboard"), fetch_redirect_response=False
        )
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_get_when_logged_out(self):
        self.client.logout()
        self.assertContains(self.client.get(self.url), "not logged in")

    def test_other_methods(self):
        self.assertEqual(self.client.put(self.url).status_code, 405)

    @override_settings(USE_ZOPE_LOGIN=False)
    def test_layout_has_a_logout_form(self):
        resp = self.client.get(reverse("notifications:dashboard"))
        self.assertContains(resp, 'class="logout-form" method="post"')


class ErrorPageTests(TestCase):
    def test_handler500(self):
        request = RequestFactory().get("/")
        resp = handler500(request)
        self.assertEqual(resp.status_code, 500)
        self.assertIn(b"Internal Server Error", resp.content)

    def test_handler500_missing_template(self):
        resp = handler500(RequestFactory().get("/"), template_name="missing.html")
        self.assertEqual(resp.status_code, 500)
        self.assertIn(b"Server Error (500)", resp.content)

    def test_crashme(self):
        url = reverse("notifications:crashme")
        user = User.objects.create_user("plain")
        self.client.force_login(user)
        self.assertContains(self.client.get(url), "Must be administrator")
        admin = User.objects.create_superuser("root", password="x")
        self.client.force_login(admin)
        self.client.raise_request_exception = True
        with self.assertRaises(RuntimeError):
            self.client.get(url)


class LayoutTests(TestCase):
    def test_layouts(self):
        with override_settings(USE_ZOPE_LAYOUT=True):
            self.assertEqual(
                layout_context_processor(None)["layout_template"],
                "notifications/base_zope.html",
            )
        with override_settings(USE_ZOPE_LAYOUT=False):
            self.assertEqual(
                layout_context_processor(None)["layout_template"],
                "notifications/base.html",
            )

    @override_settings(USE_ZOPE_LAYOUT=False)
    def test_plain_layout_page(self):
        user = factories.UserFactory(is_staff=True)
        self.client.force_login(user)
        resp = self.client.get(reverse("notifications:dashboard"))
        self.assertContains(resp, "BDR Registry Notifications")

    @override_settings(USE_ZOPE_LOGIN=True, BDR_SERVER_URL="https://bdr.example.org/")
    def test_zope_login_redirect(self):
        resp = self.client.get(reverse("notifications:dashboard"))
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(
            resp["Location"].startswith(
                "https://bdr.example.org/Login/ldap_login?came_from="
            )
        )


class RecipientJsonTests(BaseTest):
    def setUp(self):
        super().setUp()
        self.prepare_email_testing()
        self.url = reverse(
            "notifications:template:json", kwargs={"pk": self.cycle_template.pk}
        )

    def post(self, **data):
        params = {
            "order[0][column]": "1",
            "order[0][dir]": "asc",
            "start": "0",
            "length": "10",
            "filtered_companies[]": [self.company.pk],
        }
        params.update(data)
        return self.client.post(self.url, params)

    def test_rows(self):
        resp = self.post()
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["recordsTotal"], 3)
        self.assertEqual(len(data["data"]), 3)

    def test_paging_and_all(self):
        self.assertEqual(len(self.post(length="2").json()["data"]), 2)
        self.assertEqual(len(self.post(start="2", length="2").json()["data"]), 1)
        self.assertEqual(len(self.post(length="-1").json()["data"]), 3)

    def test_descending_and_ecr_group(self):
        self.assertEqual(self.post(**{"order[0][dir]": "desc"}).status_code, 200)
        self.group.code = "ods"
        self.group.save()
        # ECR companies are listed once they passed the registry checks
        self.assertEqual(self.post().json()["recordsTotal"], 0)
        self.company.check_passed = True
        self.company.save()
        resp = self.post(**{"order[0][column]": "0"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["recordsTotal"], 3)

    def test_bad_parameters(self):
        for data in (
            {"order[0][column]": "x"},
            {"order[0][column]": "9"},
            {"order[0][column]": "-1"},
            {"start": "-1"},
            {"start": "a"},
            {"length": "-2"},
        ):
            with self.subTest(data=data):
                self.assertEqual(self.post(**data).status_code, 400)

    def test_unknown_template(self):
        url = reverse("notifications:template:json", kwargs={"pk": 999999})
        self.assertEqual(self.client.post(url).status_code, 404)

    def test_get_is_not_allowed(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)


class TriggerPageTests(BaseTest):
    def setUp(self):
        super().setUp()
        self.prepare_email_testing()
        self.company.external_id = "C1"
        self.company.save()
        self.url = reverse(
            "notifications:template:trigger", kwargs={"pk": self.cycle_template.pk}
        )

    def test_unknown_template(self):
        url = reverse("notifications:template:trigger", kwargs={"pk": 999999})
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {}).status_code, 404)

    def test_csv_filter(self):
        csv_file = SimpleUploadedFile("ids.csv", b"\xef\xbb\xbfC1\nMISSING\n\n")
        resp = self.client.post(self.url, {"csv_file": csv_file})
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.context["companies_filtered"])
        self.assertEqual(resp.context["not_found_companies"], ["MISSING"])
        self.assertEqual(list(resp.context["companies"]), [self.company])
        self.assertEqual(resp.context["no_of_emails"], 3)

    def test_csv_not_utf8(self):
        csv_file = SimpleUploadedFile("ids.csv", b"\xff\xfe\x00bad")
        resp = self.client.post(self.url, {"csv_file": csv_file})
        self.assertEqual(resp.status_code, 400)

    def test_sent_template_lists_the_notified_companies(self):
        self.client.post(self.url, {"recipients": json.dumps([self.company.pk])})
        self.cycle_template.refresh_from_db()
        self.assertEqual(self.cycle_template.status, CycleEmailTemplate.SENT)
        self.assertEqual(len(mail.outbox), 3)
        resp = self.client.get(self.url)
        self.assertEqual(list(resp.context["companies"]), [self.company] * 3)
        self.assertContains(resp, "already sent")


class TestPageTests(BaseTest):
    def test_company_without_contacts(self):
        group = factories.CompaniesGroupFactory(code="vans")
        template = factories.CycleEmailTemplateFactory(group=group, body_html="Hi")
        factories.CompanyFactory(group=group, name="Lonely")
        url = reverse("notifications:template:test", kwargs={"pk": template.pk})
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("no active contacts", resp.context["info"])

    def test_no_company(self):
        template = factories.CycleEmailTemplateFactory(body_html="Hi")
        url = reverse("notifications:template:test", kwargs={"pk": template.pk})
        self.assertContains(self.client.get(url), "does not provide any company")

    def test_sent_template_cannot_be_tested(self):
        template = factories.CycleEmailTemplateFactory(
            body_html="Hi", status=CycleEmailTemplate.SENT
        )
        url = reverse("notifications:template:test", kwargs={"pk": template.pk})
        self.assertEqual(self.client.get(url).status_code, 403)


class EditPageTests(BaseTest):
    def setUp(self):
        super().setUp()
        self.template = factories.CycleEmailTemplateFactory(body_html="Current")
        self.url = reverse(
            "notifications:template:edit", kwargs={"pk": self.template.pk}
        )

    def test_reuse_an_old_template(self):
        old = factories.CycleEmailTemplateFactory(
            subject="Old subject",
            body_html="<p style='color:red'>Old</p>",
            stage=factories.StageFactory(cycle=factories.CycleFactory(year=2001)),
        )
        resp = self.client.get(self.url, {"old_template": old.pk})
        self.assertEqual(resp.context["form"].initial["subject"], "Old subject")
        # the staff's HTML is kept exactly as written
        self.assertEqual(
            resp.context["form"].initial["body_html"], "<p style='color:red'>Old</p>"
        )

    def test_bad_old_template(self):
        for value in ("abc", "999999", ""):
            with self.subTest(value=value):
                resp = self.client.get(self.url, {"old_template": value})
                self.assertEqual(resp.status_code, 200)
                # the template's own values
                self.assertEqual(resp.context["form"].initial["body_html"], "Current")

    def test_sent_template_cannot_be_edited(self):
        self.template.status = CycleEmailTemplate.SENT
        self.template.save()
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_body_is_saved_as_written(self):
        body = (
            '<p class="x" style="font-weight:bold">Dear {CONTACT}</p>'
            "<table><tr><td>1</td></tr></table>"
        )
        self.client.post(self.url, {"subject": "S", "body_html": body})
        self.template.refresh_from_db()
        self.assertEqual(self.template.body_html, body)


class StageTests(BaseTest):
    def test_add_stage_creates_the_templates(self):
        cycle = factories.CycleFactory(year=2030)
        groups = [factories.CompaniesGroupFactory() for _ in range(2)]
        url = reverse("notifications:cycle:stage_add", kwargs={"pk": cycle.pk})
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["cycle"], cycle)
        resp = self.client.post(url, {"title": "Reminder"})
        self.assertRedirects(
            resp, reverse("notifications:cycle:view", kwargs={"pk": cycle.pk})
        )
        stage = Stage.objects.get(cycle=cycle, title="Reminder")
        self.assertEqual(
            set(stage.templates.values_list("group", flat=True)),
            {group.pk for group in groups},
        )

    def test_unknown_cycle(self):
        url = reverse("notifications:cycle:stage_add", kwargs={"pk": 999999})
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {"title": "x"}).status_code, 404)

    def test_cycle_add_page(self):
        resp = self.client.get(reverse("notifications:cycle:add"))
        self.assertContains(resp, "Add Reporting cycle")


class PersonsPagingTests(BaseTest):
    def test_page_numbers(self):
        url = reverse("notifications:persons")
        for page in ("abc", "999"):
            with self.subTest(page=page):
                resp = self.client.get(url, {"page_bdr": page, "page_ecr": page})
                self.assertEqual(resp.status_code, 200)


class SideMenuTests(BaseTest):
    @override_settings(USE_SIDEMENU=True, BDR_SIDEMENU_URL="https://bdr.example.org/m")
    @patch("notifications.templatetags.notifications_extras.requests.get")
    def test_side_menu(self, get):
        get.return_value.status_code = 200
        get.return_value.text = "<ul><li>Menu from BDR</li></ul>"
        with patch.dict("os.environ", {"USE_SIDEMENU": "True"}):
            resp = self.client.get(reverse("notifications:dashboard"))
        self.assertContains(resp, "<li>Menu from BDR</li>", html=True)
        self.assertEqual(get.call_args.kwargs["timeout"], 10)


class AdminTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser("root", password="x"))
        template = factories.CycleEmailTemplateFactory(
            body_html="Hi",
            stage=factories.StageFactory(cycle=factories.CycleFactory(year=2001)),
        )
        company = factories.CompanyFactory(group=template.group)
        person = factories.PersonFactory()
        factories.PersonCompanyFactory(person=person, company=company)
        self.notification = template.emails.create(
            subject="s",
            email="a@example.org",
            body_html="b",
            person=person,
            company=company,
        )

    def test_changelists(self):
        for model in (
            "stage",
            "companiesgroup",
            "company",
            "person",
            "cycle",
            "cycleemailtemplate",
            "cyclenotification",
        ):
            with self.subTest(model=model):
                url = reverse("admin:notifications_{}_changelist".format(model))
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_notification_is_read_only(self):
        url = reverse(
            "admin:notifications_cyclenotification_change",
            args=[self.notification.pk],
        )
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("subject", resp.context["adminform"].form.fields)
        add = reverse("admin:notifications_cyclenotification_add")
        self.assertEqual(self.client.get(add).status_code, 403)

    def test_cycle_add(self):
        factories.CompaniesGroupFactory()
        resp = self.client.post(
            reverse("admin:notifications_cycle_add"), {"closing_date": "2031-01-01"}
        )
        self.assertEqual(resp.status_code, 302)
        cycle = Cycle.objects.exclude(year=2001).get()
        self.assertEqual(str(cycle.closing_date), "2031-01-01")

    @override_settings(ALLOW_EDITING_COMPANIES=False)
    def test_companies_are_read_from_the_registries(self):
        for model in ("company", "person"):
            url = reverse("admin:notifications_{}_add".format(model))
            self.assertEqual(self.client.get(url).status_code, 403)


class CommandTests(TestCase):
    @patch("notifications.management.commands.fetch_all.call_command")
    def test_fetch_all(self, call_command):
        from django.core.management import call_command as run

        run("fetch_all")
        self.assertEqual(
            [call.args[0] for call in call_command.call_args_list],
            ["fetch_bdr", "fetch_ecr"],
        )

    def test_create_test_companies(self):
        from django.core.management import call_command

        from notifications.models import Company, PersonCompany

        call_command("create_test_companies", companies=2, people=2)
        groups = Company.objects.really_all().values("group").distinct().count()
        self.assertEqual(Company.objects.really_all().count(), 2 * groups)
        self.assertEqual(PersonCompany.objects.count(), 4 * groups)
        # a second run skips what exists
        call_command("create_test_companies", companies=2, people=2)
        self.assertEqual(Company.objects.really_all().count(), 2 * groups)
