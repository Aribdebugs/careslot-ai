"""Role-based permission classes for the REST API (FR-01.04, NFR-01).

Use them on views, for example ``permission_classes = [IsPatient]`` or,
combined, ``permission_classes = [IsPatient | IsClinicAdmin]``.
"""
from rest_framework.permissions import BasePermission

from .models import Role


class HasRole(BasePermission):
    """Allows access only to signed-in, active users with ``role``."""

    role: str = ""
    message = "You do not have permission to perform this action."

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(user and user.is_authenticated and user.is_active and user.role == self.role)


class IsPatient(HasRole):
    role = Role.PATIENT
    message = "Only patients can do this."


class IsDoctor(HasRole):
    role = Role.DOCTOR
    message = "Only doctors can do this."


class IsClinicAdmin(HasRole):
    role = Role.ADMIN
    message = "Only clinic administrators can do this."
