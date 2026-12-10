"""JSON output for appointments, shaped per role.

* Patients see their doctor, but never a risk score (FR-11.05).
* Doctors see their patient's name, age and gender.
* Admins see everything (risk, reminders and payment are added on Days 8 and 9).
"""
from django.conf import settings
from django.utils import timezone
from rest_framework import serializers

from . import rules
from .models import Appointment


class SlotBriefSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    slot_date = serializers.DateField()
    start_time = serializers.TimeField()
    end_time = serializers.TimeField()


def doctor_brief(appointment: Appointment) -> dict:
    doctor = appointment.slot.doctor
    return {
        "id": doctor.pk,
        "name": doctor.user.name,
        "photo": doctor.photo_url,
        "specialization": doctor.specialization,
        "department": doctor.department.name,
    }


def patient_brief(appointment: Appointment) -> dict:
    patient = appointment.patient
    return {
        "id": patient.pk,
        "name": patient.user.name,
        "age": patient.age(),
        "gender": patient.get_gender_display(),
    }


class AppointmentSerializer(serializers.ModelSerializer):
    """Fields every role may see."""

    status_label = serializers.CharField(source="get_status_display", read_only=True)
    slot = SlotBriefSerializer(read_only=True)
    doctor = serializers.SerializerMethodField()

    class Meta:
        model = Appointment
        fields = [
            "id", "code", "status", "status_label", "concerns", "fee", "slot", "doctor",
            "booked_at", "started_at", "completed_at", "cancelled_at",
        ]

    def get_doctor(self, obj) -> dict:
        return doctor_brief(obj)


class PatientAppointmentSerializer(AppointmentSerializer):
    """What a patient sees on "My appointments" (FR-09.02)."""

    can_change = serializers.SerializerMethodField()

    class Meta(AppointmentSerializer.Meta):
        fields = AppointmentSerializer.Meta.fields + ["can_change"]

    def get_can_change(self, obj) -> bool:
        return obj.status == rules.BOOKED and obj.starts_at() > timezone.now()


class DoctorAppointmentSerializer(AppointmentSerializer):
    """A row on the doctor's daily schedule (FR-10.01)."""

    patient = serializers.SerializerMethodField()
    no_show_allowed_from = serializers.SerializerMethodField()

    class Meta(AppointmentSerializer.Meta):
        fields = AppointmentSerializer.Meta.fields + ["patient", "no_show_allowed_from"]

    def get_patient(self, obj) -> dict:
        return patient_brief(obj)

    def get_no_show_allowed_from(self, obj):
        if obj.status != rules.BOOKED:
            return None
        moment = rules.no_show_allowed_from(obj.starts_at(), settings.CARESLOT_NO_SHOW_GRACE_MINUTES)
        return timezone.localtime(moment).strftime("%H:%M")


# --------------------------------------------------------------------------- input

class BookingSerializer(serializers.Serializer):
    slot = serializers.IntegerField(min_value=1)
    concerns = serializers.CharField(required=False, allow_blank=True, max_length=rules.MAX_CONCERNS_LENGTH,
                                     default="")


class RescheduleSerializer(serializers.Serializer):
    slot = serializers.IntegerField(min_value=1)
