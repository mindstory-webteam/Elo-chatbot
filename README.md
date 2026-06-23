# Website AI Chatbot

An embeddable chat assistant that learns a website and answers visitor questions about it. It reads a site's public content, retrieves the most relevant passages for each question, and asks an LLM to write an answer **grounded only in that content** — so it stays accurate instead of inventing facts. It supports text chat, voice chat, language switching, and a secure per-website token so one system can serve many sites without their data mixing.

This is a working implementation of the uploaded work plan. The core (Phases 1–5) is built and tested; Phase 6 (private database questions) and Phase 7 (scale/polish) are scaffolded with clear extension points described below.

---

## How it works

The system has two pipelines, exactly as in the work plan.

**Pipeline A — Ingestion (learning a website), runs once per site.** The crawler visits every public page on the same domain and collects the visible text (`app/crawler.py`). That text is split into small overlapping windows of a few hundred words (`app/chunker.py`). Each window is turned into a vector that captures its meaning (`app/embeddings.py`) and stored in a vector database, in a collection dedicated to that one site (`app/vectorstore.py`). The whole sequence is orchestrated by `app/ingest.py`.

**Pipeline B — Query (answering a question), runs on every message.** The visitor's question is embedded with the *same* model, and the closest stored chunks for *that site* are retrieved. Those chunks plus the question are sent to the LLM with a strict instruction: answer only from this content, in the visitor's chosen language, and say "I don't have that information" when the content does not cover it (`app/rag.py`). The answer is returned to the widget along with the source pages it came from.

This grounding step is the single most important rule in the system. It is what keeps answers trustworthy.

```
                       INGESTION (once per site)
   base_url ──> crawl ──> chunk ──> embed ──> store (Chroma: site_<id>)

                       QUERY (every message)
   question ──> embed ──> search(site_<id>) ──> build grounded prompt ──> LLM ──> answer + sources
```

---

## Project layout

```
website-chatbot/
├── app/
│   ├── config.py        # all settings, read from .env
│   ├── models.py        # request/response schemas
│   ├── crawler.py       # Pipeline A: crawl public pages
│   ├── chunker.py       # Pipeline A: split text into overlapping chunks
│   ├── embeddings.py    # text -> vectors (local sentence-transformers, or OpenAI)
│   ├── vectorstore.py   # Chroma wrapper; one collection per site (data isolation)
│   ├── ingest.py        # orchestrates crawl -> chunk -> embed -> store
│   ├── llm.py           # the answer model (Anthropic Claude or OpenAI)
│   ├── rag.py           # Pipeline B: retrieve + grounded prompt + generate
│   ├── store.py         # SQLite site registry + per-site API tokens
│   ├── auth.py          # admin auth + per-site token resolution
│   └── main.py          # FastAPI app and all HTTP endpoints
├── widget/
│   └── chatbot-widget.js   # the embeddable chat bubble (text + voice + languages)
├── static/
│   └── index.html          # demo/test page that loads the widget
├── scripts/
│   └── ingest.py           # CLI to register and crawl a site
├── tests/
│   └── smoke_test.py       # end-to-end test (mocks only the embedder + LLM)
├── requirements.txt
├── .env.example
├── Dockerfile
└── docker-compose.yml
```

---

## Setup

Requires Python 3.10+ (3.12 recommended).

```bash
cd website-chatbot
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# then edit .env (see Configuration below)
```

The default embedding model (`all-MiniLM-L6-v2`) downloads automatically on first use (~90 MB) and runs on CPU — no GPU and no embeddings API key required.

---

## Configuration

All settings live in `.env`. The important ones:

