import hashlib
import logging

from celery import shared_task
from django.conf import settings

from billing.exceptions import InsufficientCredits
from billing.services import deduct_credits
from knowledge.models import Chunk, Document
from knowledge.s3 import get_object_bytes
from knowledge.services import chunk_text, extract_text, ingest_credit_cost
from rag.gemini import embed_texts

logger = logging.getLogger(__name__)


def _is_retryable(exc):
    text = str(exc).lower()
    return "timeout" in text or "429" in text or "unavailable" in text or "503" in text


@shared_task(bind=True, max_retries=3, default_retry_delay=5)
def ingest_document(self, document_id):
    try:
        document = Document.objects.select_related("knowledge_base", "tenant").get(pk=document_id)
    except Document.DoesNotExist:
        logger.warning("Document %s disappeared before ingest", document_id)
        return

    document.status = Document.STATUS_PROCESSING
    document.error_message = ""
    document.save(update_fields=["status", "error_message", "updated_at"])

    try:
        _run_ingest(document)
    except Exception as exc:
        if _is_retryable(exc) and self.request.retries < self.max_retries:
            raise self.retry(exc=exc) from exc
        logger.exception("Ingest failed for document %s", document_id)
        document.status = Document.STATUS_FAILED
        document.error_message = str(exc)[:2000]
        document.save(update_fields=["status", "error_message", "updated_at"])


def _run_ingest(document):
    data = get_object_bytes(document.s3_key)
    digest = hashlib.sha256(data).hexdigest()
    duplicate = (
        Document.objects.filter(
            knowledge_base=document.knowledge_base,
            content_hash=digest,
            status=Document.STATUS_COMPLETED,
        )
        .exclude(pk=document.pk)
        .first()
    )
    if duplicate:
        document.status = Document.STATUS_COMPLETED
        document.error_message = ""
        document.save(update_fields=["status", "error_message", "updated_at"])
        return

    text = extract_text(document.filename, data)
    # Future: caption images with a vision model and append that text here.
    if not text:
        document.content_hash = digest
        document.status = Document.STATUS_FAILED
        document.error_message = "No text could be extracted from this file."
        document.save(update_fields=["content_hash", "status", "error_message", "updated_at"])
        return

    kb = document.knowledge_base
    pieces = chunk_text(text, kb.chunk_size, kb.chunk_overlap)
    cost = ingest_credit_cost(len(pieces))
    document.tenant.refresh_from_db()
    if document.tenant.credits_balance < cost:
        document.content_hash = digest
        document.status = Document.STATUS_FAILED
        document.error_message = f"Not enough credits. Need {cost} for {len(pieces)} chunks (1 per {settings.INGEST_CHUNKS_PER_CREDIT}), have {document.tenant.credits_balance}."
        document.save(update_fields=["content_hash", "status", "error_message", "updated_at"])
        return
    vectors = embed_texts(pieces)
    if len(vectors) != len(pieces):
        raise RuntimeError("Embedding count did not match chunk count")
    try:
        deduct_credits(document.tenant, cost, reason="document_ingest", reference=str(document.id))
    except InsufficientCredits as exc:
        document.content_hash = digest
        document.status = Document.STATUS_FAILED
        document.error_message = str(exc)
        document.save(update_fields=["content_hash", "status", "error_message", "updated_at"])
        return
    chunks = [
        Chunk(
            tenant=document.tenant,
            knowledge_base=kb,
            document=document,
            content=piece,
            chunk_index=index,
            embedding=vector,
        )
        for index, (piece, vector) in enumerate(zip(pieces, vectors))
    ]
    Chunk.objects.filter(document=document).delete()
    Chunk.objects.bulk_create(chunks)
    document.content_hash = digest
    document.status = Document.STATUS_COMPLETED
    document.error_message = ""
    document.save(update_fields=["content_hash", "status", "error_message", "updated_at"])
