from django.contrib import admin

from accounts.models import Permission, Tenant, User, UserPermission


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "plan", "credits_balance", "api_key_prefix", "created_at")
    search_fields = ("name",)


class UserPermissionInline(admin.TabularInline):
    model = UserPermission
    extra = 0


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("id", "email", "tenant", "role", "is_superuser")
    list_filter = ("role", "is_superuser")
    search_fields = ("email",)
    ordering = ("email",)
    inlines = [UserPermissionInline]


@admin.register(Permission)
class PermissionAdmin(admin.ModelAdmin):
    list_display = ("id", "code", "name")
    search_fields = ("code", "name")
