from rest_framework.permissions import BasePermission

from accounts.models import Permission, User


class IsTenantUser(BasePermission):
    message = "A tenant account is required."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and getattr(request, "tenant", None))


class IsTenantOwner(IsTenantUser):
    message = "Only the tenant owner can do this."

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.role == User.ROLE_OWNER


class HasPermissionCode(IsTenantUser):
    permission_code = ""
    message = "You do not have permission to do this."

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.user.has_perm_code(self.permission_code)


class CanManageKnowledgeBases(HasPermissionCode):
    permission_code = Permission.MANAGE_KNOWLEDGE_BASES
    message = "You cannot manage knowledge bases."


class CanAddDocuments(HasPermissionCode):
    permission_code = Permission.ADD_DOCUMENTS
    message = "You cannot add or delete documents."


class IsSuperUser(BasePermission):
    message = "Superuser access required."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_superuser)


class TenantScopedMixin:
    def get_queryset(self):
        return super().get_queryset().filter(tenant=self.request.tenant)
