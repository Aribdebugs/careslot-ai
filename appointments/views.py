"""Appointment API for patients (FR-07, FR-08, FR-09).

| Method | URL                                     | Who               |
|--------|-----------------------------------------|-------------------|
| GET    | /api/appointments/?tab=upcoming         | patient (own)     |
| POST   | /api/appointments/                      | patient           |
| GET    | /api/appointments/<id>/                 | patient, doctor, admin (own / any) |
| POST   | /api/appointments/<id>/cancel/          | patient (own), admin |
| POST   | /api/appointments/<id>/reschedule/      | patient (own)     |

Other users' appointments answer 404, not 403, so their existence is not revealed (NFR-01).
"""
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role
from accounts.permissions import IsClinicAdmin, IsPatient

from . import rules, services
from .models import Appointment
from .serializers import (
    BookingSerializer,
    DoctorAppointmentSerializer,
    PatientAppointmentSerializer,
    RescheduleSerializer,
)

TABS = {
    "upcoming": Q(status__in=rules.UPCOMING_STATUSES),
    "completed": Q(status__in=(rules.COMPLETED, rules.NO_SHOW)),
    "cancelled": Q(status=rules.CANCELLED),
}

BASE_RELATED = ("slot__doctor__user", "slot__doctor__department", "patient__user")


def appointments_for(user):
    """Appointments the signed-in user may see (NFR-01)."""
    queryset = Appointment.objects.select_related(*BASE_RELATED)
    if user.role == Role.ADMIN:
        return queryset
    if user.role == Role.DOCTOR:
        return queryset.filter(slot__doctor__user=user)
    return queryset.filter(patient__user=user)


def serializer_for(user):
    if user.role in (Role.ADMIN, Role.DOCTOR):
        return DoctorAppointmentSerializer
    return PatientAppointmentSerializer


class MyAppointmentsView(APIView):
    """List the patient's appointments by tab with counts (FR-09.01), or book a new one (FR-07)."""

    permission_classes = [IsPatient]

    def get(self, request):
        mine = appointments_for(request.user)
        counts = mine.aggregate(**{name: Count("pk", filter=condition) for name, condition in TABS.items()})
        tab = request.query_params.get("tab", "upcoming")
        if tab not in TABS:
            tab = "upcoming"
        ordering = ["slot__slot_date", "slot__start_time"]
        if tab != "upcoming":
            ordering = ["-slot__slot_date", "-slot__start_time"]
        items = mine.filter(TABS[tab]).order_by(*ordering)
        return Response({"tab": tab, "counts": counts, "results": PatientAppointmentSerializer(items, many=True).data})

    def post(self, request):
        serializer = BookingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        appointment = services.book_appointment(
            request.user.patient_profile, serializer.validated_data["slot"], serializer.validated_data["concerns"]
        )
        appointment = appointments_for(request.user).get(pk=appointment.pk)
        return Response(PatientAppointmentSerializer(appointment).data, status=status.HTTP_201_CREATED)


class AppointmentDetailView(APIView):
    def get(self, request, pk: int):
        appointment = get_object_or_404(appointments_for(request.user), pk=pk)
        return Response(serializer_for(request.user)(appointment).data)


class CancelAppointmentView(APIView):
    """Patients cancel their own booking; admins can cancel any (FR-08.01, FR-08.04)."""

    permission_classes = [IsPatient | IsClinicAdmin]

    def post(self, request, pk: int):
        appointment = get_object_or_404(appointments_for(request.user), pk=pk)
        services.cancel_appointment(appointment)
        appointment = appointments_for(request.user).get(pk=pk)
        return Response(serializer_for(request.user)(appointment).data)


class RescheduleAppointmentView(APIView):
    """Move a booking to another free time with the same doctor (FR-08.03)."""

    permission_classes = [IsPatient]

    def post(self, request, pk: int):
        appointment = get_object_or_404(appointments_for(request.user), pk=pk)
        serializer = RescheduleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.reschedule_appointment(appointment, serializer.validated_data["slot"])
        appointment = appointments_for(request.user).get(pk=pk)
        return Response(PatientAppointmentSerializer(appointment).data)
