"""Django admin registrations (developer tool at /django-admin/).

Clinic staff use the CareSlot admin panel instead; this is for debugging.
Passwords are not editable here: use the app's change-password page or
``python manage.py changepassword <email>``.
"""
from django.contrib import admin

from .models import Patient, User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("email", "name", "role", "is_active", "is_staff", "created_at")
    list_filter = ("role", "is_active", "is_staff")
    search_fields = ("email", "name", "phone")
    ordering = ("email",)
    exclude = ("password", "groups", "user_permissions")
    readonly_fields = ("last_login", "created_at")


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ("user", "gender", "date_of_birth")
    search_fields = ("user__name", "user__email", "user__phone")
    list_filter = ("gender",)
