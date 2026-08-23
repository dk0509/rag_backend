from django.db import models


class CreditTransaction(models.Model):
    TYPE_GRANT = "grant"
    TYPE_DEDUCT = "deduct"
    TYPE_CHOICES = [(TYPE_GRANT, "Grant"), (TYPE_DEDUCT, "Deduct")]

    tenant = models.ForeignKey("accounts.Tenant", on_delete=models.CASCADE, related_name="credit_transactions")
    amount = models.PositiveIntegerField()
    type = models.CharField(max_length=16, choices=TYPE_CHOICES)
    reason = models.CharField(max_length=255)
    reference = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["tenant", "-created_at"])]

    def __str__(self):
        return f"{self.type} {self.amount} ({self.tenant_id})"
