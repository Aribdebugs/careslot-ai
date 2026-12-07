"""Clinic structure: departments, doctors, availability and time slots.

Report Table 7.1: DEPARTMENTS, DOCTORS, AVAILABILITIES, TIME_SLOTS.
"""
from datetime import datetime

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from .scheduling import MAX_SLOT_MINUTES, MIN_SLOT_MINUTES, WEEKDAY_NAMES


class Department(models.Model):
    """A clinical department such as Medicine or Paediatrics (FR-03.01)."""

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Doctor(models.Model):
    """Doctor profile linked to a user account with the Doctor role (FR-03.02)."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="doctor_profile")
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="doctors")
    specialization = models.CharField(max_length=100)
    qualification = models.CharField(max_length=150, blank=True)
    # Shown on the doctor cards (new design). Photos are optional: initials are shown instead.
    photo = models.ImageField(upload_to="doctors/", blank=True)
    experience_years = models.PositiveSmallIntegerField(default=0)
    bio = models.CharField(max_length=200, blank=True, help_text="One or two sentences shown on the doctor card.")
    consultation_fee = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    # Rolling average of recent visit lengths, used for wait-time estimates (FR-13).
    avg_consult_minutes = models.DecimalField(max_digits=5, decimal_places=2, default=15)
    # Average patient rating and number of ratings (FR-16).
    rating = models.DecimalField(max_digits=3, decimal_places=2, null=True, blank=True)
    rating_count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["user__name"]

    def __str__(self) -> str:
        return f"{self.user.name} ({self.specialization})"

    @property
    def name(self) -> str:
        return self.user.name

    @property
    def photo_url(self) -> str | None:
        return self.photo.url if self.photo else None

    @property
    def is_bookable(self) -> bool:
        """Deactivated doctors and doctors in inactive departments take no bookings (FR-03.03)."""
        return self.user.is_active and self.department.is_active


class Availability(models.Model):
    """One working period on one weekday, e.g. Sunday 09:00-13:00 in 15-minute slots (FR-05.01)."""

    WEEKDAY_CHOICES = [(index, name) for index, name in enumerate(WEEKDAY_NAMES)]

    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="availabilities")
    weekday = models.PositiveSmallIntegerField(choices=WEEKDAY_CHOICES, help_text="0 = Monday ... 6 = Sunday")
    start_time = models.TimeField()
    end_time = models.TimeField()
    slot_minutes = models.PositiveSmallIntegerField(
        default=15, validators=[MinValueValidator(MIN_SLOT_MINUTES), MaxValueValidator(MAX_SLOT_MINUTES)]
    )

    class Meta:
        ordering = ["doctor", "weekday", "start_time"]
        verbose_name_plural = "availabilities"

    def __str__(self) -> str:
        return f"{self.doctor.name}: {WEEKDAY_NAMES[self.weekday]} {self.start_time:%H:%M}-{self.end_time:%H:%M}"


class TimeSlot(models.Model):
    """A bookable time slot generated from a doctor's availability (FR-05.03).

    * ``is_booked`` - an active appointment holds this slot.
    * ``is_open``   - the slot is part of the doctor's current schedule. Slots are
      never deleted when availability changes (old appointments still point to
      them); they are closed instead.
    """

    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="slots")
    slot_date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    is_booked = models.BooleanField(default=False)
    is_open = models.BooleanField(default=True)

    class Meta:
        ordering = ["slot_date", "start_time"]
        constraints = [
            models.UniqueConstraint(fields=["doctor", "slot_date", "start_time"], name="unique_doctor_slot_start"),
        ]
        indexes = [models.Index(fields=["doctor", "slot_date"], name="slot_doctor_date_idx")]

    def __str__(self) -> str:
        return f"{self.doctor.name} {self.slot_date} {self.start_time:%H:%M}"

    def starts_at(self) -> datetime:
        """Start of the slot as a timezone-aware datetime in the clinic's time zone."""
        return timezone.make_aware(datetime.combine(self.slot_date, self.start_time))

    def ends_at(self) -> datetime:
        return timezone.make_aware(datetime.combine(self.slot_date, self.end_time))
