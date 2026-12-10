"""Pure appointment rules: statuses, allowed transitions, time checks and wait time.

No Django imports, so everything here can be unit-tested on its own::

    python -m unittest appointments.tests.test_rules

The service layer (:mod:`appointments.services`) calls these functions and
turns a broken rule into an HTTP error.
"""
from __future__ import annotations

import math
import secrets
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Iterable

# --------------------------------------------------------------------------- statuses (FR-09.03)

BOOKED = "booked"
IN_PROGRESS = "in_progress"
COMPLETED = "completed"
CANCELLED = "cancelled"
NO_SHOW = "no_show"

STATUS_LABELS = {
    BOOKED: "Booked",
    IN_PROGRESS: "In Progress",
    COMPLETED: "Completed",
    CANCELLED: "Cancelled",
    NO_SHOW: "No-show",
}

# Statuses that still hold the slot. Only one appointment per slot may be in one of them.
ACTIVE_STATUSES = (BOOKED, IN_PROGRESS, COMPLETED, NO_SHOW)
UPCOMING_STATUSES = (BOOKED, IN_PROGRESS)

# Report Table 4.2: the only status changes the system allows.
TRANSITIONS: dict[str, set[str]] = {
    BOOKED: {BOOKED, IN_PROGRESS, CANCELLED, NO_SHOW},  # BOOKED -> BOOKED is a reschedule
    IN_PROGRESS: {COMPLETED},
    COMPLETED: set(),
    CANCELLED: set(),
    NO_SHOW: set(),
}

MAX_CONCERNS_LENGTH = 500  # FR-07.01


class RuleError(Exception):
    """A business rule was broken. ``code`` is a short machine-readable reason."""

    def __init__(self, message: str, code: str = "invalid"):
        super().__init__(message)
        self.message = message
        self.code = code


def can_transition(current: str, new: str) -> bool:
    return new in TRANSITIONS.get(current, set())


def require_transition(current: str, new: str) -> None:
    if not can_transition(current, new):
        raise RuleError(
            f"An appointment that is {STATUS_LABELS.get(current, current)} cannot become "
            f"{STATUS_LABELS.get(new, new)}.",
            code="bad_status",
        )


# --------------------------------------------------------------------------- time checks

def check_bookable_time(slot_start: datetime, now: datetime, horizon_end: date) -> None:
    """A slot can be booked only if it starts in the future and inside the booking window (FR-06.03)."""
    if slot_start <= now:
        raise RuleError("This slot has already started. Please choose a later time.", code="past_slot")
    if slot_start.date() > horizon_end:
        raise RuleError("Bookings are open only for the next few weeks.", code="too_far")


def check_can_change(status: str, slot_start: datetime, now: datetime) -> None:
    """Cancel / reschedule only a Booked appointment, and only before it starts (FR-08.01)."""
    if status != BOOKED:
        raise RuleError(f"A {STATUS_LABELS.get(status, status)} appointment cannot be changed.", code="bad_status")
    if now >= slot_start:
        raise RuleError("The appointment time has already started, so it can no longer be changed.",
                        code="too_late")


def check_can_start(status: str, slot_date: date, today: date) -> None:
    """A doctor starts a visit on the appointment day only (FR-10.02)."""
    require_transition(status, IN_PROGRESS)
    if slot_date != today:
        raise RuleError("A visit can only be started on the day of the appointment.", code="wrong_day")


def no_show_allowed_from(slot_start: datetime, grace_minutes: int) -> datetime:
    return slot_start + timedelta(minutes=grace_minutes)


def check_can_mark_no_show(status: str, slot_start: datetime, now: datetime, grace_minutes: int) -> None:
    """No-show only after the start time plus the grace period (FR-10.03)."""
    require_transition(status, NO_SHOW)
    allowed_from = no_show_allowed_from(slot_start, grace_minutes)
    if now < allowed_from:
        raise RuleError(
            f"You can mark a no-show from {allowed_from:%H:%M} ({grace_minutes} minutes after the start time).",
            code="too_early",
        )


def clean_concerns(text: str | None) -> str:
    text = (text or "").strip()
    if len(text) > MAX_CONCERNS_LENGTH:
        raise RuleError(f"Please keep the description under {MAX_CONCERNS_LENGTH} characters.", code="too_long")
    return text


def lead_days(booked_on: date, slot_date: date) -> int:
    """Whole days between booking and the appointment (0 = same day). Used by the AI model."""
    return max((slot_date - booked_on).days, 0)


# --------------------------------------------------------------------------- appointment code (FR-07.03)

CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"  # no 0/O, 1/I/L to avoid reading mistakes


def make_code(slot_date: date, random_part: str | None = None) -> str:
    """Human-friendly code such as ``CS-261129-7K2F``. Uniqueness is guaranteed by the database."""
    random_part = random_part or "".join(secrets.choice(CODE_ALPHABET) for _ in range(4))
    return f"CS-{slot_date:%y%m%d}-{random_part}"


# --------------------------------------------------------------------------- wait time (FR-13)

MIN_CONSULT_MINUTES = 5
MAX_CONSULT_MINUTES = 120
ROLLING_WINDOW = 20


def rolling_average_minutes(durations: Iterable[float], default: float) -> float:
    """Mean of the most recent visit lengths, clamped to a sensible range.

    ``durations`` should be newest first; only the first ``ROLLING_WINDOW`` are used.
    Durations outside 1-240 minutes (forgotten "complete" clicks etc.) are ignored.
    """
    recent = [d for d in list(durations)[:ROLLING_WINDOW] if 1 <= d <= 240]
    if not recent:
        return float(default)
    average = sum(recent) / len(recent)
    return round(min(max(average, MIN_CONSULT_MINUTES), MAX_CONSULT_MINUTES), 2)


@dataclass(frozen=True)
class WaitEstimate:
    patients_ahead: int
    wait_minutes: int          # minutes from now until the patient is likely to be seen
    delay_minutes: int         # how much later than the booked slot time
    estimated_start: datetime


def estimate_wait(slot_start: datetime, now: datetime, patients_ahead: int, avg_minutes: float) -> WaitEstimate:
    """Estimated waiting time for a same-day appointment (FR-13.01).

    ``patients_ahead`` counts the doctor's In Progress visit plus Booked
    appointments earlier in the day that have not been seen yet. The patient
    will not be seen before their own slot time, so the estimated start is the
    later of the slot time and ``now + wait``.
    """
    wait = int(math.ceil(max(patients_ahead, 0) * avg_minutes))
    queue_start = now + timedelta(minutes=wait)
    estimated_start = max(slot_start, queue_start)
    minutes_from_now = max(int(math.ceil((estimated_start - now).total_seconds() / 60)), 0)
    delay = max(int(math.ceil((estimated_start - slot_start).total_seconds() / 60)), 0)
    return WaitEstimate(patients_ahead=patients_ahead, wait_minutes=minutes_from_now, delay_minutes=delay,
                        estimated_start=estimated_start)
