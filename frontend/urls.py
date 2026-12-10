"""Page URLs. Pages not built yet show a short "arrives on Day N" placeholder."""
from django.urls import path

from .views import ADMIN, DOCTOR, PATIENT, page

SOON = "welcome.html"

urlpatterns = [
    # Public
    path("", page("home.html", "Book a doctor", public=True), name="home"),
    path("login/", page("login.html", "Sign in", public=True, guests_only=True), name="login"),
    path("register/", page("register.html", "Create an account", public=True, guests_only=True), name="register"),
    path("doctors/", page("doctors.html", "Find a doctor", public=True), name="doctors"),
    path("book/<int:doctor_id>/", page("book.html", "Book an appointment", public=True), name="book"),
    # Any signed-in user
    path("profile/", page("profile.html", "My profile"), name="profile"),
    # Patient
    path("patient/", page("patient_appointments.html", "My appointments", (PATIENT,)), name="patient-home"),
    # Doctor
    path("doctor/", page(SOON, "Dashboard", (DOCTOR,), arrives_on=7), name="doctor-home"),
    path("doctor/availability/", page(SOON, "Working hours", (DOCTOR,), arrives_on=7), name="doctor-availability"),
    # Admin
    path("admin-panel/", page(SOON, "Overview", (ADMIN,), arrives_on=9), name="admin-home"),
    path("admin-panel/appointments/", page(SOON, "Appointments", (ADMIN,), arrives_on=9), name="admin-appointments"),
    path("admin-panel/high-risk/", page(SOON, "High risk", (ADMIN,), arrives_on=9), name="admin-high-risk"),
    path("admin-panel/doctors/", page(SOON, "Doctors", (ADMIN,), arrives_on=10), name="admin-doctors"),
    path("admin-panel/departments/", page(SOON, "Departments", (ADMIN,), arrives_on=10), name="admin-departments"),
    path("admin-panel/patients/", page(SOON, "Patients", (ADMIN,), arrives_on=10), name="admin-patients"),
    path("admin-panel/reports/", page(SOON, "Reports", (ADMIN,), arrives_on=10), name="admin-reports"),
]
