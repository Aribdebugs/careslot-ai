from django.contrib import admin

from .models import Availability, Department, Doctor, TimeSlot


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)


class AvailabilityInline(admin.TabularInline):
    model = Availability
    extra = 0


@admin.register(Doctor)
class DoctorAdmin(admin.ModelAdmin):
    list_display = ("name", "department", "specialization", "experience_years", "consultation_fee", "rating")
    list_filter = ("department",)
    search_fields = ("user__name", "user__email", "specialization")
    inlines = [AvailabilityInline]


@admin.register(TimeSlot)
class TimeSlotAdmin(admin.ModelAdmin):
    list_display = ("doctor", "slot_date", "start_time", "end_time", "is_booked", "is_open")
    list_filter = ("is_booked", "is_open", "doctor")
    date_hierarchy = "slot_date"
