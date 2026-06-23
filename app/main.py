"""FastAPI application — the HTTP surface of the chatbot.

Endpoints
---------
Public (called by the embedded widget, authenticated by X-Site-Token):
    POST /api/chat                  ask a question, get a grounded answer

Admin (authenticated by Bearer ADMIN_TOKEN):
    POST   /api/sites               register a website, returns its api_token
    GET    /api/sites               list registered websites
    GET    /api/sites/{id}          get one website
    DELETE /api/sites/{id}          remove a website and its content
    POST   /api/sites/{id}/ingest   crawl + (re)index the website

Static:
    GET /                           demo page
    GET /widget/chatbot-widget.js   the embeddable widget script
    GET /health                     liveness probe
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import store, vectorstore
from .auth import require_admin, resolve_site
from .config import settings
from .ingest import ingest_site
from .models import (
    ChatRequest,
    ChatResponse,
    IngestRequest,
    IngestResult,
    SiteCreate,
    SiteOut,
)
from .rag import answer_question

BASE_DIR = Path(__file__).resolve().parent.parent


@asynccontextmanager
async def lifespan(_app: FastAPI):
    store.init_db()
    yield


app = FastAPI(title="Website AI Chatbot", version="1.0.0", lifespan=lifespan)

# Also initialise at import so the app is usable even when launched in ways that
# bypass the lifespan (e.g. some test clients).
store.init_db()

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ----------------------- Public: chat -----------------------

@app.post("/api/chat", response_model=ChatResponse)
def chat(req: ChatRequest, site: SiteOut = Depends(resolve_site)) -> ChatResponse:
    if not req.message.strip():
        raise HTTPException(status_code=422, detail="message must not be empty.")
    answer, sources, grounded = answer_question(
        site_id=site.id,
        site_name=site.name,
        question=req.message,
        language=req.language,
        history=req.history,
    )
    return ChatResponse(answer=answer, sources=sources, grounded=grounded)


# ----------------------- Admin: sites -----------------------

@app.post("/api/sites", response_model=SiteOut, dependencies=[Depends(require_admin)])
def create_site(payload: SiteCreate) -> SiteOut:
    return store.create_site(name=payload.name, base_url=str(payload.base_url))


@app.get("/api/sites", response_model=list[SiteOut], dependencies=[Depends(require_admin)])
def list_sites() -> list[SiteOut]:
    return store.list_sites()


@app.get("/api/sites/{site_id}", response_model=SiteOut, dependencies=[Depends(require_admin)])
def get_site(site_id: str) -> SiteOut:
    site = store.get_site(site_id)
    if site is None:
        raise HTTPException(status_code=404, detail="Site not found.")
    return site


@app.delete("/api/sites/{site_id}", dependencies=[Depends(require_admin)])
def delete_site(site_id: str) -> dict:
    if store.get_site(site_id) is None:
        raise HTTPException(status_code=404, detail="Site not found.")
    vectorstore.reset_site(site_id)
    store.delete_site(site_id)
    return {"deleted": site_id}


@app.post(
    "/api/sites/{site_id}/ingest",
    response_model=IngestResult,
    dependencies=[Depends(require_admin)],
)
def ingest(site_id: str, req: IngestRequest, background: BackgroundTasks) -> IngestResult:
    site = store.get_site(site_id)
    if site is None:
        raise HTTPException(status_code=404, detail="Site not found.")

    # Crawling can take minutes; run it synchronously here for a clear result.
    # For very large sites, move this into background.add_task and poll status.
    stats = ingest_site(site.id, site.base_url, max_pages=req.max_pages)
    return IngestResult(
        site_id=site.id,
        pages_crawled=stats.pages_crawled,
        chunks_indexed=stats.chunks_indexed,
        message="Ingestion complete." if stats.chunks_indexed else "No content indexed.",
    )


# ----------------------- Static + health -----------------------

@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": app.version}


@app.get("/widget/chatbot-widget.js")
def widget_js() -> FileResponse:
    return FileResponse(
        BASE_DIR / "widget" / "chatbot-widget.js",
        media_type="application/javascript",
    )


# Serve the demo page and any other static assets.
app.mount("/", StaticFiles(directory=str(BASE_DIR / "static"), html=True), name="static")
