from django.conf import settings
from rest_framework import serializers

from knowledge.models import KnowledgeBase
from rag.models import Conversation, Message


class ConversationSerializer(serializers.ModelSerializer):
    knowledge_base_names = serializers.SerializerMethodField()
    last_message_preview = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = (
            "id", "title", "knowledge_base_ids", "knowledge_base_names",
            "last_message_preview", "created_at", "updated_at",
        )
        read_only_fields = fields

    def get_knowledge_base_names(self, obj):
        if not obj.knowledge_base_ids:
            return []
        names = dict(KnowledgeBase.objects.filter(tenant_id=obj.tenant_id, id__in=obj.knowledge_base_ids).values_list("id", "name"))
        return [names.get(kb_id, "") for kb_id in obj.knowledge_base_ids]

    def get_last_message_preview(self, obj):
        msg = obj.messages.order_by("-created_at").first()
        return (msg.content[:120] if msg else "")


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = ("id", "role", "content", "knowledge_base_ids", "citations", "created_at")
        read_only_fields = fields


class QuerySerializer(serializers.Serializer):
    question = serializers.CharField(max_length=settings.MAX_QUERY_CHARS)
    conversation_id = serializers.IntegerField(required=False, allow_null=True)
    knowledge_base_ids = serializers.ListField(child=serializers.IntegerField(), required=False, default=list)
    top_k = serializers.IntegerField(required=False, min_value=1, max_value=50)
    similarity_threshold = serializers.FloatField(required=False, min_value=0, max_value=1)
