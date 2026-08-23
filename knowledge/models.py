from django.conf import settings
from django.db import models

from knowledge.fields import EmbeddingField


class KnowledgeBase(models.Model):
    tenant = models.ForeignKey("accounts.Tenant", on_delete=models.CASCADE, related_name="knowledge_bases")
    name = models.CharField(max_length=120)
    chunk_size = models.PositiveIntegerField(default=800)
    chunk_overlap = models.PositiveIntegerField(default=150)
    top_k = models.PositiveIntegerField(default=5)
    similarity_threshold = models.FloatField(default=0.2)
    embedding_model = models.CharField(max_length=64, default="gemini-embedding-001")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name


class Document(models.Model):
    STATUS_PENDING = "pending"
    STATUS_PROCESSING = "processing"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_PROCESSING, "Processing"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_FAILED, "Failed"),
    ]

    tenant = models.ForeignKey("accounts.Tenant", on_delete=models.CASCADE, related_name="documents")
    knowledge_base = models.ForeignKey(KnowledgeBase, on_delete=models.CASCADE, related_name="documents")
    filename = models.CharField(max_length=255)
    s3_key = models.CharField(max_length=512)
    content_hash = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_PENDING)
    error_message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["knowledge_base", "content_hash"],
                condition=~models.Q(content_hash=""),
                name="uniq_kb_content_hash",
            ),
        ]

    def __str__(self):
        return self.filename


class Chunk(models.Model):
    tenant = models.ForeignKey("accounts.Tenant", on_delete=models.CASCADE, related_name="chunks")
    knowledge_base = models.ForeignKey(KnowledgeBase, on_delete=models.CASCADE, related_name="chunks")
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="chunks")
    content = models.TextField()
    chunk_index = models.PositiveIntegerField()
    embedding = EmbeddingField(dimensions=settings.EMBEDDING_DIMENSIONS)

    class Meta:
        ordering = ["document_id", "chunk_index"]

    def __str__(self):
        return f"{self.document_id}:{self.chunk_index}"
