"""Ingestion orchestrator — runs Pipeline A end to end for one site.

crawl -> chunk -> embed -> store. Called by the admin API endpoint and by the
standalone CLI (scripts/ingest.py).
"""

from __future__ import annotations

from dataclasses import dataclass

from . import store, vectorstore
from .chunker import chunk_pages
from .crawler import crawl
from .embeddings import get_embedder


@dataclass
class IngestStats:
    pages_crawled: int
    chunks_indexed: int


def ingest_site(site_id: str, base_url: str, max_pages: int | None = None) -> IngestStats:
    """Re-ingest a site from scratch. Existing content is cleared first so stale
    pages do not linger after a re-crawl."""
    # Start clean to avoid orphaned chunks from pages that no longer exist.
    vectorstore.reset_site(site_id)

    pages = crawl(base_url, max_pages=max_pages)
    chunks = chunk_pages(pages)

    if chunks:
        embedder = get_embedder()
        # Embed in batches to keep memory bounded on large sites.
        batch = 64
        for start in range(0, len(chunks), batch):
            sub = chunks[start : start + batch]
            vectors = embedder.embed([c.text for c in sub])
            vectorstore.upsert_chunks(site_id, sub, vectors)

    indexed = vectorstore.count(site_id)
    store.update_ingest_stats(site_id, indexed)
    return IngestStats(pages_crawled=len(pages), chunks_indexed=indexed)
