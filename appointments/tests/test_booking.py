"""Booking, cancelling and rescheduling, including double-booking attempts (NFR-10).

    python manage.py test appointments
"""
from datetime import date, time, timedelta

from django.db import IntegrityError, transaction
from rest_framework.test import APITestCase

from appointments import rules
from appointments.models import Appointment
from careslot.testing import (
    aware, frozen_now, make_admin, make_department, make_doctor, make_patient, make_slot,
)

NOW_DAY = date(2026, 11, 26)          # Thursday
NOW = aware(NOW_DAY, time(8, 0))
SUNDAY = NOW_DAY + timedelta(days=3)  # 29 November 2026


class BookingTestCase(APITestCase):
    def setUp(self):
        self.doctor = make_doctor(department=make_department(), fee="800.00")
        self.patient = make_patient()
        self.slot = make_slot(self.doctor, SUNDAY, time(10), time(10, 15))
        self.slot2 = make_slot(self.doctor, SUNDAY, time(10, 15), time(10, 30))
        self.client.force_authenticate(user=self.patient.user)

    def book(self, slot, concerns=""):
        with frozen_now(NOW):
            return self.client.post("/api/appointments/", {"slot": slot.pk, "concerns": concerns}, format="json")

    def as_user(self, user):
        self.client.logout()
        self.client.force_authenticate(user=user)


class BookTests(BookingTestCase):
    def test_book_free_slot(self):
        response = self.book(self.slot, "Fever for 3 days")
        self.assertEqual(response.status_code, 201, response.content)
        data = response.json()
        self.assertTrue(data["code"].startswith("CS-261129-"))
        self.assertEqual(data["status"], "booked")
        self.assertEqual(data["fee"], 800.0)
        self.assertNotIn("risk", data)  # never shown to patients (FR-11.05)
        self.slot.refresh_from_db()
        self.assertTrue(self.slot.is_booked)

    def test_second_patient_cannot_take_the_same_slot(self):
        self.book(self.slot)
        other = make_patient("other@example.com", "Rina Akter")
        self.as_user(other.user)
        response = self.book(self.slot)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(Appointment.objects.count(), 1)

    def test_database_rejects_two_active_appointments_for_one_slot(self):
        other = make_patient("other@example.com", "Rina Akter")
        Appointment.objects.create(code="CS-1", patient=self.patient, slot=self.slot, fee=800)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Appointment.objects.create(code="CS-2", patient=other, slot=self.slot, fee=800)

    def test_past_slot_and_closed_slot_are_rejected(self):
        past = make_slot(self.doctor, NOW_DAY, time(7), time(7, 15))
        self.assertEqual(self.book(past).status_code, 400)
        closed = make_slot(self.doctor, SUNDAY, time(11), time(11, 15), is_open=False)
        self.assertEqual(self.book(closed).status_code, 409)

    def test_inactive_doctor_cannot_be_booked(self):
        self.doctor.user.is_active = False
        self.doctor.user.save()
        self.assertEqual(self.book(self.slot).status_code, 409)

    def test_same_doctor_twice_on_one_day_is_rejected(self):
        self.book(self.slot)
        self.assertEqual(self.book(self.slot2).status_code, 409)

    def test_long_concerns_are_rejected(self):
        self.assertEqual(self.book(self.slot, "x" * 501).status_code, 400)

    def test_doctors_and_admins_cannot_book(self):
        self.as_user(self.doctor.user)
        self.assertEqual(self.book(self.slot).status_code, 403)

    def test_anonymous_cannot_book(self):
        self.client.logout()
        self.assertIn(self.book(self.slot).status_code, (401, 403))


class CancelTests(BookingTestCase):
    def setUp(self):
        super().setUp()
        self.appointment_id = self.book(self.slot).json()["id"]

    def cancel(self, pk=None):
        with frozen_now(NOW):
            return self.client.post(f"/api/appointments/{pk or self.appointment_id}/cancel/")

    def test_cancel_frees_the_slot_for_someone_else(self):
        response = self.cancel()
        self.assertEqual(response.json()["status"], "cancelled")
        self.slot.refresh_from_db()
        self.assertFalse(self.slot.is_booked)
        other = make_patient("other@example.com", "Rina Akter")
        self.as_user(other.user)
        self.assertEqual(self.book(self.slot).status_code, 201)  # allowed by the partial constraint

    def test_cannot_cancel_after_start(self):
        with frozen_now(aware(SUNDAY, time(10, 1))):
            response = self.client.post(f"/api/appointments/{self.appointment_id}/cancel/")
        self.assertEqual(response.status_code, 409)

    def test_cannot_cancel_twice(self):
        self.cancel()
        self.assertEqual(self.cancel().status_code, 409)

    def test_other_patient_gets_404(self):
        other = make_patient("other@example.com", "Rina Akter")
        self.as_user(other.user)
        self.assertEqual(self.cancel().status_code, 404)
        self.assertEqual(self.client.get(f"/api/appointments/{self.appointment_id}/").status_code, 404)

    def test_admin_can_cancel_for_patient(self):
        self.as_user(make_admin())
        response = self.cancel()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "cancelled")


class RescheduleTests(BookingTestCase):
    def setUp(self):
        super().setUp()
        self.appointment_id = self.book(self.slot).json()["id"]

    def move(self, slot):
        with frozen_now(NOW):
            return self.client.post(f"/api/appointments/{self.appointment_id}/reschedule/", {"slot": slot.pk},
                                    format="json")

    def test_reschedule_moves_and_releases(self):
        response = self.move(self.slot2)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["slot"]["id"], self.slot2.pk)
        self.assertEqual(response.json()["status"], rules.BOOKED)
        self.slot.refresh_from_db()
        self.slot2.refresh_from_db()
        self.assertFalse(self.slot.is_booked)
        self.assertTrue(self.slot2.is_booked)

    def test_cannot_move_to_another_doctor(self):
        other_doctor = make_doctor("doc2@example.com", "Dr. Kamal Uddin")
        response = self.move(make_slot(other_doctor, SUNDAY, time(12), time(12, 15)))
        self.assertEqual(response.status_code, 400)

    def test_cannot_move_to_a_taken_slot(self):
        other = make_patient("other@example.com", "Rina Akter")
        Appointment.objects.create(code="CS-X", patient=other, slot=self.slot2, fee=800)
        self.slot2.is_booked = True
        self.slot2.save()
        self.assertEqual(self.move(self.slot2).status_code, 409)


class TabTests(BookingTestCase):
    def test_tabs_and_counts(self):
        first = self.book(self.slot).json()["id"]
        later = make_slot(self.doctor, SUNDAY + timedelta(days=7), time(10), time(10, 15))
        self.book(later)
        with frozen_now(NOW):
            self.client.post(f"/api/appointments/{first}/cancel/")
            response = self.client.get("/api/appointments/?tab=upcoming")
        data = response.json()
        self.assertEqual(data["counts"], {"upcoming": 1, "completed": 0, "cancelled": 1})
        self.assertEqual(len(data["results"]), 1)
        self.assertTrue(data["results"][0]["can_change"])
