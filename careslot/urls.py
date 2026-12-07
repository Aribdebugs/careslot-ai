"""Root URL configuration.

* ``/api/...``          JSON REST API used by the JavaScript frontend
* ``/django-admin/``    Django's built-in admin site (for developers only)
* everything else       HTML pages served by the ``frontend`` app
"""
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("api/", include("accounts.urls")),
    path("", include("frontend.urls")),
]
