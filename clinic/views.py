"""Clinic API: departments, doctor search, slots and availability (FR-03, FR-05, FR-06).

| Method      | URL                                          | Who        |
|-------------|----------------------------------------------|------------|
| GET         | /api/departments/                            | anyone     |
| GET         | /api/doctors/?department=&q=&date=           | anyone     |
| GET         | /api/doctors/<id>/                           | anyone     |
| GET         | /api/doctors/<id>/slots/?date=YYYY-MM-DD     | anyone     |
| GET, PUT    | /api/doctor/availability/                    | doctor     |
| GET, POST   | /api/admin/departments/                      | admin      |
| PATCH, DEL  | /api/admin/departments/<id>/                 | admin      |
| GET, POST   | /api/admin/doctors/                          | admin      |
| GET, PATCH  | /api/admin/doctors/<id>/                     | admin      |
| POST        | /api/admin/doctors/<id>/reset-password/      | admin      |
| GET, PUT    | /api/admin/doctors/<id>/availability/        | admin      |
"""
from django.db.models import Count, Exists, Min, OuterRef, Q
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsClinicAdmin, IsDoctor
from careslot.exceptions import ServiceError
from careslot.utils import safe_int, safe_parse_date

from . import services
from .models import Department, Doctor, TimeSlot
from .serializers import (
    AvailabilityReplaceSerializer,
    AvailabilitySerializer,
    DepartmentSerializer,
    DoctorAdminSerializer,
    DoctorSerializer,
    TimeSlotSerializer,
)


def bookable_doctors():
    """Active doctors in active departments, with their next free slot date (FR-03.03, FR-06)."""
    return (
        Doctor.objects.select_related("user", "department")
        .filter(user__is_active=True, department__is_active=True)
        .annotate(next_available=Min("slots__slot_date", filter=services.free_slot_q("slots__")))
    )


# --------------------------------------------------------------------------- public

class DepartmentListView(generics.ListAPIView):
    permission_classes = [AllowAny]
    serializer_class = DepartmentSerializer

    def get_queryset(self):
        return Department.objects.filter(is_active=True).annotate(
            doctor_count=Count("doctors", filter=Q(doctors__user__is_active=True))
        )


class DoctorSearchView(generics.ListAPIView):
    """Search by department, by name/specialization text and by a date with free slots (FR-06.01, FR-06.03)."""

    permission_classes = [AllowAny]
    serializer_class = DoctorSerializer

    def get_queryset(self):
        params = self.request.query_params
        doctors = bookable_doctors()
        department = safe_int(params.get("department"))
        if department:
            doctors = doctors.filter(department_id=department)
        text = (params.get("q") or "").strip()
        if text:
            doctors = doctors.filter(
                Q(user__name__icontains=text) | Q(specialization__icontains=text) | Q(department__name__icontains=text)
            )
        day = safe_parse_date(params.get("date"))
        if day:
            free_that_day = TimeSlot.objects.filter(services.free_slot_q(), doctor=OuterRef("pk"), slot_date=day)
            doctors = doctors.filter(Exists(free_that_day))
        return doctors.order_by("user__name")


class DoctorDetailView(generics.RetrieveAPIView):
    permission_classes = [AllowAny]
    serializer_class = DoctorSerializer

    def get_queryset(self):
        return bookable_doctors()


class DoctorSlotsView(APIView):
    """Free slots for one doctor; one day if ``date`` is given, otherwise the whole booking window (FR-06.03)."""

    permission_classes = [AllowAny]

    def get(self, request, pk: int):
        doctor = get_object_or_404(bookable_doctors(), pk=pk)
        raw = request.query_params.get("date")
        day = safe_parse_date(raw)
        if raw and day is None:
            raise ServiceError({"date": "Use the format YYYY-MM-DD."})
        slots = services.free_slots(doctor, day)
        return Response(TimeSlotSerializer(slots, many=True).data)


# --------------------------------------------------------------------------- availability

class AvailabilityMixin:
    """Shared GET / PUT for a doctor's weekly schedule."""

    def get_doctor(self) -> Doctor:  # pragma: no cover - overridden
        raise NotImplementedError

    def get(self, request, *args, **kwargs):
        doctor = self.get_doctor()
        return Response({"periods": AvailabilitySerializer(doctor.availabilities.all(), many=True).data})

    def put(self, request, *args, **kwargs):
        doctor = self.get_doctor()
        serializer = AvailabilityReplaceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        summary = services.replace_availability(doctor, serializer.to_periods())
        periods = AvailabilitySerializer(doctor.availabilities.all(), many=True).data
        return Response({"periods": periods, **summary})


class MyAvailabilityView(AvailabilityMixin, APIView):
    """A doctor manages their own working hours (FR-05.01)."""

    permission_classes = [IsDoctor]

    def get_doctor(self) -> Doctor:
        return get_object_or_404(Doctor, user=self.request.user)


class AdminDoctorAvailabilityView(AvailabilityMixin, APIView):
    permission_classes = [IsClinicAdmin]

    def get_doctor(self) -> Doctor:
        return get_object_or_404(Doctor, pk=self.kwargs["pk"])


# --------------------------------------------------------------------------- admin

class AdminDepartmentListView(generics.ListCreateAPIView):
    permission_classes = [IsClinicAdmin]
    serializer_class = DepartmentSerializer

    def get_queryset(self):
        return Department.objects.annotate(doctor_count=Count("doctors"))


class AdminDepartmentDetailView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [IsClinicAdmin]
    serializer_class = DepartmentSerializer
    http_method_names = ["get", "patch", "delete"]

    def get_queryset(self):
        return Department.objects.annotate(doctor_count=Count("doctors"))

    def perform_update(self, serializer):
        before = serializer.instance.is_active
        department = serializer.save()
        if before != department.is_active:  # deactivating a department closes its doctors' free slots
            for doctor in department.doctors.select_related("user", "department"):
                services.sync_slots(doctor)

    def perform_destroy(self, instance):
        if instance.doctors.exists():
            raise ServiceError("This department still has doctors. Deactivate it instead.",
                               status_code=status.HTTP_409_CONFLICT)
        instance.delete()


class AdminDoctorListView(generics.ListCreateAPIView):
    permission_classes = [IsClinicAdmin]
    serializer_class = DoctorAdminSerializer

    def get_queryset(self):
        doctors = Doctor.objects.select_related("user", "department").order_by("user__name")
        department = safe_int(self.request.query_params.get("department"))
        if department:
            doctors = doctors.filter(department_id=department)
        return doctors

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        data = dict(serializer.data)
        # Shown once so the admin can pass it to the doctor; it must be changed at first login.
        data["temporary_password"] = serializer.temporary_password
        return Response(data, status=status.HTTP_201_CREATED)


class AdminDoctorDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsClinicAdmin]
    serializer_class = DoctorAdminSerializer
    http_method_names = ["get", "patch"]
    queryset = Doctor.objects.select_related("user", "department")


class AdminDoctorResetPasswordView(APIView):
    permission_classes = [IsClinicAdmin]

    def post(self, request, pk: int):
        doctor = get_object_or_404(Doctor, pk=pk)
        return Response({"temporary_password": services.reset_doctor_password(doctor)})
