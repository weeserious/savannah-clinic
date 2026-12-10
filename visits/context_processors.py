from django.conf import settings


def demo_login(request):
    """Expose the public demo credentials to templates, only when demo mode is on."""
    if not settings.DEMO_ENABLED:
        return {"demo_login": None}
    return {
        "demo_login": {
            "username": settings.DEMO_USERNAME,
            "password": settings.DEMO_PASSWORD,
        }
    }
