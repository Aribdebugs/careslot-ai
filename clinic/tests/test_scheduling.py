"""Unit tests for the pure scheduling rules (no database needed).

    python -m unittest clinic.tests.test_scheduling
"""
import unittest
from datetime import date, time

from clinic.scheduling import (
    Period,
    is_covered,
    overlaps,
    planned_slots,
    reconcile,
    slot_times,
    validate_periods,
)

SUNDAY = 6
MONDAY = 0
A_SUNDAY = date(2026, 11, 29)  # weekday() == 6


class ValidatePeriodsTests(unittest.TestCase):
    def test_valid_schedule_has_no_errors(self):
        periods = [Period(SUNDAY, time(9), time(13), 15), Period(SUNDAY, time(16), time(20), 15)]
        self.assertEqual(validate_periods(periods), [])

    def test_start_after_end_is_rejected(self):
        errors = validate_periods([Period(SUNDAY, time(13), time(9), 15)])
        self.assertEqual(len(errors), 1)
        self.assertIn("before end", errors[0])

    def test_overlapping_periods_are_rejected(self):
        errors = validate_periods([Period(SUNDAY, time(9), time(13), 15), Period(SUNDAY, time(12), time(14), 15)])
        self.assertEqual(len(errors), 1)
        self.assertIn("overlaps", errors[0])

    def test_same_times_on_different_days_are_fine(self):
        self.assertEqual(validate_periods([Period(SUNDAY, time(9), time(13), 15), Period(MONDAY, time(9), time(13), 15)]), [])

    def test_bad_slot_length_and_weekday(self):
        errors = validate_periods([Period(SUNDAY, time(9), time(10), 3), Period(9, time(9), time(10), 15)])
        self.assertEqual(len(errors), 2)

    def test_period_shorter_than_one_slot(self):
        self.assertTrue(validate_periods([Period(SUNDAY, time(9), time(9, 10), 15)]))


class SlotTimesTests(unittest.TestCase):
    def test_splits_period_and_drops_partial_slot(self):
        self.assertEqual(
            slot_times(time(9), time(10, 10), 20),
            [(time(9), time(9, 20)), (time(9, 20), time(9, 40)), (time(9, 40), time(10))],
        )

    def test_planned_slots_only_on_matching_weekdays(self):
        plan = planned_slots([Period(SUNDAY, time(9), time(10), 30)], A_SUNDAY, 14)
        self.assertEqual(len(plan), 4)  # two Sundays x two slots
        self.assertTrue(all(day.weekday() == SUNDAY for day, _start, _end in plan))


class CoverageTests(unittest.TestCase):
    def test_overlaps(self):
        self.assertTrue(overlaps(time(9), time(9, 30), time(9, 15), time(9, 45)))
        self.assertFalse(overlaps(time(9), time(9, 15), time(9, 15), time(9, 30)))  # touching is fine

    def test_is_covered(self):
        periods = [Period(SUNDAY, time(9), time(13), 15)]
        self.assertTrue(is_covered(A_SUNDAY, time(9), time(9, 15), periods))
        self.assertFalse(is_covered(A_SUNDAY, time(13), time(13, 15), periods))
        self.assertFalse(is_covered(date(2026, 11, 30), time(9), time(9, 15), periods))  # Monday


class ReconcileTests(unittest.TestCase):
    def test_creates_missing_slots(self):
        plan = {(A_SUNDAY, time(9), time(9, 15)), (A_SUNDAY, time(9, 15), time(9, 30))}
        create, reopen, close = reconcile(plan, {})
        self.assertEqual(len(create), 2)
        self.assertEqual((reopen, close), ([], []))

    def test_existing_matching_slots_are_untouched(self):
        plan = {(A_SUNDAY, time(9), time(9, 15))}
        existing = {(A_SUNDAY, time(9)): (time(9, 15), False, True)}
        self.assertEqual(reconcile(plan, existing), ([], [], []))

    def test_unplanned_free_slots_are_closed_but_booked_kept(self):
        existing = {
            (A_SUNDAY, time(9)): (time(9, 15), False, True),   # free -> close
            (A_SUNDAY, time(9, 15)): (time(9, 30), True, True),  # booked -> keep (FR-05.04)
        }
        create, reopen, close = reconcile(set(), existing)
        self.assertEqual(close, [(A_SUNDAY, time(9))])
        self.assertEqual((create, reopen), ([], []))

    def test_closed_slot_is_reopened_when_planned_again(self):
        plan = {(A_SUNDAY, time(9), time(9, 15))}
        existing = {(A_SUNDAY, time(9)): (time(9, 15), False, False)}
        create, reopen, close = reconcile(plan, existing)
        self.assertEqual(reopen, [(A_SUNDAY, time(9), time(9, 15))])

    def test_new_slots_never_overlap_a_booked_slot(self):
        # Slot length changed from 15 to 20 minutes while 09:15-09:30 is booked.
        existing = {(A_SUNDAY, time(9, 15)): (time(9, 30), True, True)}
        plan = {
            (A_SUNDAY, time(9), time(9, 20)),
            (A_SUNDAY, time(9, 20), time(9, 40)),
            (A_SUNDAY, time(9, 40), time(10)),
        }
        create, _reopen, _close = reconcile(plan, existing)
        self.assertEqual(create, [(A_SUNDAY, time(9, 40), time(10))])

    def test_changed_end_time_reopens_with_new_end(self):
        plan = {(A_SUNDAY, time(9), time(9, 30))}
        existing = {(A_SUNDAY, time(9)): (time(9, 15), False, True)}
        _create, reopen, _close = reconcile(plan, existing)
        self.assertEqual(reopen, [(A_SUNDAY, time(9), time(9, 30))])


if __name__ == "__main__":
    unittest.main()
