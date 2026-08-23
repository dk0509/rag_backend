from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("accounts.urls")),
    path("api/", include("billing.urls")),
    path("api/", include("knowledge.urls")),
    path("api/", include("rag.urls")),
    path("api/admin/", include("accounts.admin_urls")),
]
