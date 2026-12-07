from django.apps import AppConfig


class FrontendConfig(AppConfig):
    """HTML pages. Each page is a template plus a small JavaScript file that talks to /api/."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "frontend"
    verbose_name = "Frontend"
