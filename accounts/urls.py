from django.urls import path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from accounts.views import APIKeyViewSet, AuthViewSet, ConfigView, MemberViewSet, PermissionCatalogView

router = DefaultRouter()
router.register("auth/api-key", APIKeyViewSet, basename="api-key")
router.register("members", MemberViewSet, basename="member")

urlpatterns = [
    path("auth/signup/", AuthViewSet.as_view({"post": "signup"}), name="signup"),
    path("auth/login/", TokenObtainPairView.as_view(), name="login"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("auth/me/", AuthViewSet.as_view({"get": "me"}), name="me"),
    path("auth/api-key/rotate/", APIKeyViewSet.as_view({"post": "rotate"}), name="api-key-rotate"),
    path("config/", ConfigView.as_view(), name="config"),
    path("permissions/", PermissionCatalogView.as_view(), name="permissions"),
] + router.urls
