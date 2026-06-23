"""Request and response schemas exchanged over the HTTP API."""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field, HttpUrl


# ---------- Site management ----------

class SiteCreate(BaseModel):
    name: str = Field(..., description="Human-friendly label for the website.")
    base_url: HttpUrl = Field(..., description="Root URL to crawl, e.g. https://example.com")


class SiteOut(BaseModel):
    id: str
    name: str
    base_url: str
    api_token: str
    chunk_count: int
    last_ingested_at: Optional[str] = None
    created_at: str


# ---------- Ingestion ----------

class IngestRequest(BaseModel):
    max_pages: Optional[int] = Field(
        None, description="Override the default page cap for this crawl."
    )


class IngestResult(BaseModel):
    site_id: str
    pages_crawled: int
    chunks_indexed: int
    message: str


# ---------- Chat ----------

class ChatRequest(BaseModel):
    message: str = Field(..., description="The visitor's question.")
    language: str = Field("English", description="Language the answer should be written in.")
    history: List["ChatTurn"] = Field(
        default_factory=list,
        description="Prior turns of this conversation (oldest first), for follow-up context.",
    )


class ChatTurn(BaseModel):
    role: str  # "user" | "assistant"
    content: str


class Source(BaseModel):
    url: str
    title: str
    score: float


class ChatResponse(BaseModel):
    answer: str
    sources: List[Source]
    grounded: bool = Field(
        True, description="False when no relevant content was found and the bot declined to guess."
    )


ChatRequest.model_rebuild()
