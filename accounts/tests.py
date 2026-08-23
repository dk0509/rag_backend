from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User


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
        self.assertIn("manage_knowledge_bases", me.data["permissions"])
        self.assertIn("add_documents", me.data["permissions"])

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


class AdminPermissionTests(APITestCase):
    def test_tenant_cannot_grant_credits_via_admin(self):
        signup = self.client.post(
            reverse("signup"),
            {"email": "owner@example.com", "password": "testpass123", "tenant_name": "Acme"},
            format="json",
        )
        tenant_id = signup.data["user"]["tenant"]["id"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {signup.data['access']}")
        denied = self.client.post(f"/api/admin/tenants/{tenant_id}/credits/", {"amount": 10, "reason": "bonus"}, format="json")
        self.assertEqual(denied.status_code, 403)

    def test_superuser_is_forbidden_on_tenant_knowledge_bases(self):
        User.objects.create_superuser(email="admin@example.com", password="testpass123")
        login = self.client.post("/api/auth/login/", {"email": "admin@example.com", "password": "testpass123"}, format="json")
        self.assertEqual(login.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
        hidden = self.client.get("/api/knowledge-bases/")
        self.assertEqual(hidden.status_code, 403)


class MemberPermissionTests(APITestCase):
    def signup_owner(self):
        response = self.client.post(
            reverse("signup"),
            {"email": "owner@example.com", "password": "testpass123", "tenant_name": "Acme"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        return response.data

    def login(self, email, password="testpass123"):
        response = self.client.post("/api/auth/login/", {"email": email, "password": password}, format="json")
        self.assertEqual(response.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        return response.data

    def test_owner_adds_members_and_enforces_permissions(self):
        self.signup_owner()
        viewer = self.client.post(
            "/api/members/",
            {"email": "viewer@example.com", "password": "testpass123"},
            format="json",
        )
        self.assertEqual(viewer.status_code, 201)
        self.assertEqual(viewer.data["role"], "member")
        self.assertEqual(viewer.data["permissions"], [])

        catalog = self.client.get("/api/permissions/")
        self.assertEqual(catalog.status_code, 200)
        self.assertEqual({row["code"] for row in catalog.data}, {"manage_knowledge_bases", "add_documents"})

        docs = self.client.post(
            "/api/members/",
            {"email": "docs@example.com", "password": "testpass123", "permissions": ["add_documents"]},
            format="json",
        )
        self.assertEqual(docs.status_code, 201)
        self.assertEqual(docs.data["permissions"], ["add_documents"])

        kbs = self.client.post(
            "/api/members/",
            {"email": "kbs@example.com", "password": "testpass123", "permissions": ["manage_knowledge_bases"]},
            format="json",
        )
        self.assertEqual(kbs.status_code, 201)
        kb = self.client.post("/api/knowledge-bases/", {"name": "Shared"}, format="json")
        self.assertEqual(kb.status_code, 201)
        kb_id = kb.data["id"]

        self.login("viewer@example.com")
        listing = self.client.get("/api/knowledge-bases/")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data["count"], 1)
        self.assertEqual(self.client.post("/api/knowledge-bases/", {"name": "Nope"}, format="json").status_code, 403)
        self.assertEqual(self.client.patch(f"/api/knowledge-bases/{kb_id}/", {"name": "X"}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(f"/api/knowledge-bases/{kb_id}/").status_code, 403)
        self.assertEqual(
            self.client.post(
                f"/api/knowledge-bases/{kb_id}/documents/presign/",
                {"filename": "a.txt", "content_type": "text/plain", "size": 3},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(self.client.get("/api/members/").status_code, 403)
        self.assertEqual(self.client.post("/api/auth/api-key/").status_code, 403)

        self.login("docs@example.com")
        self.assertEqual(self.client.post("/api/knowledge-bases/", {"name": "Nope"}, format="json").status_code, 403)
        presign = self.client.post(
            f"/api/knowledge-bases/{kb_id}/documents/presign/",
            {"filename": "a.txt", "content_type": "text/plain", "size": 3},
            format="json",
        )
        self.assertNotEqual(presign.status_code, 403)

        self.login("kbs@example.com")
        created = self.client.post("/api/knowledge-bases/", {"name": "Member KB"}, format="json")
        self.assertEqual(created.status_code, 201)
        self.assertEqual(
            self.client.post(
                f"/api/knowledge-bases/{kb_id}/documents/presign/",
                {"filename": "a.txt", "content_type": "text/plain", "size": 3},
                format="json",
            ).status_code,
            403,
        )

    def test_owner_can_update_and_remove_member(self):
        owner = self.signup_owner()
        created = self.client.post(
            "/api/members/",
            {"email": "member@example.com", "password": "testpass123"},
            format="json",
        )
        member_id = created.data["id"]
        patched = self.client.patch(
            f"/api/members/{member_id}/",
            {"permissions": ["manage_knowledge_bases", "add_documents"]},
            format="json",
        )
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(set(patched.data["permissions"]), {"manage_knowledge_bases", "add_documents"})
        self.assertEqual(self.client.delete(f"/api/members/{owner['user']['id']}/").status_code, 400)
        self.assertEqual(self.client.delete(f"/api/members/{member_id}/").status_code, 204)
        self.assertFalse(User.objects.filter(pk=member_id).exists())
