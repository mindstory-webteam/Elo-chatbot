"""Pipeline A, step 2 — Chunk.

Split each page's text into small, overlapping windows of a few hundred words.
Overlap keeps sentences that straddle a boundary retrievable from either side.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

from .config import settings
from .crawler import Page


@dataclass
class Chunk:
    id: str            # stable, unique id: "<url>#<index>"
    url: str
    title: str
    text: str
    index: int


def _split_words(text: str, size: int, overlap: int) -> List[str]:
    words = text.split()
    if not words:
        return []
    if size <= 0:
        return [text]

    step = max(1, size - overlap)
    out: List[str] = []
    for start in range(0, len(words), step):
        window = words[start : start + size]
        if window:
            out.append(" ".join(window))
        if start + size >= len(words):
            break
    return out


def chunk_page(page: Page, size: int | None = None, overlap: int | None = None) -> List[Chunk]:
    size = size or settings.chunk_size
    overlap = overlap or settings.chunk_overlap

    chunks: List[Chunk] = []
    for i, piece in enumerate(_split_words(page.text, size, overlap)):
        chunks.append(
            Chunk(
                id=f"{page.url}#{i}",
                url=page.url,
                title=page.title,
                text=piece,
                index=i,
            )
        )
    return chunks


def chunk_pages(pages: List[Page], size: int | None = None, overlap: int | None = None) -> List[Chunk]:
    chunks: List[Chunk] = []
    for page in pages:
        chunks.extend(chunk_page(page, size, overlap))
    return chunks
