"""Appointments (report Table 7.1: APPOINTMENTS).

Reminders, payments and reviews join this file on Day 9; no-show
predictions live in the ``predictions`` app (Day 8).
"""
from django.db import models
from django.db.models import Q

from accounts.models import Patient
from clinic.models import TimeSlot

from . import rules


class Status(models.TextChoices):
    BOOKED = rules.BOOKED, rules.STATUS_LABELS[rules.BOOKED]
    IN_PROGRESS = rules.IN_PROGRESS, rules.STATUS_LABELS[rules.IN_PROGRESS]
    COMPLETED = rules.COMPLETED, rules.STATUS_LABELS[rules.COMPLETED]
    CANCELLED = rules.CANCELLED, rules.STATUS_LABELS[rules.CANCELLED]
    NO_SHOW = rules.NO_SHOW, rules.STATUS_LABELS[rules.NO_SHOW]


class Appointment(models.Model):
    """A patient's booking of one time slot (FR-07 - FR-10).

    The doctor is reached through the slot (``appointment.slot.doctor``), as in
    the ERD. A partial unique constraint allows only one appointment per slot
    that is not Cancelled (FR-07.02, NFR-06).
    """

    code = models.CharField(max_length=16, unique=True)
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="appointments")
    slot = models.ForeignKey(TimeSlot, on_delete=models.PROTECT, related_name="appointments")
    concerns = models.TextField(blank=True, max_length=rules.MAX_CONCERNS_LENGTH)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.BOOKED, db_index=True)
    fee = models.DecimalField(max_digits=8, decimal_places=2, help_text="Doctor's fee at the time of booking.")
    booked_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["slot__slot_date", "slot__start_time"]
        constraints = [
            models.UniqueConstraint(
                fields=["slot"], condition=~Q(status=rules.CANCELLED), name="one_active_appointment_per_slot"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} ({self.get_status_display()})"

    @property
    def doctor(self):
        return self.slot.doctor

    def starts_at(self):
        return self.slot.starts_at()

