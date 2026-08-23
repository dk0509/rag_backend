import math

from google import genai
from django.conf import settings


def _l2_normalize(values):
    norm = math.sqrt(sum(v * v for v in values)) or 1.0
    return [v / norm for v in values]


def embed_texts(texts, task_type="RETRIEVAL_DOCUMENT"):
    if not texts:
        return []
    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    vectors = []
    for i in range(0, len(texts), 100):
        batch = texts[i : i + 100]
        result = client.models.embed_content(
            model=settings.GEMINI_EMBEDDING_MODEL,
            contents=batch,
            config={"output_dimensionality": settings.EMBEDDING_DIMENSIONS, "task_type": task_type},
        )
        for item in result.embeddings:
            vectors.append(_l2_normalize(list(item.values)))
    return vectors


def generate(prompt):
    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    result = client.models.generate_content(model=settings.GEMINI_GENERATE_MODEL, contents=prompt)
    return (result.text or "").strip()


def generate_stream(prompt):
    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    for chunk in client.models.generate_content_stream(model=settings.GEMINI_GENERATE_MODEL, contents=prompt):
        text = getattr(chunk, "text", None) or ""
        if text:
            yield text

