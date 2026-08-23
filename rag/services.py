import hashlib, json, time
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, Q
from django.utils import timezone
from pgvector.django import CosineDistance
from rest_framework.exceptions import NotFound, ValidationError

from billing.services import deduct_credits
from knowledge.models import Chunk, Document, KnowledgeBase
from rag.gemini import embed_texts, generate, generate_stream
from rag.models import Conversation, Message, QueryLog

NO_PASSAGES = "I don't have enough information in the knowledge bases to answer that."


def get_owned_conversation(tenant, user, conversation_id):
    try:
        return Conversation.objects.get(pk=conversation_id, tenant=tenant, user=user)
    except Conversation.DoesNotExist:
        raise NotFound() from None


def resolve_kbs(tenant, kb_ids):
    ids = list(kb_ids or [])
    if not ids:
        retrieve_ids = list(KnowledgeBase.objects.filter(tenant=tenant).values_list("id", flat=True))
        return [], retrieve_ids
    found = set(KnowledgeBase.objects.filter(tenant=tenant, id__in=ids).values_list("id", flat=True))
    if found != set(ids):
        raise ValidationError({"knowledge_base_ids": "Unknown knowledge base."})
    return ids, ids


def resolve_search_params(tenant, retrieve_ids, top_k, threshold):
    if top_k is not None and threshold is not None:
        return top_k, threshold
    if len(retrieve_ids) == 1:
        kb = KnowledgeBase.objects.filter(tenant=tenant, pk=retrieve_ids[0]).first()
        if kb:
            return top_k if top_k is not None else kb.top_k, threshold if threshold is not None else kb.similarity_threshold
    return top_k if top_k is not None else 5, threshold if threshold is not None else 0.2


def retrieve_chunks(tenant, query, kb_ids, top_k, threshold):
    if not kb_ids:
        return []
    vectors = embed_texts([query], task_type="RETRIEVAL_QUERY")
    if not vectors:
        return []
    return list(
        Chunk.objects.filter(tenant=tenant, knowledge_base_id__in=kb_ids, document__status=Document.STATUS_COMPLETED)
        .select_related("document", "knowledge_base")
        .annotate(distance=CosineDistance("embedding", vectors[0]))
        .filter(distance__lte=1 - threshold)
        .order_by("distance")[:top_k]
    )


def citations_from_chunks(chunks):
    return [
        {"document": chunk.document.filename, "knowledge_base": chunk.knowledge_base.name, "chunk_index": chunk.chunk_index}
        for chunk in chunks
    ]


def build_prompt(history, chunks, question):
    passages = [
        f"[{i}] {chunk.knowledge_base.name} / {chunk.document.filename} / chunk {chunk.chunk_index}\n{chunk.content}"
        for i, chunk in enumerate(chunks, 1)
    ]
    turns = [f"{msg.role}: {msg.content}" for msg in history]
    return (
        "Answer using only the passages below. If they are not enough, say you do not know.\n\n"
        "Passages:\n" + "\n\n".join(passages) + "\n\n"
        "Conversation:\n" + "\n".join(turns) + "\n\n"
        f"Question: {question}"
    )


def list_messages(conversation, limit=10, before=None):
    try:
        limit = int(limit or 10)
    except (TypeError, ValueError):
        limit = 10
    limit = min(max(limit, 1), 50)
    qs = conversation.messages.order_by("-created_at", "-id")
    if before:
        try:
            pivot = conversation.messages.get(pk=int(before))
        except (Message.DoesNotExist, TypeError, ValueError):
            raise NotFound() from None
        qs = qs.filter(Q(created_at__lt=pivot.created_at) | Q(created_at=pivot.created_at, id__lt=pivot.id))
    page = list(qs[: limit + 1])
    has_more = len(page) > limit
    page = page[:limit]
    return page, page[-1].id if has_more else None, has_more


def _persist(tenant, user, conversation, question, store_ids, answer, citations, started, request_id):
    Message.objects.create(conversation=conversation, role=Message.ROLE_USER, content=question, knowledge_base_ids=store_ids)
    Message.objects.create(
        conversation=conversation, role=Message.ROLE_ASSISTANT, content=answer, knowledge_base_ids=store_ids, citations=citations,
    )
    conversation.knowledge_base_ids = store_ids
    conversation.save(update_fields=["knowledge_base_ids", "updated_at"])
    QueryLog.objects.create(
        tenant=tenant, user=user, conversation=conversation, kb_ids=store_ids, query_text=question,
        latency_ms=int((time.monotonic() - started) * 1000), credits_charged=settings.QUERY_CREDIT_COST, request_id=request_id or "",
    )
    tenant.refresh_from_db()


