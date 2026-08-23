from django.db import transaction

from accounts.models import Tenant
from billing.exceptions import InsufficientCredits
from billing.models import CreditTransaction


def grant_credits(tenant, amount, reason, reference=""):
    if amount <= 0:
        raise ValueError("amount must be positive")
    with transaction.atomic():
        tenant = Tenant.objects.select_for_update().get(pk=tenant.pk)
        tenant.credits_balance += amount
        tenant.save(update_fields=["credits_balance"])
        return CreditTransaction.objects.create(
            tenant=tenant, amount=amount, type=CreditTransaction.TYPE_GRANT, reason=reason, reference=reference,
        )


def deduct_credits(tenant, amount, reason, reference=""):
    if amount <= 0:
        raise ValueError("amount must be positive")
    with transaction.atomic():
        tenant = Tenant.objects.select_for_update().get(pk=tenant.pk)
        if tenant.credits_balance < amount:
            raise InsufficientCredits(amount, tenant.credits_balance)
        tenant.credits_balance -= amount
        tenant.save(update_fields=["credits_balance"])
        return CreditTransaction.objects.create(
            tenant=tenant, amount=amount, type=CreditTransaction.TYPE_DEDUCT, reason=reason, reference=reference,
        )
