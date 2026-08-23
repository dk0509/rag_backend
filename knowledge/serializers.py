from rest_framework import serializers

from knowledge.models import Document, KnowledgeBase


class KnowledgeBaseSerializer(serializers.ModelSerializer):
    class Meta:
        model = KnowledgeBase
        fields = (
            "id", "name", "chunk_size", "chunk_overlap", "top_k",
            "similarity_threshold", "embedding_model", "created_at", "updated_at",
        )
        read_only_fields = (
            "id", "chunk_size", "chunk_overlap", "top_k",
            "similarity_threshold", "embedding_model", "created_at", "updated_at",
        )


class DocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Document
        fields = ("id", "knowledge_base", "filename", "s3_key", "status", "error_message", "created_at", "updated_at")
        read_only_fields = fields


class PresignSerializer(serializers.Serializer):
    filename = serializers.CharField(max_length=255)
    content_type = serializers.CharField(max_length=120)
    size = serializers.IntegerField(min_value=1)


class CompleteUploadSerializer(serializers.Serializer):
    key = serializers.CharField(max_length=512)
    filename = serializers.CharField(max_length=255)