| Variable | Default | Meaning |
|---|---|---|
| `LLM_PROVIDER` | `anthropic` | Which model writes answers: `anthropic`, `openai`, or `deepseek`. |
| `ANTHROPIC_API_KEY` / `ANTHROPIC_MODEL` | — / `claude-sonnet-4-6` | Used when provider is `anthropic`. |
| `OPENAI_API_KEY` / `OPENAI_MODEL` | — / `gpt-4o-mini` | Used when provider is `openai`. |
| `DEEPSEEK_API_KEY` / `DEEPSEEK_MODEL` | — / `deepseek-v4-flash` | Used when provider is `deepseek` (OpenAI-compatible, base URL `https://api.deepseek.com`). |
| `EMBEDDINGS_PROVIDER` | `local` | `local` (free, CPU) or `openai`. Must match between ingest and query. **DeepSeek has no embeddings API — keep this `local` when using DeepSeek for chat.** |
| `TOP_K` | `5` | How many chunks to retrieve per question. |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `350` / `60` | Words per chunk and overlap between neighbours. |
| `MAX_PAGES` | `100` | Crawl cap per site. |
| `REQUEST_DELAY` | `0.5` | Seconds between page requests (be a polite crawler). |
| `ADMIN_TOKEN` | `change-me` | Bearer token protecting all admin endpoints. **Set this.** |
| `CORS_ORIGINS` | `*` | Allowed browser origins. Restrict to your clients' domains in production. |

You only need one provider's key. The cheapest way to start, matching the plan, is local embeddings + a hosted LLM API.

---

## Run it

```bash
uvicorn app.main:app --reload --port 8000
```

Open `http://localhost:8000/` for the demo page, and `http://localhost:8000/docs` for interactive API docs.

### Quick start: get one site answering (5 commands)

Set a shell variable for your admin token first: `ADMIN=$(grep ADMIN_TOKEN .env | cut -d= -f2)`

1. **Register a website** (returns its `api_token`):
   ```bash
   curl -s -X POST localhost:8000/api/sites \
     -H "Authorization: Bearer $ADMIN" -H "Content-Type: application/json" \
     -d '{"name":"My Site","base_url":"https://example.com"}'
   ```
2. **Crawl and index it** (use the `id` from step 1):
   ```bash
   curl -s -X POST localhost:8000/api/sites/<SITE_ID>/ingest \
     -H "Authorization: Bearer $ADMIN" -H "Content-Type: application/json" -d '{}'
   ```
3. **Ask a question** (use the `api_token` from step 1):
   ```bash
   curl -s -X POST localhost:8000/api/chat \
     -H "X-Site-Token: <API_TOKEN>" -H "Content-Type: application/json" \
     -d '{"message":"What does this site offer?","language":"English"}'
   ```

Steps 1–2 can also be done in one go with the CLI:

```bash
python -m scripts.ingest --name "My Site" --url https://example.com
python -m scripts.ingest --list          # show sites + tokens
python -m scripts.ingest --site-id <ID> --reingest   # refresh content later
```

---

## Embedding the widget on a website

The site owner pastes one tag. No build step, no dependencies.

```html
<script src="https://YOUR_SERVER/widget/chatbot-widget.js"
        data-api-url="https://YOUR_SERVER"
        data-site-token="site_xxxxxxxx"
        data-languages="English,Hindi,Malayalam"
        data-title="Ask us anything"></script>
```

- **Text chat** works everywhere.
- **Language switching** shows a dropdown when `data-languages` lists more than one; the chosen language is passed to the model, which replies in it.
- **Voice chat** uses the browser's Web Speech API — a mic button transcribes speech to text, and answers to spoken questions are read aloud in the selected language. The mic hides itself automatically in browsers without support (works best in Chrome/Edge).

The widget's styles are scoped under a `.wcb-` prefix so they will not collide with the host page, and it ships with keyboard focus states and reduced-motion support.

---

## API reference

