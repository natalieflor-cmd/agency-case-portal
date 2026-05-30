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


class MatomoTrackingTestCase(TestCase):
    matomo_settings = dict(
        MATOMO_ENABLED=True,
        MATOMO_URL="https://matomo.example.org/",
        MATOMO_SITE_ID="7",
    )

    def test_matomo_snippet_absent_by_default(self):
        response = Client().get("/")
        self.assertNotContains(response, "_paq")
        self.assertNotContains(response, "matomo.js")

    @override_settings(**matomo_settings)
    def test_matomo_snippet_rendered_when_enabled(self):
        response = Client().get("/")
        self.assertContains(response, "https://matomo.example.org/")
        self.assertContains(response, "matomo.js")
        self.assertContains(response, "setSiteId")
        self.assertContains(response, "'7'")

    @override_settings(**matomo_settings)
    def test_matomo_excludes_pii(self):
        """The tracking snippet must be configured to exclude PII."""
        response = Client().get("/")
        # No cookies / persistent visitor identifiers and Do Not Track honoured.
        self.assertContains(response, "disableCookies")
        self.assertContains(response, "setDoNotTrack")
        # URLs and referrers are sanitised before being sent to Matomo.
        self.assertContains(response, "setCustomUrl")
        self.assertContains(response, "setReferrerUrl")
        assertValidHTML(response.content)


def assertValidHTML(string):
    """
    Raises exception if the string is not valid HTML, e.g. has unmatched tags
    that need to be matched.
    """
    parser = html5lib.HTMLParser(strict=True)
    parser.parse(string)
