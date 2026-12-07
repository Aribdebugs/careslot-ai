from django.urls import path

from . import views

urlpatterns = [
    # Public
    path("departments/", views.DepartmentListView.as_view(), name="department-list"),
    path("doctors/", views.DoctorSearchView.as_view(), name="doctor-search"),
    path("doctors/<int:pk>/", views.DoctorDetailView.as_view(), name="doctor-detail"),
    path("doctors/<int:pk>/slots/", views.DoctorSlotsView.as_view(), name="doctor-slots"),
    # Doctor
    path("doctor/availability/", views.MyAvailabilityView.as_view(), name="my-availability"),
    # Admin
    path("admin/departments/", views.AdminDepartmentListView.as_view(), name="admin-department-list"),
    path("admin/departments/<int:pk>/", views.AdminDepartmentDetailView.as_view(), name="admin-department-detail"),
    path("admin/doctors/", views.AdminDoctorListView.as_view(), name="admin-doctor-list"),
    path("admin/doctors/<int:pk>/", views.AdminDoctorDetailView.as_view(), name="admin-doctor-detail"),
    path("admin/doctors/<int:pk>/reset-password/", views.AdminDoctorResetPasswordView.as_view(),
         name="admin-doctor-reset-password"),
    path("admin/doctors/<int:pk>/availability/", views.AdminDoctorAvailabilityView.as_view(),
         name="admin-doctor-availability"),
]
