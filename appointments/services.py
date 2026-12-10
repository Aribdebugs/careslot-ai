"""Booking workflow: book, cancel and reschedule (FR-07, FR-08).

Every function runs inside a database transaction and locks the rows it
changes, so two patients clicking the same slot at the same moment cannot
both get it (FR-07.02). The partial unique constraint on
``Appointment.slot`` is the last line of defence: if it fires, the user gets
a friendly 409 instead of a server error.
"""
from __future__ import annotations

import logging

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status

from accounts.models import Patient
from careslot.exceptions import ServiceError
from clinic.models import TimeSlot
from clinic.scheduling import overlaps
from clinic.services import booking_horizon_end

from . import rules
from .models import Appointment, Status
from .signals import booking_changed

logger = logging.getLogger("appointments")

# Rule codes that describe a conflict with the current state rather than bad input.
CONFLICT_CODES = {"bad_status", "too_late", "slot_taken", "clash", "unavailable"}

SLOT_TAKEN = "Sorry, this slot was just taken. Please choose another time."


def raise_rule(error: rules.RuleError):
    code = status.HTTP_409_CONFLICT if error.code in CONFLICT_CODES else status.HTTP_400_BAD_REQUEST
    raise ServiceError(error.message, status_code=code, code=error.code) from error


def check(rule, *args) -> None:
    """Run a pure rule and convert :class:`rules.RuleError` into an HTTP error."""
    try:
        rule(*args)
    except rules.RuleError as error:
        raise_rule(error)


def after_booking_change(appointment: Appointment) -> None:
    """Tell listeners (the no-show model) that a booking was made or moved.

    Receivers that raise are logged, never re-raised: the booking has already
    succeeded (FR-11.04).
    """
    for receiver, result in booking_changed.send_robust(sender=Appointment, appointment=appointment):
        if isinstance(result, Exception):
            logger.error("booking_changed receiver %r failed for %s: %s", receiver, appointment.code, result)


# --------------------------------------------------------------------------- helpers

def _lock_slot(slot_id) -> TimeSlot:
    slot = (
        TimeSlot.objects.select_for_update(of=("self",))
        .select_related("doctor__user", "doctor__department")
        .filter(pk=slot_id)
        .first()
    )
    if slot is None:
        raise ServiceError("This time slot does not exist.", status_code=status.HTTP_404_NOT_FOUND)
    return slot


def _check_slot_bookable(slot: TimeSlot) -> None:
    if not slot.doctor.is_bookable or not slot.is_open:
        raise ServiceError("This doctor is not taking bookings for this time.", status_code=409, code="unavailable")
    check(rules.check_bookable_time, slot.starts_at(), timezone.now(), booking_horizon_end())
    if slot.is_booked:
        raise ServiceError(SLOT_TAKEN, status_code=status.HTTP_409_CONFLICT, code="slot_taken")


def _check_patient_clash(patient: Patient, slot: TimeSlot, ignore: Appointment | None = None) -> None:
    """A patient may not hold two upcoming appointments that overlap, or two with one doctor on one day."""
    same_day = Appointment.objects.filter(
        patient=patient, status__in=rules.UPCOMING_STATUSES, slot__slot_date=slot.slot_date
    ).select_related("slot")
    if ignore is not None:
        same_day = same_day.exclude(pk=ignore.pk)
    for other in same_day:
        if other.slot.doctor_id == slot.doctor_id:
            raise ServiceError("You already have an appointment with this doctor on this day.",
                               status_code=409, code="clash")
        if overlaps(other.slot.start_time, other.slot.end_time, slot.start_time, slot.end_time):
            raise ServiceError(f"This time overlaps your appointment {other.code}.", status_code=409, code="clash")


def _new_code(slot: TimeSlot) -> str:
    for _ in range(10):
        code = rules.make_code(slot.slot_date)
        if not Appointment.objects.filter(code=code).exists():
            return code
    raise ServiceError("Could not create an appointment code. Please try again.", status_code=503)


def _release(slot: TimeSlot) -> None:
    slot.is_booked = False
    slot.save(update_fields=["is_booked"])


