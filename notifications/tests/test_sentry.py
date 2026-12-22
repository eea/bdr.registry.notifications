from unittest.mock import patch

from django.test import SimpleTestCase

from notifications import sentry


class ScrubTests(SimpleTestCase):
    def test_nested_sensitive_keys(self):
        event = {
            "request": {
                "headers": {"Authorization": "Bearer x", "Accept": "text/html"},
                "data": [{"password": "p", "email": "a@b.c", "name": "n"}],
            },
            "level": 40,
        }
        scrubbed = sentry.scrub_event(event, {})
        self.assertEqual(scrubbed["request"]["headers"]["Authorization"], "[Filtered]")
        self.assertEqual(scrubbed["request"]["headers"]["Accept"], "text/html")
        data = scrubbed["request"]["data"][0]
        self.assertEqual(data["password"], "[Filtered]")
        self.assertEqual(data["email"], "[Filtered]")
        self.assertEqual(data["name"], "n")
        self.assertEqual(scrubbed["level"], 40)

    def test_parameters_inside_text(self):
        text = "<WSGIRequest: GET '/fetch/?token=abc&page=2'>"
        self.assertEqual(
            sentry.scrub(text), "<WSGIRequest: GET '/fetch/?token=[Filtered]&page=2'>"
        )

    def test_data_collection(self):
        config = sentry.data_collection()
        self.assertFalse(config["user_info"])
        self.assertEqual(config["cookies"], {"mode": "off"})
        self.assertEqual(config["http_bodies"], [])
        self.assertEqual(config["url_query_params"], {"mode": "off"})
        self.assertFalse(config["database_query_data"])
        self.assertIn("email", config["stack_frame_variables"]["terms"])


class InitTests(SimpleTestCase):
    @patch("sentry_sdk.init")
    def test_no_dsn_no_sentry(self, init):
        sentry.init_sentry("")
        init.assert_not_called()

    @patch("sentry_sdk.init")
    def test_init(self, init):
        sentry.init_sentry("https://k@sentry.example.org/1", "staging")
        kwargs = init.call_args.kwargs
        self.assertEqual(kwargs["dsn"], "https://k@sentry.example.org/1")
        self.assertEqual(kwargs["environment"], "staging")
        self.assertIs(kwargs["before_send"], sentry.scrub_event)
        self.assertEqual(kwargs["data_collection"], sentry.data_collection())
