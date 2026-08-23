from django.contrib import admin

from accounts.models import Tenant, User


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "plan", "credits_balance", "api_key_prefix", "created_at")
    search_fields = ("name",)


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("id", "email", "tenant", "role", "is_superuser", "is_staff")
    list_filter = ("role", "is_superuser", "is_staff")
    search_fields = ("email",)
    ordering = ("email",)
