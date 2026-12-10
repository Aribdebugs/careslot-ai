from django.urls import path

from . import views

urlpatterns = [
    path("appointments/", views.MyAppointmentsView.as_view(), name="my-appointments"),
    path("appointments/<int:pk>/", views.AppointmentDetailView.as_view(), name="appointment-detail"),
    path("appointments/<int:pk>/cancel/", views.CancelAppointmentView.as_view(), name="appointment-cancel"),
    path("appointments/<int:pk>/reschedule/", views.RescheduleAppointmentView.as_view(),
         name="appointment-reschedule"),
]
