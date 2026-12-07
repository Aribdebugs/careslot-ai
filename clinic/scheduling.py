"""Pure scheduling logic: validating availability and planning time slots.

Nothing here touches the database or imports Django, so the rules can be
unit-tested on their own (``python -m unittest clinic.tests.test_scheduling``).
``clinic.services`` applies the results to the database.

Weekdays use Python's numbering: 0 = Monday ... 6 = Sunday.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, time, timedelta
from typing import Iterable

MIN_SLOT_MINUTES = 5
MAX_SLOT_MINUTES = 120
WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

SlotKey = tuple[date, time]                 # (date, start time)
PlannedSlot = tuple[date, time, time]       # (date, start time, end time)


@dataclass(frozen=True)
class Period:
    """One working period of a doctor on one weekday."""

    weekday: int
    start: time
    end: time
    slot_minutes: int


def _minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def _from_minutes(total: int) -> time:
    return time(total // 60, total % 60)


def validate_periods(periods: Iterable[Period]) -> list[str]:
    """Return a list of human-readable problems; an empty list means the schedule is valid (FR-05.02)."""
    errors: list[str] = []
    by_day: dict[int, list[Period]] = defaultdict(list)
    for row, period in enumerate(periods, start=1):
        label = f"Row {row}"
        if not 0 <= period.weekday <= 6:
            errors.append(f"{label}: weekday must be between 0 (Monday) and 6 (Sunday).")
            continue
        day = WEEKDAY_NAMES[period.weekday]
        if not MIN_SLOT_MINUTES <= period.slot_minutes <= MAX_SLOT_MINUTES:
            errors.append(f"{label} ({day}): slot length must be {MIN_SLOT_MINUTES}-{MAX_SLOT_MINUTES} minutes.")
            continue
        if period.start >= period.end:
            errors.append(f"{label} ({day}): start time must be before end time.")
            continue
        if _minutes(period.end) - _minutes(period.start) < period.slot_minutes:
            errors.append(f"{label} ({day}): the period is shorter than one slot.")
            continue
        by_day[period.weekday].append(period)

    for weekday, items in sorted(by_day.items()):
        items.sort(key=lambda p: p.start)
        for previous, current in zip(items, items[1:]):
            if current.start < previous.end:
                errors.append(
                    f"{WEEKDAY_NAMES[weekday]}: {previous.start:%H:%M}-{previous.end:%H:%M} overlaps "
                    f"{current.start:%H:%M}-{current.end:%H:%M}."
                )
    return errors


def slot_times(start: time, end: time, minutes: int) -> list[tuple[time, time]]:
    """Split a period into back-to-back slots. A last partial slot is dropped.

    >>> slot_times(time(9), time(10), 20)
    [(09:00, 09:20), (09:20, 09:40), (09:40, 10:00)]
    """
    result = []
    current, stop = _minutes(start), _minutes(end)
    while current + minutes <= stop:
        result.append((_from_minutes(current), _from_minutes(current + minutes)))
        current += minutes
    return result


def planned_slots(periods: Iterable[Period], first_day: date, days: int) -> set[PlannedSlot]:
    """Every slot the weekly schedule asks for between ``first_day`` and ``first_day + days - 1``."""
    periods = list(periods)
    plan: set[PlannedSlot] = set()
    for offset in range(days):
        day = first_day + timedelta(days=offset)
        for period in periods:
            if period.weekday == day.weekday():
                for start, end in slot_times(period.start, period.end, period.slot_minutes):
                    plan.add((day, start, end))
    return plan


def overlaps(a_start: time, a_end: time, b_start: time, b_end: time) -> bool:
    """True when two time ranges on the same day overlap (touching ends do not overlap)."""
    return a_start < b_end and b_start < a_end


def is_covered(slot_date: date, start: time, end: time, periods: Iterable[Period]) -> bool:
    """True when a slot lies completely inside one of the doctor's working periods."""
    return any(p.weekday == slot_date.weekday() and p.start <= start and end <= p.end for p in periods)


def reconcile(
    planned: Iterable[PlannedSlot], existing: dict[SlotKey, tuple[time, bool, bool]]
) -> tuple[list[PlannedSlot], list[PlannedSlot], list[SlotKey]]:
    """Work out how to bring the stored slots in line with the plan (FR-05.03, FR-05.04).

    ``existing`` maps ``(date, start)`` to ``(end, is_booked, is_open)`` for slots
    from today onwards. Returns three lists:

    * ``create`` - planned slots that do not exist yet
    * ``reopen`` - existing free slots to open (or whose end time changed)
    * ``close``  - existing free, open slots that are no longer planned

    Booked slots are never changed, and planned slots that would overlap a
    booked slot are left out, so a doctor can never be double-booked.
    """
    booked_by_day: dict[date, list[tuple[time, time]]] = defaultdict(list)
    for (day, start), (end, is_booked, _is_open) in existing.items():
        if is_booked:
            booked_by_day[day].append((start, end))

    wanted: dict[SlotKey, time] = {}
    for day, start, end in planned:
        current = existing.get((day, start))
        if current is not None and current[1]:  # a booked slot already starts here
            continue
        if any(overlaps(start, end, b_start, b_end) for b_start, b_end in booked_by_day[day]):
            continue
        wanted[(day, start)] = end

    create: list[PlannedSlot] = []
    reopen: list[PlannedSlot] = []
    for (day, start), end in sorted(wanted.items()):
        current = existing.get((day, start))
        if current is None:
            create.append((day, start, end))
        else:
            current_end, _is_booked, is_open = current
            if not is_open or current_end != end:
                reopen.append((day, start, end))

    close = sorted(
        key for key, (_end, is_booked, is_open) in existing.items() if not is_booked and is_open and key not in wanted
    )
    return create, reopen, close