# --------------------------------------------------------------------------- book (FR-07)

def book_appointment(patient: Patient, slot_id: int, concerns: str = "") -> Appointment:
    try:
        concerns = rules.clean_concerns(concerns)
    except rules.RuleError as error:
        raise_rule(error)

    with transaction.atomic():
        slot = _lock_slot(slot_id)
        _check_slot_bookable(slot)
        _check_patient_clash(patient, slot)
        appointment = Appointment(
            code=_new_code(slot), patient=patient, slot=slot, concerns=concerns,
            fee=slot.doctor.consultation_fee, status=Status.BOOKED,
        )
        try:
            with transaction.atomic():  # savepoint, so the outer transaction survives the error
                appointment.save()
        except IntegrityError as exc:
            raise ServiceError(SLOT_TAKEN, status_code=status.HTTP_409_CONFLICT, code="slot_taken") from exc
        slot.is_booked = True
        slot.save(update_fields=["is_booked"])
        transaction.on_commit(lambda: after_booking_change(appointment))

    logger.info("Appointment %s booked by patient %s", appointment.code, patient.pk)
    return appointment


# --------------------------------------------------------------------------- cancel (FR-08.01, 08.02, 08.04)

def lock_appointment(appointment: Appointment) -> Appointment:
    return (
        Appointment.objects.select_for_update(of=("self",))
        .select_related("slot__doctor__user", "patient__user")
        .get(pk=appointment.pk)
    )


def cancel_appointment(appointment: Appointment) -> Appointment:
    """Cancel a Booked appointment before it starts and free its slot."""
    with transaction.atomic():
        appointment = lock_appointment(appointment)
        check(rules.check_can_change, appointment.status, appointment.starts_at(), timezone.now())
        appointment.status = Status.CANCELLED
        appointment.cancelled_at = timezone.now()
        appointment.save(update_fields=["status", "cancelled_at"])
        _release(TimeSlot.objects.select_for_update().get(pk=appointment.slot_id))
    logger.info("Appointment %s cancelled", appointment.code)
    return appointment


def cancel_future_appointments(patient: Patient) -> int:
    """Cancel every upcoming Booked appointment of a patient (used when an account is deactivated, FR-04.03)."""
    count = 0
    now = timezone.now()
    for appointment in Appointment.objects.filter(patient=patient, status=Status.BOOKED).select_related("slot"):
        if appointment.starts_at() > now:
            cancel_appointment(appointment)
            count += 1
    return count


# --------------------------------------------------------------------------- reschedule (FR-08.03)

def reschedule_appointment(appointment: Appointment, new_slot_id: int) -> Appointment:
    """Move a Booked appointment to another free slot of the same doctor and free the old slot."""
    with transaction.atomic():
        appointment = lock_appointment(appointment)
        check(rules.check_can_change, appointment.status, appointment.starts_at(), timezone.now())
        check(rules.require_transition, appointment.status, Status.BOOKED)
        if int(new_slot_id) == appointment.slot_id:
            raise ServiceError("Please choose a different time.", code="same_slot")
        new_slot = _lock_slot(new_slot_id)
        if new_slot.doctor_id != appointment.slot.doctor_id:
            raise ServiceError("You can only move an appointment to another time with the same doctor.",
                               code="other_doctor")
        _check_slot_bookable(new_slot)
        _check_patient_clash(appointment.patient, new_slot, ignore=appointment)

        old_slot = TimeSlot.objects.select_for_update().get(pk=appointment.slot_id)
        appointment.slot = new_slot
        try:
            with transaction.atomic():
                appointment.save(update_fields=["slot"])
        except IntegrityError as exc:
            raise ServiceError(SLOT_TAKEN, status_code=status.HTTP_409_CONFLICT, code="slot_taken") from exc
        new_slot.is_booked = True
        new_slot.save(update_fields=["is_booked"])
        _release(old_slot)
        transaction.on_commit(lambda: after_booking_change(appointment))

    logger.info("Appointment %s moved to slot %s", appointment.code, new_slot.pk)
    return appointment