def query_cache_key(tenant_id, question, kb_ids, top_k, threshold):
    payload = json.dumps({"q": question, "kbs": sorted(kb_ids or []), "top_k": top_k, "th": threshold}, separators=(",", ":"))
    return f"query:{tenant_id}:{hashlib.sha256(payload.encode()).hexdigest()}"


def _open_conversation(tenant, user, question, conversation_id, store_ids):
    if conversation_id:
        conversation = get_owned_conversation(tenant, user, conversation_id)
    else:
        conversation = Conversation.objects.create(
            tenant=tenant, user=user, title=" ".join(question.split())[:80], knowledge_base_ids=store_ids,
        )
    deduct_credits(tenant, settings.QUERY_CREDIT_COST, reason="query", reference=str(conversation.id))
    return conversation, time.monotonic()


def _finish_stream(tenant, user, conversation, question, store_ids, answer, citations, started, request_id, cache_key):
    _persist(tenant, user, conversation, question, store_ids, answer, citations, started, request_id)
    if cache_key:
        cache.set(cache_key, {"answer": answer, "citations": citations}, settings.QUERY_CACHE_TTL)
    yield "citations", citations
    yield "done", {"conversation_id": conversation.id, "credits_balance": tenant.credits_balance}


def _cached_stream(tenant, user, conversation, question, store_ids, cached, started, request_id):
    try:
        yield "token", {"text": cached["answer"]}
        yield from _finish_stream(
            tenant, user, conversation, question, store_ids, cached["answer"], cached["citations"], started, request_id, None,
        )
    except Exception as exc:
        yield "error", {"detail": str(exc)}


def _stream_events(tenant, user, conversation, question, store_ids, chunks, citations, prompt, started, request_id, cache_key):
    parts = []
    try:
        if chunks:
            for token in generate_stream(prompt):
                parts.append(token)
                yield "token", {"text": token}
        else:
            parts.append(NO_PASSAGES)
            yield "token", {"text": NO_PASSAGES}
        yield from _finish_stream(
            tenant, user, conversation, question, store_ids, "".join(parts).strip(), citations, started, request_id, cache_key,
        )
    except Exception as exc:
        yield "error", {"detail": str(exc)}


def run_query(tenant, user, question, conversation_id=None, kb_ids=None, top_k=None, threshold=None, stream=False, request_id=""):
    store_ids, retrieve_ids = resolve_kbs(tenant, kb_ids)
    used_top_k, used_threshold = resolve_search_params(tenant, retrieve_ids, top_k, threshold)
    cache_key = None if conversation_id else query_cache_key(tenant.id, question, store_ids, used_top_k, used_threshold)
    cached = cache.get(cache_key) if cache_key else None
    conversation, started = _open_conversation(tenant, user, question, conversation_id, store_ids)

    if cached:
        if stream:
            return _cached_stream(tenant, user, conversation, question, store_ids, cached, started, request_id)
        _persist(tenant, user, conversation, question, store_ids, cached["answer"], cached["citations"], started, request_id)
        return {"answer": cached["answer"], "citations": cached["citations"], "conversation_id": conversation.id}

    chunks = retrieve_chunks(tenant, question, retrieve_ids, used_top_k, used_threshold)
    citations = citations_from_chunks(chunks)
    history = list(conversation.messages.order_by("-created_at")[:10])
    history.reverse()
    prompt = build_prompt(history, chunks, question) if chunks else None
    if stream:
        return _stream_events(tenant, user, conversation, question, store_ids, chunks, citations, prompt, started, request_id, cache_key)
    answer = generate(prompt) if chunks else NO_PASSAGES
    _persist(tenant, user, conversation, question, store_ids, answer, citations, started, request_id)
    if cache_key:
        cache.set(cache_key, {"answer": answer, "citations": citations}, settings.QUERY_CACHE_TTL)
    return {"answer": answer, "citations": citations, "conversation_id": conversation.id}


def _percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * fraction))))
    return ordered[index]


def _queries_per_day(qs, days):
    since = timezone.now() - timedelta(days=days)
    rows = qs.filter(created_at__gte=since).values("created_at__date").annotate(count=Count("id")).order_by("created_at__date")
    return [{"date": str(row["created_at__date"]), "count": row["count"]} for row in rows]


def tenant_usage(tenant):
    logs = QueryLog.objects.filter(tenant=tenant)
    latencies = list(logs.filter(created_at__gte=timezone.now() - timedelta(days=7)).values_list("latency_ms", flat=True))
    docs = Document.objects.filter(tenant=tenant).values("status").annotate(count=Count("id"))
    return {
        "queries_per_day": _queries_per_day(logs, 7),
        "avg_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
        "p95_latency_ms": _percentile(latencies, 0.95),
        "document_counts": {row["status"]: row["count"] for row in docs},
    }
