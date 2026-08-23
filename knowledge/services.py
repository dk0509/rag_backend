import io
import uuid

from django.conf import settings
from django.core.cache import cache
from rest_framework.exceptions import ValidationError

from billing.exceptions import InsufficientCredits
from billing.services import deduct_credits
from knowledge.models import Document
from knowledge.s3 import key_prefix, object_key, presign_put, safe_filename

PRESIGN_CACHE_PREFIX = "presign:"


def _extension(filename):
    name = filename.lower()
    for ext in settings.ALLOWED_UPLOAD_EXTENSIONS:
        if name.endswith(ext):
            return ext
    return ""


def validate_upload(filename, content_type, size):
    if size is None or size <= 0:
        raise ValidationError({"size": "File size is required."})
    if size > settings.MAX_UPLOAD_BYTES:
        raise ValidationError({"size": f"File is too large. Max is {settings.MAX_UPLOAD_BYTES} bytes."})
    ext = _extension(filename)
    if ext not in settings.ALLOWED_UPLOAD_EXTENSIONS:
        raise ValidationError({"filename": "Only PDF, TXT, and DOCX files are allowed."})
    if content_type and content_type not in settings.ALLOWED_UPLOAD_CONTENT_TYPES and content_type not in ("application/octet-stream", "binary/octet-stream"):
        raise ValidationError({"content_type": "Unsupported content type."})
    return ext


def presign_document(tenant, kb, filename, content_type, size):
    validate_upload(filename, content_type, size)
    tenant.refresh_from_db()
    if tenant.credits_balance < settings.INGEST_CREDIT_COST:
        raise InsufficientCredits(settings.INGEST_CREDIT_COST, tenant.credits_balance)
    upload_id = uuid.uuid4().hex
    key = object_key(tenant.id, kb.id, upload_id, filename)
    cache.set(f"{PRESIGN_CACHE_PREFIX}{key}", f"{tenant.id}:{kb.id}", timeout=settings.AWS_S3_PRESIGN_EXPIRES)
    url = presign_put(key, content_type)
    return {"upload_url": url, "key": key, "expires_in": settings.AWS_S3_PRESIGN_EXPIRES}


def complete_document(tenant, kb, key, filename):
    from botocore.exceptions import ClientError

    from knowledge.s3 import head_object
    from knowledge.tasks import ingest_document

    filename = safe_filename(filename)
    prefix = key_prefix(tenant.id, kb.id)
    if not key.startswith(prefix) or ".." in key:
        raise ValidationError({"key": "Invalid upload key."})
    minted = cache.get(f"{PRESIGN_CACHE_PREFIX}{key}")
    if minted != f"{tenant.id}:{kb.id}":
        raise ValidationError({"key": "Upload expired or was not presigned. Request a new URL."})
    if _extension(filename) not in settings.ALLOWED_UPLOAD_EXTENSIONS:
        raise ValidationError({"filename": "Only PDF, TXT, and DOCX files are allowed."})
    try:
        info = head_object(key)
    except ClientError:
        raise ValidationError({"key": "File was not found in storage."}) from None
    size = int(info.get("ContentLength") or 0)
    content_type = info.get("ContentType") or ""
    if content_type not in settings.ALLOWED_UPLOAD_CONTENT_TYPES:
        content_type = {
            ".pdf": "application/pdf",
            ".txt": "text/plain",
            ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        }[_extension(filename)]
    validate_upload(filename, content_type, size)
    document = Document.objects.create(
        tenant=tenant, knowledge_base=kb, filename=filename, s3_key=key, status=Document.STATUS_PENDING,
    )
    try:
        deduct_credits(tenant, settings.INGEST_CREDIT_COST, reason="document_ingest", reference=str(document.id))
    except InsufficientCredits:
        document.delete()
        raise
    cache.delete(f"{PRESIGN_CACHE_PREFIX}{key}")
    ingest_document.delay(document.id)
    return document


def chunk_text(text, chunk_size, overlap):
    text = (text or "").strip()
    if not text:
        return []
    chunk_size = max(int(chunk_size), 50)
    overlap = min(max(int(overlap), 0), chunk_size // 2)
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    packed = []
    buf = ""
    for para in paragraphs:
        candidate = para if not buf else f"{buf}\n\n{para}"
        if len(candidate) <= chunk_size:
            buf = candidate
            continue
        if buf:
            packed.append(buf)
        if len(para) <= chunk_size:
            buf = para
        else:
            packed.extend(_split_long(para, chunk_size, overlap))
            buf = ""
    if buf:
        packed.append(buf)
    return _apply_overlap(packed, overlap)


def extract_text(filename, data):
    name = filename.lower()
    if name.endswith(".pdf"):
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        return "\n\n".join((page.extract_text() or "") for page in reader.pages).strip()
    if name.endswith(".docx"):
        from docx import Document as DocxDocument
        doc = DocxDocument(io.BytesIO(data))
        return "\n\n".join(p.text for p in doc.paragraphs if p.text).strip()
    return data.decode("utf-8", errors="replace").strip()


def _split_long(text, chunk_size, overlap):
    parts, start = [], 0
    while start < len(text):
        parts.append(text[start : start + chunk_size])
        start += chunk_size - overlap if chunk_size > overlap else chunk_size
    return parts


def _apply_overlap(chunks, overlap):
    if overlap <= 0 or len(chunks) <= 1:
        return chunks
    out = [chunks[0]]
    for chunk in chunks[1:]:
        prev = out[-1]
        prefix = prev[-overlap:] if len(prev) > overlap else prev
        out.append(f"{prefix}\n{chunk}" if not chunk.startswith(prefix) else chunk)
    return out
