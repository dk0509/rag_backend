from django.contrib import admin

from billing.models import CreditTransaction


@admin.register(CreditTransaction)
class CreditTransactionAdmin(admin.ModelAdmin):
    list_display = ("id", "tenant", "type", "amount", "reason", "created_at")
    list_filter = ("type",)
    search_fields = ("reason", "tenant__name")
