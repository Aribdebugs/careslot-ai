"""JSON input and output for departments, doctors, availability and slots."""
from django.db import transaction
from rest_framework import serializers

from accounts.models import User
from accounts.serializers import clean_phone

from .models import Availability, Department, Doctor, TimeSlot
from .scheduling import MAX_SLOT_MINUTES, MIN_SLOT_MINUTES, WEEKDAY_NAMES, Period
from . import services


class DepartmentSerializer(serializers.ModelSerializer):
    doctor_count = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = Department
        fields = ["id", "name", "description", "is_active", "doctor_count"]

    def validate_name(self, value: str) -> str:
        value = " ".join(value.split())
        clash = Department.objects.filter(name__iexact=value)
        if self.instance is not None:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError("A department with this name already exists.")
        return value


class DepartmentBriefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ["id", "name"]


class DoctorSerializer(serializers.ModelSerializer):
    """Public doctor card used by search and the doctor profile page (FR-06.01, FR-06.02)."""

    name = serializers.CharField(source="user.name", read_only=True)
    department = DepartmentBriefSerializer(read_only=True)
    photo = serializers.CharField(source="photo_url", read_only=True, allow_null=True)
    next_available = serializers.DateField(read_only=True, required=False, allow_null=True)

    class Meta:
        model = Doctor
        fields = [
            "id", "name", "photo", "department", "specialization", "qualification", "experience_years", "bio",
            "consultation_fee", "avg_consult_minutes", "rating", "rating_count", "next_available",
        ]


class DoctorAdminSerializer(serializers.ModelSerializer):
    """Admin create / update of a doctor, including the linked user account (FR-03.02, FR-03.03)."""

    name = serializers.CharField(source="user.name", max_length=100)
    email = serializers.EmailField(source="user.email", max_length=150)
    phone = serializers.CharField(source="user.phone", max_length=20)
    is_active = serializers.BooleanField(source="user.is_active", default=True)
    department = serializers.PrimaryKeyRelatedField(queryset=Department.objects.all())
    department_name = serializers.CharField(source="department.name", read_only=True)

    class Meta:
        model = Doctor
        fields = [
            "id", "name", "email", "phone", "is_active", "department", "department_name", "specialization",
            "qualification", "experience_years", "bio", "photo", "consultation_fee", "avg_consult_minutes",
            "rating", "rating_count",
        ]
        read_only_fields = ["avg_consult_minutes", "rating", "rating_count", "photo"]

    photo = serializers.CharField(source="photo_url", read_only=True, allow_null=True)

    def validate_email(self, value: str) -> str:
        email = value.strip().lower()
        clash = User.objects.filter(email__iexact=email)
        if self.instance is not None:
            clash = clash.exclude(pk=self.instance.user_id)
        if clash.exists():
            raise serializers.ValidationError("This email is already used by another account.")
        return email

    def validate_phone(self, value: str) -> str:
        return clean_phone(value)

    def validate_consultation_fee(self, value):
        if value < 0:
            raise serializers.ValidationError("Fee cannot be negative.")
        return value

    def create(self, validated_data):
        user_data = validated_data.pop("user")
        doctor, password = services.create_doctor(
            name=user_data["name"], email=user_data["email"], phone=user_data["phone"],
            is_active=user_data.get("is_active", True), **validated_data,
        )
        self.temporary_password = password
        return doctor

    @transaction.atomic
    def update(self, instance: Doctor, validated_data):
        was_bookable = instance.is_bookable  # read before the user's fields change
        user_data = validated_data.pop("user", {})
        user = instance.user
        for field, value in user_data.items():
            setattr(user, field, value)
        user.save()
        instance = super().update(instance, validated_data)
        instance.refresh_from_db()
        if was_bookable != instance.is_bookable:
            services.sync_slots(instance)  # closes or reopens free slots (FR-03.03)
        return instance


class AvailabilitySerializer(serializers.ModelSerializer):
    weekday_name = serializers.SerializerMethodField()
    slot_minutes = serializers.IntegerField(min_value=MIN_SLOT_MINUTES, max_value=MAX_SLOT_MINUTES, default=15)
    weekday = serializers.IntegerField(min_value=0, max_value=6)

    class Meta:
        model = Availability
        fields = ["weekday", "weekday_name", "start_time", "end_time", "slot_minutes"]

    def get_weekday_name(self, obj) -> str:
        return WEEKDAY_NAMES[obj.weekday]


class AvailabilityReplaceSerializer(serializers.Serializer):
    """``PUT {"periods": [...]}`` - the full weekly schedule replaces the old one."""

    periods = AvailabilitySerializer(many=True, allow_empty=True)

    def to_periods(self) -> list[Period]:
        return [
            Period(p["weekday"], p["start_time"], p["end_time"], p.get("slot_minutes", 15))
            for p in self.validated_data["periods"]
        ]


class TimeSlotSerializer(serializers.ModelSerializer):
    class Meta:
        model = TimeSlot
        fields = ["id", "slot_date", "start_time", "end_time", "is_booked", "is_open"]
