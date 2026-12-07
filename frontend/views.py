"""HTML page views.

The pages are thin: each one renders a template, and the page's JavaScript
loads its data from the REST API. These views only decide who may open which
page (FR-01.04) and send everyone else to the right place:

* not signed in            -> /login/?next=<page>
* must change password     -> /profile/?change_password=1 (new doctors, FR-03.02)
* wrong role               -> that user's own home page
"""
from django.conf import settings
from django.shortcuts import redirect, render
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import ensure_csrf_cookie

from accounts.models import Role
from accounts.utils import home_url_for

PATIENT, DOCTOR, ADMIN = Role.PATIENT, Role.DOCTOR, Role.ADMIN


@method_decorator(ensure_csrf_cookie, name="dispatch")
class Page(View):
    """Render ``template`` for the allowed ``roles`` (empty = any signed-in user)."""

    template = ""
    title = ""
    roles: tuple = ()
    public = False
    guests_only = False  # sign-in and register: signed-in users go to their home page
    arrives_on = None    # placeholder pages: the day the real page is built

    def get(self, request, **kwargs):
        user = request.user
        if self.guests_only and user.is_authenticated:
            return redirect(home_url_for(user))
        if not self.public:
            if not user.is_authenticated:
                return redirect(f"{settings.LOGIN_URL}?next={request.get_full_path()}")
            if user.must_change_password and request.path != "/profile/":
                return redirect("/profile/?change_password=1")
            if self.roles and user.role not in self.roles:
                return redirect(home_url_for(user))
        context = {
            "title": self.title,
            "kwargs": kwargs,
            "arrives_on": self.arrives_on,
            # Doctors and admins get the sidebar layout; guests and patients the top-navigation layout.
            "sidebar_shell": user.is_authenticated and user.role in (DOCTOR, ADMIN),
        }
        return render(request, f"frontend/{self.template}", context)


def page(template: str, title: str, roles: tuple = (), **options):
    return Page.as_view(template=template, title=title, roles=roles, **options)
