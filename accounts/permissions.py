from rest_framework.permissions import BasePermission


class IsTenantUser(BasePermission):
    message = "A tenant account is required."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and getattr(request, "tenant", None))


class IsSuperUser(BasePermission):
    message = "Superuser access required."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_superuser)


class TenantScopedMixin:
    def get_queryset(self):
        return super().get_queryset().filter(tenant=self.request.tenant)
