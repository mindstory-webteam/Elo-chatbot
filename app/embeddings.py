"""Embeddings — turn text into vectors that capture meaning.

Two providers:
  * "local"  : sentence-transformers, runs on CPU, free, no API key. (default)
  * "openai" : OpenAI embeddings API, higher quality, costs money.

The provider is chosen once at startup via EMBEDDINGS_PROVIDER. Both the
ingestion pipeline and the query pipeline must use the SAME provider, otherwise
the vectors live in different spaces and retrieval breaks.
"""

from __future__ import annotations

from functools import lru_cache
from typing import List

from .config import settings


class Embedder:
    """Common interface. ``embed`` takes a list of strings, returns a list of vectors."""

    def embed(self, texts: List[str]) -> List[List[float]]:  # pragma: no cover - interface
        raise NotImplementedError

    def embed_one(self, text: str) -> List[float]:
        return self.embed([text])[0]


class LocalEmbedder(Embedder):
    def __init__(self, model_name: str):
        # Imported lazily so the dependency is only needed when this provider is used.
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(model_name)

    def embed(self, texts: List[str]) -> List[List[float]]:
        vectors = self.model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
        return [v.tolist() for v in vectors]


class OpenAIEmbedder(Embedder):
    def __init__(self, model_name: str, api_key: str):
        from openai import OpenAI

        self.model_name = model_name
        self.client = OpenAI(api_key=api_key)

    def embed(self, texts: List[str]) -> List[List[float]]:
        # The API accepts batches; keep batches modest to stay under token limits.
        out: List[List[float]] = []
        for start in range(0, len(texts), 100):
            batch = texts[start : start + 100]
            resp = self.client.embeddings.create(model=self.model_name, input=batch)
            out.extend(item.embedding for item in resp.data)
        return out


@lru_cache
def get_embedder() -> Embedder:
    if settings.embeddings_provider == "openai":
        if not settings.openai_api_key:
            raise RuntimeError("EMBEDDINGS_PROVIDER=openai but OPENAI_API_KEY is not set.")
        return OpenAIEmbedder(settings.openai_embedding_model, settings.openai_api_key)
    return LocalEmbedder(settings.local_embedding_model)
