"""Keep every doctor's slots generated for the booking window (FR-05.03).

Run it once a day (cron, Windows Task Scheduler or a hosting scheduler) so the
window keeps moving forward::

    python manage.py generate_slots            # all doctors, 28 days
    python manage.py generate_slots --days 14  # shorter window
    python manage.py generate_slots --doctor 3 # one doctor
"""
from django.core.management.base import BaseCommand

from clinic.models import Doctor
from clinic.services import sync_slots


class Command(BaseCommand):
    help = "Create, reopen and close time slots so they match each doctor's weekly availability."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=None, help="How many days ahead (default: settings).")
        parser.add_argument("--doctor", type=int, default=None, help="Only this doctor id.")

    def handle(self, *args, days=None, doctor=None, **options):
        doctors = Doctor.objects.select_related("user", "department")
        if doctor:
            doctors = doctors.filter(pk=doctor)
        totals = {"created": 0, "reopened": 0, "closed": 0}
        for item in doctors:
            result = sync_slots(item, days=days).as_dict()
            for key in totals:
                totals[key] += result[key]
            self.stdout.write(f"  {item.name}: {result}")
        self.stdout.write(self.style.SUCCESS(
            f"Done. {totals['created']} created, {totals['reopened']} reopened, {totals['closed']} closed."
        ))
