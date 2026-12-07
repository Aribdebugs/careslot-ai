"""API tests for departments, doctor search, slots and availability.

    python manage.py test clinic
"""
from datetime import date, time, timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from careslot.testing import (
    aware, frozen_now, make_admin, make_department, make_doctor, make_patient, make_slot,
)
from clinic.models import TimeSlot
from clinic.services import sync_slots

# A fixed "now": Thursday 26 November 2026, 08:00 in Dhaka.
NOW_DAY = date(2026, 11, 26)
NOW = aware(NOW_DAY, time(8, 0))
SUNDAY = NOW_DAY + timedelta(days=3)  # 29 November 2026


class DoctorSearchTests(APITestCase):
    def setUp(self):
        self.medicine = make_department("Medicine")
        self.child = make_department("Paediatrics")
        self.doc_a = make_doctor("a@example.com", "Dr. Nusrat Jahan", self.medicine)
        self.doc_b = make_doctor("b@example.com", "Dr. Kamal Uddin", self.child)

    def test_departments_are_public(self):
        response = self.client.get("/api/departments/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([d["name"] for d in response.json()], ["Medicine", "Paediatrics"])

    def test_filter_by_department_and_text(self):
        response = self.client.get(f"/api/doctors/?department={self.child.pk}")
        self.assertEqual([d["name"] for d in response.json()], ["Dr. Kamal Uddin"])
        response = self.client.get("/api/doctors/?q=nusrat")
        self.assertEqual([d["name"] for d in response.json()], ["Dr. Nusrat Jahan"])

    def test_card_has_photo_experience_and_bio(self):
        self.doc_a.experience_years = 12
        self.doc_a.bio = "Fever, diabetes and blood pressure."
        self.doc_a.save()
        data = self.client.get(f"/api/doctors/{self.doc_a.pk}/").json()
        self.assertEqual(data["experience_years"], 12)
        self.assertIsNone(data["photo"])  # no photo: the page shows initials
        self.assertIn("diabetes", data["bio"])

    def test_inactive_doctor_is_hidden(self):
        self.doc_b.user.is_active = False
        self.doc_b.user.save()
        self.assertEqual(len(self.client.get("/api/doctors/").json()), 1)

    def test_filter_by_date_and_next_available(self):
        with frozen_now(NOW):
            make_slot(self.doc_a, SUNDAY)
            response = self.client.get(f"/api/doctors/?date={SUNDAY}")
        self.assertEqual([d["name"] for d in response.json()], ["Dr. Nusrat Jahan"])
        self.assertEqual(response.json()[0]["next_available"], str(SUNDAY))

    def test_slots_endpoint_hides_booked_closed_and_past_slots(self):
        with frozen_now(NOW):
            make_slot(self.doc_a, SUNDAY, time(10), time(10, 15))
            make_slot(self.doc_a, SUNDAY, time(10, 15), time(10, 30), is_booked=True)
            make_slot(self.doc_a, SUNDAY, time(10, 30), time(10, 45), is_open=False)
            make_slot(self.doc_a, NOW_DAY, time(7, 0), time(7, 15))  # already started
            response = self.client.get(f"/api/doctors/{self.doc_a.pk}/slots/")
        self.assertEqual([s["start_time"] for s in response.json()], ["10:00"])

    def test_bad_date_is_rejected(self):
        response = self.client.get(f"/api/doctors/{self.doc_a.pk}/slots/?date=2026-02-30")
        self.assertEqual(response.status_code, 400)


class AvailabilityTests(APITestCase):
    def setUp(self):
        self.doctor = make_doctor()
        self.client.force_authenticate(user=self.doctor.user)

    def put(self, periods):
        return self.client.put("/api/doctor/availability/", {"periods": periods}, format="json")

    def test_saving_availability_generates_slots(self):
        with frozen_now(NOW):
            response = self.put([{"weekday": 6, "start_time": "09:00", "end_time": "10:00", "slot_minutes": 15}])
        self.assertEqual(response.status_code, 200, response.content)
        # 4 Sundays in the 28-day window x 4 slots
        self.assertEqual(response.json()["slots"]["created"], 16)
        self.assertEqual(TimeSlot.objects.filter(doctor=self.doctor, slot_date=SUNDAY).count(), 4)

    def test_overlapping_periods_are_rejected(self):
        response = self.put([
            {"weekday": 6, "start_time": "09:00", "end_time": "12:00", "slot_minutes": 15},
            {"weekday": 6, "start_time": "11:00", "end_time": "13:00", "slot_minutes": 15},
        ])
        self.assertEqual(response.status_code, 400)
        self.assertIn("overlaps", str(response.json()))

    def test_removing_a_day_closes_free_slots_but_keeps_bookings(self):
        with frozen_now(NOW):
            self.put([{"weekday": 6, "start_time": "09:00", "end_time": "10:00", "slot_minutes": 15}])
            TimeSlot.objects.filter(doctor=self.doctor, slot_date=SUNDAY, start_time=time(9)).update(is_booked=True)
            response = self.put([])
        self.assertEqual(response.json()["affected_bookings"], 1)
        sunday = TimeSlot.objects.filter(doctor=self.doctor, slot_date=SUNDAY)
        self.assertTrue(sunday.get(start_time=time(9)).is_open)  # booked slot untouched
        self.assertEqual(sunday.filter(is_open=True).count(), 1)

    def test_sync_is_idempotent(self):
        with frozen_now(NOW):
            self.put([{"weekday": 6, "start_time": "09:00", "end_time": "10:00", "slot_minutes": 15}])
            result = sync_slots(self.doctor)
        self.assertEqual(result.as_dict(), {"created": 0, "reopened": 0, "closed": 0})

    def test_patients_cannot_edit_availability(self):
        self.client.logout()
        patient = make_patient()
        self.client.force_authenticate(user=patient.user)
        self.assertEqual(self.put([]).status_code, 403)


class AdminDoctorTests(APITestCase):
    def setUp(self):
        self.admin = make_admin()
        self.department = make_department()
        self.client.force_authenticate(user=self.admin)

    def test_create_doctor_returns_temporary_password(self):
        response = self.client.post("/api/admin/doctors/", {
            "name": "Dr. Farhana Akter", "email": "Farhana@Example.com", "phone": "01911223344",
            "department": self.department.pk, "specialization": "Cardiology", "consultation_fee": "1000.00",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        data = response.json()
        self.assertEqual(data["email"], "farhana@example.com")
        self.assertTrue(data["temporary_password"])
        login = self.client.post("/api/auth/login/", {"email": data["email"], "password": data["temporary_password"]},
                                 format="json")
        self.assertIn("change_password", login.json()["redirect_to"])

    def test_deactivating_doctor_closes_free_slots(self):
        doctor = make_doctor(department=self.department)
        tomorrow = timezone.localdate() + timedelta(days=1)
        make_slot(doctor, tomorrow)
        response = self.client.patch(f"/api/admin/doctors/{doctor.pk}/", {"is_active": False}, format="json")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(TimeSlot.objects.get(doctor=doctor).is_open)

    def test_department_with_doctors_cannot_be_deleted(self):
        make_doctor(department=self.department)
        response = self.client.delete(f"/api/admin/departments/{self.department.pk}/")
        self.assertEqual(response.status_code, 409)

    def test_non_admin_is_forbidden(self):
        self.client.logout()
        doctor = make_doctor(department=self.department)
        self.client.force_authenticate(user=doctor.user)
        self.assertEqual(self.client.get("/api/admin/doctors/").status_code, 403)
