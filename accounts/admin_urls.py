from django.urls import path
from rest_framework.routers import DefaultRouter

from accounts.admin_api import AdminTenantViewSet, AnalyticsView

router = DefaultRouter()
router.register("tenants", AdminTenantViewSet, basename="admin-tenant")

urlpatterns = [
    path("analytics/", AnalyticsView.as_view(), name="admin-analytics"),
] + router.urls
