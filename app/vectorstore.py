"""Vector store — save and search each website's content.

Backed by Chroma in persistent mode. Each website gets its OWN collection
(named ``site_<id>``) so one site's content can never leak into another site's
answers. This is the data-isolation guarantee behind multi-site support.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import List

import chromadb
from chromadb.config import Settings as ChromaSettings

from .chunker import Chunk
from .config import settings


@dataclass
class Match:
    text: str
    url: str
    title: str
    score: float  # cosine similarity in [0, 1]; higher = closer


@lru_cache
def _client() -> "chromadb.ClientAPI":
    return chromadb.PersistentClient(
        path=settings.chroma_dir,
        settings=ChromaSettings(anonymized_telemetry=False, allow_reset=True),
    )


def _collection_name(site_id: str) -> str:
    return f"site_{site_id}"


def _collection(site_id: str):
    # cosine space matches our normalized embeddings.
    return _client().get_or_create_collection(
        name=_collection_name(site_id),
        metadata={"hnsw:space": "cosine"},
    )


def reset_site(site_id: str) -> None:
    """Delete a site's collection so it can be re-ingested from scratch."""
    name = _collection_name(site_id)
    try:
        _client().delete_collection(name)
    except Exception:
        pass  # collection may not exist yet


def upsert_chunks(site_id: str, chunks: List[Chunk], vectors: List[List[float]]) -> int:
    if not chunks:
        return 0
    col = _collection(site_id)
    col.upsert(
        ids=[c.id for c in chunks],
        embeddings=vectors,
        documents=[c.text for c in chunks],
        metadatas=[{"url": c.url, "title": c.title, "index": c.index} for c in chunks],
    )
    return len(chunks)


def count(site_id: str) -> int:
    try:
        return _collection(site_id).count()
    except Exception:
        return 0


def search(site_id: str, query_vector: List[float], top_k: int | None = None) -> List[Match]:
    top_k = top_k or settings.top_k
    col = _collection(site_id)
    if col.count() == 0:
        return []

    res = col.query(
        query_embeddings=[query_vector],
        n_results=min(top_k, col.count()),
        include=["documents", "metadatas", "distances"],
    )

    docs = res["documents"][0]
    metas = res["metadatas"][0]
    dists = res["distances"][0]

    matches: List[Match] = []
    for doc, meta, dist in zip(docs, metas, dists):
        # Chroma returns cosine DISTANCE; similarity = 1 - distance.
        score = 1.0 - float(dist)
        if score < settings.min_score:
            continue
        matches.append(
            Match(text=doc, url=meta.get("url", ""), title=meta.get("title", ""), score=score)
        )
    return matches
