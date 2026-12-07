"""Values every template can use: the language, its strings and the clinic's details."""
from django.conf import settings

from .i18n import LANGUAGES, language_of, strings


def ui(request):
    lang = language_of(request)
    return {
        "lang": lang,
        "languages": LANGUAGES,
        "js_strings": strings(lang),
        "clinic_name": getattr(settings, "CARESLOT_CLINIC_NAME", "CareSlot Clinic"),
        "clinic_address": getattr(settings, "CARESLOT_CLINIC_ADDRESS", ""),
        "clinic_phone": getattr(settings, "CARESLOT_CLINIC_PHONE", ""),
    }
