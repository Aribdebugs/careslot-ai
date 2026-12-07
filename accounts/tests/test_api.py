"""API tests for registration, login, profile and password (FR-01, FR-02).

Run with:  python manage.py test accounts
"""
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import Patient, Role, User
from careslot.testing import PASSWORD, make_admin, make_patient

REGISTER_URL = "/api/auth/register/"
LOGIN_URL = "/api/auth/login/"
ME_URL = "/api/auth/me/"
CHANGE_PASSWORD_URL = "/api/auth/change-password/"


def registration(**overrides):
    data = {
        "name": "Nusrat Jahan",
        "email": "Nusrat@Example.com",
        "phone": "01812345678",
        "gender": "female",
        "date_of_birth": "1998-03-14",
        "password": "Clinic-Booking-2026",
    }
    data.update(overrides)
    return data


class RegistrationTests(APITestCase):
    def test_patient_can_register(self):
        response = self.client.post(REGISTER_URL, registration(), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        user = User.objects.get(email="nusrat@example.com")  # email stored in lower case
        self.assertEqual(user.role, Role.PATIENT)
        self.assertTrue(Patient.objects.filter(user=user).exists())
        self.assertNotEqual(user.password, "Clinic-Booking-2026")  # stored as a hash (FR-01.03)
        self.assertTrue(user.check_password("Clinic-Booking-2026"))

    def test_duplicate_email_is_rejected(self):
        make_patient(email="nusrat@example.com")
        response = self.client.post(REGISTER_URL, registration(), format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("email", response.data)

    def test_invalid_phone_and_future_birth_date_are_rejected(self):
        response = self.client.post(
            REGISTER_URL, registration(phone="12345", date_of_birth="2999-01-01"), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("phone", response.data)
        self.assertIn("date_of_birth", response.data)

    def test_weak_password_is_rejected(self):
        response = self.client.post(REGISTER_URL, registration(password="12345678"), format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", response.data)


class LoginTests(APITestCase):
    def setUp(self):
        self.patient = make_patient()

    def test_login_success_returns_role_dashboard(self):
        response = self.client.post(LOGIN_URL, {"email": "PATIENT@example.com", "password": PASSWORD}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["user"]["role"], Role.PATIENT)
        self.assertEqual(response.data["redirect_to"], "/patient/")
        self.assertEqual(self.client.get(ME_URL).status_code, status.HTTP_200_OK)

    def test_wrong_password_returns_401(self):
        response = self.client.post(LOGIN_URL, {"email": "patient@example.com", "password": "wrong"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_deactivated_account_returns_403(self):
        self.patient.user.is_active = False
        self.patient.user.save()
        response = self.client.post(LOGIN_URL, {"email": "patient@example.com", "password": PASSWORD}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_me_requires_login(self):
        self.assertIn(self.client.get(ME_URL).status_code, (401, 403))


class ProfileTests(APITestCase):
    def test_patient_updates_phone_and_address(self):
        patient = make_patient()
        self.client.force_login(patient.user)
        response = self.client.patch(ME_URL, {"phone": "01911111111", "address": "Uttara"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        patient.refresh_from_db()
        self.assertEqual(patient.user.phone, "01911111111")
        self.assertEqual(patient.address, "Uttara")

    def test_admin_cannot_set_patient_only_field(self):
        admin = make_admin()
        self.client.force_login(admin)
        response = self.client.patch(ME_URL, {"address": "Somewhere"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_change_password(self):
        patient = make_patient()
        self.client.force_login(patient.user)
        response = self.client.post(
            CHANGE_PASSWORD_URL, {"old_password": PASSWORD, "new_password": "Another-Good-Pass-9"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        patient.user.refresh_from_db()
        self.assertTrue(patient.user.check_password("Another-Good-Pass-9"))
        self.assertEqual(self.client.get(ME_URL).status_code, status.HTTP_200_OK)  # still signed in

    def test_change_password_with_wrong_old_password(self):
        patient = make_patient()
        self.client.force_login(patient.user)
        response = self.client.post(
            CHANGE_PASSWORD_URL, {"old_password": "nope", "new_password": "Another-Good-Pass-9"}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
