from django.urls import reverse
from rest_framework.test import APITestCase


class AuthTests(APITestCase):
    def test_signup_grants_free_credits(self):
        response = self.client.post(
            reverse("signup"),
            {"email": "owner@example.com", "password": "testpass123", "tenant_name": "Acme"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["user"]["tenant"]["credits_balance"], 100)
        self.assertFalse(response.data["user"]["is_superuser"])

    def test_login_and_me(self):
        self.client.post(
            reverse("signup"),
            {"email": "owner@example.com", "password": "testpass123", "tenant_name": "Acme"},
            format="json",
        )
        login = self.client.post("/api/auth/login/", {"email": "owner@example.com", "password": "testpass123"}, format="json")
        self.assertEqual(login.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
        me = self.client.get("/api/auth/me/")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data["email"], "owner@example.com")

    def test_api_key_generate_and_rotate(self):
        signup = self.client.post(
            reverse("signup"),
            {"email": "owner@example.com", "password": "testpass123", "tenant_name": "Acme"},
            format="json",
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {signup.data['access']}")
        created = self.client.post("/api/auth/api-key/")
        self.assertEqual(created.status_code, 201)
        raw_key = created.data["key"]

        self.client.credentials(HTTP_X_API_KEY=raw_key)
        balance = self.client.get("/api/credits/")
        self.assertEqual(balance.status_code, 200)
        self.assertEqual(balance.data["credits_balance"], 100)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {signup.data['access']}")
        rotated = self.client.post("/api/auth/api-key/rotate/")
        self.assertEqual(rotated.status_code, 200)
        self.assertNotEqual(rotated.data["key"], raw_key)
