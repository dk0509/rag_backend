from google import genai
from django.conf import settings


def embed_texts(texts):
    if not texts:
        return []
    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    vectors = []
    for i in range(0, len(texts), 100):
        batch = texts[i : i + 100]
        result = client.models.embed_content(model=settings.GEMINI_EMBEDDING_MODEL, contents=batch)
        for item in result.embeddings:
            vectors.append(list(item.values))
    return vectors
