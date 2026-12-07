from django.apps import AppConfig


class ClinicConfig(AppConfig):
    """Departments, doctors, weekly availability and bookable time slots."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "clinic"
    verbose_name = "Clinic"
