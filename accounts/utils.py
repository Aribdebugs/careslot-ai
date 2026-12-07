"""Helpers related to signed-in users."""
from .models import Role

HOME_URLS = {
    Role.PATIENT: "/patient/",
    Role.DOCTOR: "/doctor/",
    Role.ADMIN: "/admin-panel/",
}


def home_url_for(user) -> str:
    """Page a user lands on after signing in (FR-01: role-based dashboards)."""
    if getattr(user, "must_change_password", False):
        return "/profile/?change_password=1"
    return HOME_URLS.get(getattr(user, "role", None), "/")
