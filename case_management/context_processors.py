from django.conf import settings
from django.contrib import admin


def admin_header_processor(request):
    site_header = getattr(admin.site, 'site_header')
    site_title = getattr(admin.site, 'site_title')
    return {"site_header": site_header, "site_title": site_title}


def matomo_processor(request):
    ctx = {"MATOMO_ENABLED": getattr(settings, "MATOMO_ENABLED", False)}
    if ctx["MATOMO_ENABLED"]:
        ctx["MATOMO_URL"] = settings.MATOMO_URL
        ctx["MATOMO_SITE_ID"] = settings.MATOMO_SITE_ID
    return ctx
