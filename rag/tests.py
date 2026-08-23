from django.urls import reverse
from rest_framework.test import APITestCase

from accounts.models import User
from rag.models import Conversation, Message


class ConversationIsolationTests(APITestCase):
    def signup(self, email, tenant_name):
        response = self.client.post(
            reverse("signup"),
            {"email": email, "password": "testpass123", "tenant_name": tenant_name},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        return response.data

    def login(self, email, password="testpass123"):
        response = self.client.post("/api/auth/login/", {"email": email, "password": password}, format="json")
        self.assertEqual(response.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        return response.data

    def test_user_cannot_open_same_tenant_other_users_conversation(self):
        owner = self.signup("owner@example.com", "Acme")
        user_a = User.objects.get(email="owner@example.com")
        User.objects.create_user(email="member@example.com", password="testpass123", tenant=user_a.tenant, role=User.ROLE_MEMBER)
        conversation = Conversation.objects.create(tenant=user_a.tenant, user=user_a, title="Owner secret", knowledge_base_ids=[])
        Message.objects.create(conversation=conversation, role=Message.ROLE_USER, content="hello")

        self.login("member@example.com")
        listing = self.client.get("/api/conversations/")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data["count"], 0)

        hidden = self.client.get(f"/api/conversations/{conversation.id}/")
        self.assertEqual(hidden.status_code, 404)
        self.assertEqual(self.client.get(f"/api/conversations/{conversation.id}/messages/").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/conversations/{conversation.id}/").status_code, 404)
        query = self.client.post("/api/query/", {"question": "leak?", "conversation_id": conversation.id}, format="json")
        self.assertEqual(query.status_code, 404)

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {owner['access']}")
        own = self.client.get(f"/api/conversations/{conversation.id}/")
        self.assertEqual(own.status_code, 200)
        self.assertEqual(own.data["title"], "Owner secret")
