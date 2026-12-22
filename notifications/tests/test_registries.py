from unittest.mock import MagicMock, patch

import requests
from django.test import SimpleTestCase, override_settings

from notifications.registries import (
    BaseRegistry,
    BDRRegistry,
    EuropeanCacheRegistry,
)


def response(status=200, data=None):
    resp = MagicMock(status_code=status)
    resp.__bool__.return_value = status < 400
    resp.json.return_value = data
    return resp


@override_settings(
    BDR_REGISTRY_URL="https://bdr.example.org",
    BDR_REGISTRY_TOKEN="bdr-token",
    ECR_REGISTRY_URL="https://ecr.example.org",
    ECR_REGISTRY_TOKEN="ecr-token",
    ECR_COMPANY_PATH="/undertaking/[domain]/list",
    ECR_DOMAINS=["FGAS", "ODS"],
)
class RegistryTests(SimpleTestCase):
    def test_base(self):
        registry = BaseRegistry("Name", "https://x.example.org")
        self.assertEqual(str(registry), "Name @ https://x.example.org")
        self.assertEqual(repr(registry), "notifications.registries.BaseRegistry")
        self.assertEqual(registry.get_url("/a"), "https://x.example.org/a")

    @patch("notifications.registries.requests.get")
    def test_bdr_sends_the_token(self, get):
        get.return_value = response(data=[{"name": "c"}])
        self.assertEqual(BDRRegistry().get_companies(), [{"name": "c"}])
        args, kwargs = get.call_args
        self.assertTrue(args[0].startswith("https://bdr.example.org"))
        self.assertEqual(kwargs["headers"], {"Authorization": "bdr-token"})
        self.assertTrue(kwargs["verify"])
        self.assertEqual(kwargs["timeout"], 500)

        get.return_value = response(data=[{"userid": "p"}])
        self.assertEqual(BDRRegistry().get_persons(), [{"userid": "p"}])

    @patch("notifications.registries.requests.get")
    def test_errors_return_nothing(self, get):
        get.side_effect = requests.ConnectionError("down")
        with self.assertLogs("notifications.registries", "WARNING"):
            self.assertEqual(BDRRegistry().get_companies(), [])
            self.assertEqual(BDRRegistry().get_persons(), [])
            self.assertEqual(EuropeanCacheRegistry().get_companies(), [])
            self.assertEqual(EuropeanCacheRegistry().get_persons(), [])

        get.side_effect = None
        get.return_value = response(status=500)
        with self.assertLogs("notifications.registries", "WARNING") as logs:
            self.assertEqual(BDRRegistry().get_companies(), [])
        self.assertIn("500", logs.output[0])

    @patch("notifications.registries.requests.get")
    def test_ecr_companies_of_every_domain(self, get):
        get.side_effect = [response(data=[{"id": 1}]), response(data=[{"id": 2}])]
        self.assertEqual(
            EuropeanCacheRegistry().get_companies(), [{"id": 1}, {"id": 2}]
        )
        urls = [call.args[0] for call in get.call_args_list]
        self.assertEqual(
            urls,
            [
                "https://ecr.example.org/undertaking/FGAS/list",
                "https://ecr.example.org/undertaking/ODS/list",
            ],
        )
        self.assertEqual(
            get.call_args.kwargs["headers"], {"Authorization": "ecr-token"}
        )

        get.side_effect = None
        get.return_value = response(data=[{"username": "u"}])
        self.assertEqual(EuropeanCacheRegistry().get_persons(), [{"username": "u"}])

    @patch("notifications.registries.requests.post")
    def test_post(self, post):
        post.return_value = response(data={})
        BaseRegistry("Name", "https://x.example.org").do_request("/a", method="post")
        post.assert_called_once()
