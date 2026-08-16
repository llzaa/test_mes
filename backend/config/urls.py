from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path

from apps.inventory.admin_views import documents_journal
from config.api import api

urlpatterns = [
    # Custom admin views MUST come BEFORE /admin/ — otherwise the catch-all
    # admin.site.urls pattern matches first and 404s.
    path(
        "admin/documents-journal/",
        documents_journal,
        name="documents_journal",
    ),
    path("admin/", admin.site.urls),
    path("api/", api.urls),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
