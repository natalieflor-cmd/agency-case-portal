from django.conf import settings
from django.contrib import admin


def admin_header_processor(request):
    site_header = getattr(admin.site, 'site_header')
    site_title = getattr(admin.site, 'site_title')
    return {"site_header": site_header, "site_title": site_title}


def matomo_settings(request):
    """Expose Matomo configuration to templates.

    The tracking snippet is only rendered when ``MATOMO_ENABLED`` is true and
    is configured to exclude personally identifiable information (PII) from all
    tracking data.
    """
    return {
        "MATOMO_ENABLED": getattr(settings, "MATOMO_ENABLED", False),
        "MATOMO_URL": getattr(settings, "MATOMO_URL", ""),
        "MATOMO_SITE_ID": getattr(settings, "MATOMO_SITE_ID", ""),
    }
