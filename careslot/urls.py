"""Root URL configuration.

* ``/api/...``          JSON REST API used by the JavaScript frontend
* ``/django-admin/``    Django's built-in admin site (for developers only)
* everything else       HTML pages served by the ``frontend`` app
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("api/", include("accounts.urls")),
    path("api/", include("clinic.urls")),
    path("api/", include("appointments.urls")),
    path("", include("frontend.urls")),
]

if settings.DEBUG:  # doctor photos during development
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
