"""Test helpers: small factory functions that create valid objects quickly.

Used by the Django test suites (``python manage.py test``).
"""
from contextlib import contextmanager
from datetime import date, datetime, time
from unittest import mock

from django.utils import timezone

from accounts.models import Gender, Patient, Role, User

PASSWORD = "Str0ng-Passw0rd!"


def make_admin(email: str = "admin@example.com", **extra) -> User:
    return User.objects.create_user(email=email, password=PASSWORD, name="Clinic Admin", role=Role.ADMIN, **extra)


def make_patient(email: str = "patient@example.com", name: str = "Arif Hossain", dob=date(1995, 5, 17),
                 gender: str = Gender.MALE, **extra) -> Patient:
    user = User.objects.create_user(
        email=email, password=PASSWORD, name=name, phone="01712345678", role=Role.PATIENT, **extra
    )
    return Patient.objects.create(user=user, date_of_birth=dob, gender=gender)


def aware(day: date, at: time) -> datetime:
    """A timezone-aware datetime in the clinic's time zone."""
    return timezone.make_aware(datetime.combine(day, at))


@contextmanager
def frozen_now(moment: datetime):
    """Pretend the current time is ``moment`` (affects timezone.now and timezone.localdate)."""
    with mock.patch("django.utils.timezone.now", return_value=moment):
        yield moment
