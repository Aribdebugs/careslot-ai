"""Unit tests for the pure appointment rules (no database needed).

    python -m unittest appointments.tests.test_rules
"""
import re
import unittest
from datetime import date, datetime, timedelta, timezone

from appointments import rules
from appointments.rules import RuleError

DHAKA = timezone(timedelta(hours=6))
START = datetime(2026, 11, 29, 10, 0, tzinfo=DHAKA)


class TransitionTests(unittest.TestCase):
    def test_allowed_transitions_match_report_table_4_2(self):
        allowed = {(a, b) for a, targets in rules.TRANSITIONS.items() for b in targets}
        self.assertEqual(allowed, {
            (rules.BOOKED, rules.BOOKED),
            (rules.BOOKED, rules.IN_PROGRESS),
            (rules.BOOKED, rules.CANCELLED),
            (rules.BOOKED, rules.NO_SHOW),
            (rules.IN_PROGRESS, rules.COMPLETED),
        })

    def test_final_statuses_cannot_change(self):
        for final in (rules.COMPLETED, rules.CANCELLED, rules.NO_SHOW):
            with self.assertRaises(RuleError):
                rules.require_transition(final, rules.BOOKED)


class TimeRuleTests(unittest.TestCase):
    def test_past_and_far_future_slots_cannot_be_booked(self):
        with self.assertRaises(RuleError) as ctx:
            rules.check_bookable_time(START, START, date(2026, 12, 20))
        self.assertEqual(ctx.exception.code, "past_slot")
        with self.assertRaises(RuleError) as ctx:
            rules.check_bookable_time(START, START - timedelta(days=1), date(2026, 11, 28))
        self.assertEqual(ctx.exception.code, "too_far")
        rules.check_bookable_time(START, START - timedelta(minutes=1), date(2026, 11, 29))  # ok

    def test_cancel_only_booked_and_before_start(self):
        rules.check_can_change(rules.BOOKED, START, START - timedelta(minutes=1))
        with self.assertRaises(RuleError):
            rules.check_can_change(rules.BOOKED, START, START)
        with self.assertRaises(RuleError):
            rules.check_can_change(rules.IN_PROGRESS, START, START - timedelta(hours=1))

    def test_start_visit_only_on_the_day(self):
        rules.check_can_start(rules.BOOKED, date(2026, 11, 29), date(2026, 11, 29))
        with self.assertRaises(RuleError):
            rules.check_can_start(rules.BOOKED, date(2026, 11, 29), date(2026, 11, 28))

    def test_no_show_needs_grace_period(self):
        with self.assertRaises(RuleError) as ctx:
            rules.check_can_mark_no_show(rules.BOOKED, START, START + timedelta(minutes=14), 15)
        self.assertEqual(ctx.exception.code, "too_early")
        self.assertIn("10:15", ctx.exception.message)
        rules.check_can_mark_no_show(rules.BOOKED, START, START + timedelta(minutes=15), 15)

    def test_concerns_length(self):
        self.assertEqual(rules.clean_concerns("  fever  "), "fever")
        self.assertEqual(rules.clean_concerns(None), "")
        with self.assertRaises(RuleError):
            rules.clean_concerns("x" * 501)

    def test_lead_days(self):
        self.assertEqual(rules.lead_days(date(2026, 11, 26), date(2026, 11, 29)), 3)
        self.assertEqual(rules.lead_days(date(2026, 11, 29), date(2026, 11, 29)), 0)


class CodeTests(unittest.TestCase):
    def test_code_format(self):
        self.assertEqual(rules.make_code(date(2026, 11, 29), "7K2F"), "CS-261129-7K2F")
        self.assertRegex(rules.make_code(date(2026, 11, 29)), re.compile(r"^CS-261129-[2-9A-HJKMNP-Z]{4}$"))


class WaitTimeTests(unittest.TestCase):
    def test_rolling_average_ignores_outliers_and_clamps(self):
        self.assertEqual(rules.rolling_average_minutes([], 15), 15.0)
        self.assertEqual(rules.rolling_average_minutes([10, 20, 600], 15), 15.0)
        self.assertEqual(rules.rolling_average_minutes([2, 2], 15), rules.MIN_CONSULT_MINUTES)
        self.assertEqual(rules.rolling_average_minutes([30] * 20 + [1000] * 5, 15), 30.0)

    def test_wait_is_queue_times_average(self):
        now = START - timedelta(minutes=30)
        estimate = rules.estimate_wait(START, now, patients_ahead=3, avg_minutes=15)
        # 3 x 15 = 45 minutes from now, later than the 10:00 slot
        self.assertEqual(estimate.wait_minutes, 45)
        self.assertEqual(estimate.estimated_start, now + timedelta(minutes=45))
        self.assertEqual(estimate.delay_minutes, 15)

    def test_never_before_own_slot_time(self):
        now = START - timedelta(hours=2)
        estimate = rules.estimate_wait(START, now, patients_ahead=1, avg_minutes=15)
        self.assertEqual(estimate.estimated_start, START)
        self.assertEqual(estimate.wait_minutes, 120)
        self.assertEqual(estimate.delay_minutes, 0)


if __name__ == "__main__":
    unittest.main()
