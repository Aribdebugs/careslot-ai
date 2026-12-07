"""Database side of scheduling: applying availability and keeping slots in sync.

The decisions are made by the pure functions in :mod:`clinic.scheduling`;
this module loads rows, calls them and writes the result back.
"""
from __future__ import annotations

import logging
import secrets
from dataclasses import dataclass
from datetime import date, timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from accounts.models import Role, User
from careslot.exceptions import ServiceError

from .models import Availability, Doctor, TimeSlot
from .scheduling import Period, is_covered, planned_slots, reconcile, validate_periods

logger = logging.getLogger("clinic")


@dataclass
class SyncResult:
    created: int = 0
    reopened: int = 0
    closed: int = 0

    def as_dict(self) -> dict:
        return {"created": self.created, "reopened": self.reopened, "closed": self.closed}


# --------------------------------------------------------------------------- slots

def free_slot_q(prefix: str = "") -> Q:
    """Q object for slots a patient can book right now: open, free and in the future.

    ``prefix`` lets the same rule be used through a relation, e.g. ``free_slot_q("slots__")``.
    """
    now = timezone.localtime()
    return Q(**{f"{prefix}is_open": True, f"{prefix}is_booked": False}) & (
        Q(**{f"{prefix}slot_date__gt": now.date()})
        | Q(**{f"{prefix}slot_date": now.date(), f"{prefix}start_time__gt": now.time()})
    )


def booking_horizon_end() -> date:
    return timezone.localdate() + timedelta(days=settings.CARESLOT_SLOT_HORIZON_DAYS - 1)


def free_slots(doctor: Doctor, day: date | None = None) -> QuerySet[TimeSlot]:
    """Bookable slots of one doctor, optionally on one day (FR-06.03)."""
    slots = doctor.slots.filter(free_slot_q(), slot_date__lte=booking_horizon_end())
    if day is not None:
        slots = slots.filter(slot_date=day)
    return slots.order_by("slot_date", "start_time")


def periods_for(doctor: Doctor) -> list[Period]:
    return [
        Period(a.weekday, a.start_time, a.end_time, a.slot_minutes)
        for a in doctor.availabilities.all()
    ]


def sync_slots(doctor: Doctor, first_day: date | None = None, days: int | None = None) -> SyncResult:
    """Create, reopen and close slots so they match the doctor's weekly availability (FR-05.03).

    * Booked slots are never touched (FR-05.04).
    * Slots that already started today are left alone.
    * An inactive doctor (or department) gets all free slots closed (FR-03.03).
    """
    today = timezone.localdate()
    now_time = timezone.localtime().time()
    first_day = max(first_day or today, today)
    days = days or settings.CARESLOT_SLOT_HORIZON_DAYS
    last_day = first_day + timedelta(days=days - 1)

    periods = periods_for(doctor) if doctor.is_bookable else []
    plan = {s for s in planned_slots(periods, first_day, days) if not (s[0] == today and s[1] <= now_time)}

    with transaction.atomic():
        # Lock the doctor row so two syncs for the same doctor cannot interleave.
        Doctor.objects.select_for_update().filter(pk=doctor.pk).first()
        existing, ids = {}, {}
        for slot in TimeSlot.objects.filter(doctor=doctor, slot_date__range=(first_day, last_day)):
            if slot.slot_date == today and slot.start_time <= now_time:
                continue
            key = (slot.slot_date, slot.start_time)
            existing[key] = (slot.end_time, slot.is_booked, slot.is_open)
            ids[key] = slot.pk

        create, reopen, close = reconcile(plan, existing)

        TimeSlot.objects.bulk_create(
            [TimeSlot(doctor=doctor, slot_date=d, start_time=s, end_time=e) for d, s, e in create],
            ignore_conflicts=True,
        )
        for day, start, end in reopen:
            TimeSlot.objects.filter(pk=ids[(day, start)], is_booked=False).update(end_time=end, is_open=True)
        closed = TimeSlot.objects.filter(pk__in=[ids[key] for key in close], is_booked=False).update(is_open=False)

    result = SyncResult(created=len(create), reopened=len(reopen), closed=closed)
    logger.info("Slots synced for doctor %s: %s", doctor.pk, result.as_dict())
    return result


def uncovered_booked_slots(doctor: Doctor) -> list[TimeSlot]:
    """Future booked slots that no longer fit the doctor's schedule (FR-05.04).

    These bookings are kept, but the clinic should review them (call the patient,
    move or cancel the appointment).
    """
    periods = periods_for(doctor)
    upcoming = doctor.slots.filter(is_booked=True, slot_date__gte=timezone.localdate())
    if not doctor.is_bookable:
        return list(upcoming)
    return [s for s in upcoming if not is_covered(s.slot_date, s.start_time, s.end_time, periods)]


# --------------------------------------------------------------------------- availability

def replace_availability(doctor: Doctor, periods: list[Period]) -> dict:
    """Replace the doctor's whole weekly schedule, then resync slots (FR-05.01 - FR-05.04)."""
    errors = validate_periods(periods)
    if errors:
        raise ServiceError({"periods": errors})

    with transaction.atomic():
        doctor.availabilities.all().delete()
        Availability.objects.bulk_create(
            [
                Availability(doctor=doctor, weekday=p.weekday, start_time=p.start, end_time=p.end,
                             slot_minutes=p.slot_minutes)
                for p in sorted(periods, key=lambda p: (p.weekday, p.start))
            ]
        )
        result = sync_slots(doctor)

    affected = uncovered_booked_slots(doctor)
    return {"slots": result.as_dict(), "affected_bookings": len(affected)}


# --------------------------------------------------------------------------- doctors

def temporary_password() -> str:
    """A random password the admin hands to a new doctor; it must be changed at first login."""
    return "Cs-" + secrets.token_urlsafe(9)


@transaction.atomic
def create_doctor(*, name: str, email: str, phone: str, department, specialization: str,
                  qualification: str = "", consultation_fee, is_active: bool = True,
                  experience_years: int = 0, bio: str = "") -> tuple[Doctor, str]:
    """Create the user account and doctor profile together (FR-03.02). Returns ``(doctor, temp_password)``."""
    password = temporary_password()
    user = User.objects.create_user(
        email=email, password=password, name=name, phone=phone, role=Role.DOCTOR,
        is_active=is_active, must_change_password=True,
    )
    doctor = Doctor.objects.create(
        user=user, department=department, specialization=specialization,
        qualification=qualification, consultation_fee=consultation_fee,
        experience_years=experience_years, bio=bio,
        avg_consult_minutes=settings.CARESLOT_DEFAULT_CONSULT_MINUTES,
    )
    return doctor, password


def reset_doctor_password(doctor: Doctor) -> str:
    password = temporary_password()
    user = doctor.user
    user.set_password(password)
    user.must_change_password = True
    user.save(update_fields=["password", "must_change_password"])
    return password
