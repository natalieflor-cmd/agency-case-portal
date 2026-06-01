from unittest.mock import patch

from django.test import Client, TestCase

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


class HealthCheckTestCase(TestCase):
    def test_health_check_success(self):
        c = Client()
        response = c.get("/health/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["database"], "ok")

    @patch("case_management.views.connection")
    def test_health_check_db_failure(self, mock_connection):
        mock_connection.ensure_connection.side_effect = Exception("connection refused")
        c = Client()
        response = c.get("/health/")
        self.assertEqual(response.status_code, 503)
        data = response.json()
        self.assertEqual(data["status"], "error")
        self.assertEqual(data["database"], "connection refused")


def assertValidHTML(string):
    """
    Raises exception if the string is not valid HTML, e.g. has unmatched tags
    that need to be matched.
    """
    parser = html5lib.HTMLParser(strict=True)
    parser.parse(string)
