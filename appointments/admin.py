from django.contrib import admin

from .models import Appointment


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("code", "patient", "doctor_name", "slot", "status", "fee", "booked_at")
    list_filter = ("status", "slot__doctor")
    search_fields = ("code", "patient__user__name", "patient__user__email")
    raw_id_fields = ("patient", "slot")
    readonly_fields = ("booked_at",)

    @admin.display(description="Doctor")
    def doctor_name(self, obj):
        return obj.slot.doctor.name
