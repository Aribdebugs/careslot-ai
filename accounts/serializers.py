"""Input validation and JSON output for accounts (FR-01, FR-02)."""
from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from .models import Gender, Patient, Role, User
from .validators import is_valid_bd_mobile, normalize_phone


def clean_phone(value: str) -> str:
    phone = normalize_phone(value)
    if not is_valid_bd_mobile(phone):
        raise serializers.ValidationError("Enter a valid Bangladeshi mobile number, for example 01712345678.")
    return phone


def check_password_strength(password: str, user: User | None = None) -> None:
    """Run Django's password validators and convert errors to DRF format."""
    try:
        password_validation.validate_password(password, user)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(list(exc.messages)) from exc


class RegisterSerializer(serializers.Serializer):
    """Patient self-registration (FR-01.01)."""

    name = serializers.CharField(max_length=100)
    email = serializers.EmailField(max_length=150)
    phone = serializers.CharField(max_length=20)
    gender = serializers.ChoiceField(choices=Gender.choices)
    date_of_birth = serializers.DateField()
    password = serializers.CharField(write_only=True, max_length=128, trim_whitespace=False)

    def validate_name(self, value: str) -> str:
        value = " ".join(value.split())
        if len(value) < 2:
            raise serializers.ValidationError("Please enter your full name.")
        return value

    def validate_email(self, value: str) -> str:
        email = value.strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError("This email is already registered.")
        return email

    def validate_phone(self, value: str) -> str:
        return clean_phone(value)

    def validate_date_of_birth(self, value):
        today = timezone.localdate()
        if value > today:
            raise serializers.ValidationError("Date of birth cannot be in the future.")
        if today.year - value.year > 120:
            raise serializers.ValidationError("Please check the date of birth.")
        return value

    def validate(self, attrs):
        candidate = User(email=attrs.get("email", ""), name=attrs.get("name", ""))
        try:
            check_password_strength(attrs["password"], candidate)
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"password": exc.detail}) from exc
        return attrs

    @transaction.atomic
    def create(self, validated_data) -> User:
        user = User.objects.create_user(
            email=validated_data["email"],
            password=validated_data["password"],
            name=validated_data["name"],
            phone=validated_data["phone"],
            role=Role.PATIENT,
        )
        Patient.objects.create(
            user=user,
            date_of_birth=validated_data["date_of_birth"],
            gender=validated_data["gender"],
        )
        return user


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False)


class UserSerializer(serializers.ModelSerializer):
    """The signed-in user with the profile that matches their role."""

    role_label = serializers.CharField(source="get_role_display", read_only=True)
    profile = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "name", "email", "phone", "role", "role_label", "must_change_password", "profile"]

    def get_profile(self, user):
        if user.role == Role.PATIENT and hasattr(user, "patient_profile"):
            patient = user.patient_profile
            return {
                "patient_id": patient.id,
                "date_of_birth": patient.date_of_birth,
                "gender": patient.gender,
                "address": patient.address,
                "age": patient.age(),
            }
        if user.role == Role.DOCTOR and hasattr(user, "doctor_profile"):
            doctor = user.doctor_profile
            return {
                "doctor_id": doctor.id,
                "department": doctor.department.name,
                "specialization": doctor.specialization,
                "qualification": doctor.qualification,
                "consultation_fee": doctor.consultation_fee,
                "experience_years": doctor.experience_years,
                "photo": doctor.photo_url,
                "rating": doctor.rating,
            }
        return None


class ProfileUpdateSerializer(serializers.Serializer):
    """Fields a user may change on their own profile (FR-02.02).

    Department and consultation fee are deliberately missing: only the
    admin can change those (FR-02.03).
    """

    name = serializers.CharField(max_length=100, required=False)
    phone = serializers.CharField(max_length=20, required=False)
    address = serializers.CharField(max_length=255, required=False, allow_blank=True)
    specialization = serializers.CharField(max_length=100, required=False)
    qualification = serializers.CharField(max_length=150, required=False, allow_blank=True)

    PATIENT_ONLY = {"address"}
    DOCTOR_ONLY = {"specialization", "qualification"}

    def validate_name(self, value: str) -> str:
        value = " ".join(value.split())
        if len(value) < 2:
            raise serializers.ValidationError("Please enter a full name.")
        return value

    def validate_phone(self, value: str) -> str:
        return clean_phone(value)

    def validate(self, attrs):
        user = self.context["user"]
        errors = {}
        for field in attrs:
            if field in self.PATIENT_ONLY and user.role != Role.PATIENT:
                errors[field] = "Only patients have this field."
            if field in self.DOCTOR_ONLY and user.role != Role.DOCTOR:
                errors[field] = "Only doctors have this field."
        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    @transaction.atomic
    def save(self, **kwargs) -> User:
        user = self.context["user"]
        data = self.validated_data
        user_fields = [f for f in ("name", "phone") if f in data]
        for field in user_fields:
            setattr(user, field, data[field])
        if user_fields:
            user.save(update_fields=user_fields)
        if user.role == Role.PATIENT and "address" in data:
            user.patient_profile.address = data["address"]
            user.patient_profile.save(update_fields=["address"])
        if user.role == Role.DOCTOR:
            doctor_fields = [f for f in ("specialization", "qualification") if f in data]
            for field in doctor_fields:
                setattr(user.doctor_profile, field, data[field])
            if doctor_fields:
                user.doctor_profile.save(update_fields=doctor_fields)
        return user


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(trim_whitespace=False)
    new_password = serializers.CharField(trim_whitespace=False, max_length=128)

    def validate_old_password(self, value: str) -> str:
        if not self.context["user"].check_password(value):
            raise serializers.ValidationError("Your current password is incorrect.")
        return value

    def validate(self, attrs):
        if attrs["old_password"] == attrs["new_password"]:
            raise serializers.ValidationError({"new_password": "Choose a password different from the current one."})
        try:
            check_password_strength(attrs["new_password"], self.context["user"])
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"new_password": exc.detail}) from exc
        return attrs
