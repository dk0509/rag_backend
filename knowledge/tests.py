from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User
from knowledge.models import Document, KnowledgeBase


class KnowledgeIsolationTests(APITestCase):
    def signup(self, email, tenant_name):
        response = self.client.post(
            reverse("signup"),
            {"email": email, "password": "testpass123", "tenant_name": tenant_name},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        return response.data

    def test_tenant_cannot_read_another_tenants_knowledge_base(self):
        user_a = self.signup("a@example.com", "Tenant A")
        user_b = self.signup("b@example.com", "Tenant B")

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {user_b['access']}")
        created = self.client.post("/api/knowledge-bases/", {"name": "Secret KB"}, format="json")
        self.assertEqual(created.status_code, 201)
        other_id = created.data["id"]

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {user_a['access']}")
        hidden = self.client.get(f"/api/knowledge-bases/{other_id}/")
        self.assertEqual(hidden.status_code, 404)
        self.assertFalse(KnowledgeBase.objects.filter(pk=other_id, tenant_id=user_a["user"]["tenant"]["id"]).exists())

        owner_b = User.objects.get(email="b@example.com")
        doc = Document.objects.create(
            tenant=owner_b.tenant,
            knowledge_base_id=other_id,
            filename="secret.pdf",
            s3_key="tenants/other/kbs/1/x/secret.pdf",
        )
        hidden_doc = self.client.get(f"/api/documents/{doc.id}/")
        self.assertEqual(hidden_doc.status_code, 404)

    def test_tenant_can_list_and_create_own_knowledge_bases(self):
        user_a = self.signup("a@example.com", "Tenant A")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {user_a['access']}")
        created = self.client.post("/api/knowledge-bases/", {"name": "Docs"}, format="json")
        self.assertEqual(created.status_code, 201)
        listing = self.client.get("/api/knowledge-bases/?search=Docs")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data["count"], 1)
