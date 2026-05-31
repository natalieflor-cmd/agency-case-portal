from unittest.mock import patch
from django.test import Client, TestCase, override_settings

import html5lib


class IndexTestCase(TestCase):
    def test_index(self):
        c = Client()
        response = c.get("/")
        self.assertContains(
            response,
            "homepage for case_management",
        )
        assertValidHTML(response.content)


class SentryPiiTestCase(TestCase):
    def test_before_send_strips_user_pii(self):
        from case_management.settings import _sentry_before_send

        event = {
            "user": {
                "id": "42",
                "email": "client@example.com",
                "ip_address": "1.2.3.4",
                "username": "jdoe",
            }
        }
        cleaned = _sentry_before_send(event, {})
        self.assertEqual(cleaned["user"], {"id": "42"})

    def test_before_send_strips_request_pii(self):
        from case_management.settings import _sentry_before_send

        event = {
            "request": {
                "url": "/api/v1/clients",
                "cookies": "sessionid=abc",
                "headers": {
                    "Authorization": "Bearer tok",
                    "Cookie": "sessionid=abc",
                    "X-Forwarded-For": "1.2.3.4",
                    "Content-Type": "application/json",
                },
            }
        }
        cleaned = _sentry_before_send(event, {})
        self.assertNotIn("cookies", cleaned["request"])
        self.assertEqual(
            cleaned["request"]["headers"], {"Content-Type": "application/json"}
        )

    def test_before_send_handles_minimal_event(self):
        from case_management.settings import _sentry_before_send

        event = {"message": "something broke"}
        cleaned = _sentry_before_send(event, {})
        self.assertEqual(cleaned, {"message": "something broke"})


class MatomoContextProcessorTestCase(TestCase):
    @override_settings(MATOMO_ENABLED=False)
    def test_matomo_disabled(self):
        from case_management.context_processors import matomo_processor
        from django.test import RequestFactory

        request = RequestFactory().get("/")
        ctx = matomo_processor(request)
        self.assertFalse(ctx["MATOMO_ENABLED"])
        self.assertNotIn("MATOMO_URL", ctx)

    @override_settings(
        MATOMO_ENABLED=True,
        MATOMO_URL="https://matomo.example.com",
        MATOMO_SITE_ID="1",
    )
    def test_matomo_enabled(self):
        from case_management.context_processors import matomo_processor
        from django.test import RequestFactory

        request = RequestFactory().get("/")
        ctx = matomo_processor(request)
        self.assertTrue(ctx["MATOMO_ENABLED"])
        self.assertEqual(ctx["MATOMO_URL"], "https://matomo.example.com")
        self.assertEqual(ctx["MATOMO_SITE_ID"], "1")


class MatomoTemplateTestCase(TestCase):
    @override_settings(MATOMO_ENABLED=False)
    def test_matomo_script_absent_when_disabled(self):
        c = Client()
        response = c.get("/")
        self.assertNotContains(response, "matomo.js")

    @override_settings(
        MATOMO_ENABLED=True,
        MATOMO_URL="https://matomo.example.com",
        MATOMO_SITE_ID="7",
    )
    def test_matomo_script_present_when_enabled(self):
        c = Client()
        response = c.get("/")
        content = response.content.decode()
        self.assertIn("disableCookies", content)
        self.assertIn("setDoNotTrack", content)
        self.assertIn("matomo.example.com", content)
        self.assertIn('setSiteId", "7"', content)
        self.assertNotIn("enableCookies", content)


def assertValidHTML(string):
    """
    Raises exception if the string is not valid HTML, e.g. has unmatched tags
    that need to be matched.
    """
    parser = html5lib.HTMLParser(strict=True)
    parser.parse(string)