**Public** (the widget calls this; authenticated by the site's own token):

- `POST /api/chat` — header `X-Site-Token: <api_token>`, body `{message, language, history}`. Returns `{answer, sources[], grounded}`.

**Admin** (you call these; authenticated by `Authorization: Bearer <ADMIN_TOKEN>`):

- `POST /api/sites` — register a site, returns its `api_token`.
- `GET /api/sites` — list sites.
- `GET /api/sites/{id}` — one site.
- `DELETE /api/sites/{id}` — remove a site and all its indexed content.
- `POST /api/sites/{id}/ingest` — crawl and (re)index. Re-ingesting clears old content first so stale pages do not linger.

`GET /health` is an unauthenticated liveness probe.

---

## Deployment

### Docker (recommended)

```bash
cp .env.example .env   # fill in keys + a strong ADMIN_TOKEN
docker compose up --build
```

The compose file mounts a named volume at `/app/data` so the vector database and site registry survive restarts. The image pre-downloads the embedding model at build time, so the first request is fast and no model download happens at runtime.

### Production notes

- **Put it behind HTTPS** (a reverse proxy such as Caddy, Nginx, or your platform's load balancer). Browsers require a secure context for the microphone.
- **Restrict CORS** to the domains where the widget is embedded instead of `*`.
- **Protect the admin token.** It can create sites and trigger crawls. Rotate it if leaked.
- **Run more workers** for traffic: `uvicorn app.main:app --workers 4` (or scale containers). Chroma's persistent client is fine for a single node; for multiple nodes move to a hosted vector DB (below).
- **Scale the vector store** by switching `vectorstore.py` from Chroma to Qdrant or Pinecone when you outgrow one machine — the rest of the code is unchanged because retrieval goes through that one module.
- **Move the registry to Postgres** for many tenants by replacing `store.py`'s SQLite calls with SQLAlchemy. The schema is a single `sites` table.

---

## Cost and limits

Each question costs a small amount of LLM usage; local embeddings are free. To control spend: keep `TOP_K` modest, prefer a small/cheap answer model (e.g. a Haiku-class or `gpt-4o-mini` model) for high traffic, and add a cache for repeated questions plus per-site rate limits (a natural Phase 7 addition — wrap `/api/chat` with a cache keyed on `(site_id, normalized_question, language)`).

---

## Mapping to the work plan's phases

| Phase | Plan goal | Where it lives |
|---|---|---|
| 1 | Core Q&A for one site | `crawler` + `chunker` + `embeddings` + `vectorstore` + `rag` |
| 2 | Chat widget | `widget/chatbot-widget.js`, `static/index.html` |
| 3 | Language switching | widget dropdown + `language` field passed through `rag.py` |
| 4 | Voice chat | Web Speech API in the widget (speech-to-text + text-to-speech) |
| 5 | Many sites + tokens | `store.py` (tokens) + per-site Chroma collections (isolation) |
| 6 | Private database questions | extension point — see below |
| 7 | Polish & scale | hosted vector DB, caching, scheduled re-crawl, dashboard |

### Extending to Phase 6 (private data, advanced)

A website chatbot can read the public front-end but **not** the back-end database — that data is private by design. To answer questions like "where is my order?", expose a **secure, read-only API on the client's side** and let the model call it as a tool only when a question needs live data, with strict checks so only allowed data is ever reachable. Concretely: add a tool definition to the LLM call in `llm.py`, implement a small allow-listed HTTP client that calls the client's read-only endpoint, and route order-style questions to it. Treat this as a deliberate, late add-on — never give the bot open database access.

### Keeping answers fresh (Phase 7)

Websites change. Schedule a periodic re-crawl (e.g. weekly) by calling `app.ingest.ingest_site` from a cron job or a background scheduler. Re-ingestion replaces a site's content cleanly, so answers do not go stale.

---

## Testing

```bash
python tests/smoke_test.py
```

The smoke test mocks only the embedder and the LLM (the external/heavy pieces) and exercises everything else for real: chunking, Chroma storage, per-site isolation, retrieval ranking, token auth, and all HTTP endpoints.

---

## Best practices baked in

The grounding rule lives in `rag.py` and is enforced on every answer. Every answer carries its **source pages** so visitors can verify it and you can debug bad answers quickly. The **front-end/back-end line** is respected: public content is the whole focus, private data is an explicit, secured add-on. Starting with **hosted LLM APIs and local embeddings** keeps cost and complexity low, and you can switch to self-hosted models later by editing only `llm.py` and `embeddings.py`.
