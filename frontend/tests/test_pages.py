"""Page access rules (FR-01.04).

    python manage.py test frontend
"""
from django.test import TestCase

from careslot.testing import PASSWORD, make_admin, make_patient
from accounts.models import Role, User


class PageAccessTests(TestCase):
    def setUp(self):
        self.patient = make_patient()
        self.doctor = User.objects.create_user(email="doc@example.com", password=PASSWORD, name="Dr. Test", role=Role.DOCTOR)
        self.admin = make_admin()

    def login(self, user):
        self.client.login(email=user.email, password=PASSWORD)

    def test_public_pages_render_and_set_csrf_cookie(self):
        for url in ("/", "/login/", "/register/", "/doctors/"):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)
            self.assertIn("csrftoken", response.cookies)

    def test_private_page_redirects_to_login(self):
        self.assertRedirects(self.client.get("/patient/"), "/login/?next=/patient/", fetch_redirect_response=False)

    def test_each_role_reaches_only_its_pages(self):
        cases = [
            (self.patient.user, "/patient/", "/admin-panel/"),
            (self.doctor, "/doctor/", "/patient/"),
            (self.admin, "/admin-panel/", "/doctor/"),
        ]
        for user, own, other in cases:
            self.client.logout()
            self.login(user)
            self.assertEqual(self.client.get(own).status_code, 200, own)
            self.assertRedirects(self.client.get(other), own, fetch_redirect_response=False)

    def test_staff_get_the_sidebar_and_patients_the_top_navigation(self):
        self.login(self.admin)
        self.assertContains(self.client.get("/admin-panel/"), 'class="sidebar"')
        self.client.logout()
        self.login(self.patient.user)
        self.assertContains(self.client.get("/profile/"), 'class="pill-nav"')

    def test_must_change_password_goes_to_profile_first(self):
        self.doctor.must_change_password = True
        self.doctor.save()
        self.login(self.doctor)
        self.assertRedirects(self.client.get("/doctor/"), "/profile/?change_password=1", fetch_redirect_response=False)
        self.assertEqual(self.client.get("/profile/").status_code, 200)

    def test_signed_in_user_skips_login_page(self):
        self.login(self.patient.user)
        self.assertRedirects(self.client.get("/login/"), "/patient/", fetch_redirect_response=False)
