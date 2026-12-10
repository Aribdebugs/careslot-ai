from django.apps import AppConfig


class AppointmentsConfig(AppConfig):
    """Booking, cancelling, rescheduling, visits, reminders, payments and reviews."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "appointments"
    verbose_name = "Appointments"
