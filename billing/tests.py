from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User
from billing.exceptions import InsufficientCredits
from billing.models import CreditTransaction
from billing.services import deduct_credits


class TenantIsolationTests(APITestCase):
    def signup(self, email, tenant_name):
        response = self.client.post(
            reverse("signup"),
            {"email": email, "password": "testpass123", "tenant_name": tenant_name},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        return response.data

    def test_tenant_cannot_read_another_tenants_credit_transaction(self):
        user_a = self.signup("a@example.com", "Tenant A")
        user_b = self.signup("b@example.com", "Tenant B")

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {user_b['access']}")
        txs_b = self.client.get("/api/credits/transactions/")
        self.assertEqual(txs_b.status_code, 200)
        self.assertGreaterEqual(txs_b.data["count"], 1)
        other_id = txs_b.data["results"][0]["id"]

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {user_a['access']}")
        hidden = self.client.get(f"/api/credits/transactions/{other_id}/")
        self.assertEqual(hidden.status_code, 404)
        self.assertFalse(CreditTransaction.objects.filter(pk=other_id, tenant_id=user_a["user"]["tenant"]["id"]).exists())

    def test_tenant_can_read_own_credit_transaction(self):
        user_a = self.signup("a@example.com", "Tenant A")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {user_a['access']}")
        txs = self.client.get("/api/credits/transactions/")
        tx_id = txs.data["results"][0]["id"]
        own = self.client.get(f"/api/credits/transactions/{tx_id}/")
        self.assertEqual(own.status_code, 200)
        self.assertEqual(own.data["reason"], "free_tier_signup")


class CreditLedgerTests(APITestCase):
    def test_deduct_cannot_drive_balance_negative(self):
        self.client.post(
            reverse("signup"),
            {"email": "owner@example.com", "password": "testpass123", "tenant_name": "Acme"},
            format="json",
        )
        tenant = User.objects.get(email="owner@example.com").tenant
        deduct_credits(tenant, tenant.credits_balance, reason="drain")
        tenant.refresh_from_db()
        self.assertEqual(tenant.credits_balance, 0)
        with self.assertRaises(InsufficientCredits):
            deduct_credits(tenant, 1, reason="overdraft")
        tenant.refresh_from_db()
        self.assertEqual(tenant.credits_balance, 0)
