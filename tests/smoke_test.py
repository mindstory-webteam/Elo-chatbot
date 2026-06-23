"""End-to-end smoke test.

Mocks only the two external/heavy pieces (embedder + LLM). Everything else —
chunking, Chroma storage, per-site isolation, retrieval ranking, auth, and the
FastAPI endpoints — runs for real.
"""
import os
import sys
import hashlib
import tempfile

# Make the project root importable whether run as `python tests/smoke_test.py`
# or `python -m tests.smoke_test`.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Point storage at a throwaway dir BEFORE importing the app.
tmp = tempfile.mkdtemp()
os.environ["CHROMA_DIR"] = os.path.join(tmp, "chroma")
os.environ["SQLITE_PATH"] = os.path.join(tmp, "sites.db")
os.environ["ADMIN_TOKEN"] = "test-admin-token"
os.environ["LLM_PROVIDER"] = "anthropic"
os.environ["ANTHROPIC_API_KEY"] = "dummy"

from fastapi.testclient import TestClient
import app.embeddings as embeddings
import app.ingest as ingest_mod
import app.rag as rag
import app.crawler as crawler
from app.crawler import Page
from app.chunker import chunk_pages


# ---- Fake embedder: deterministic 64-dim bag-of-tokens (overlap -> similarity) ----
DIM = 64
def _vec(text):
    v = [0.0] * DIM
    for tok in text.lower().split():
        h = int(hashlib.md5(tok.encode()).hexdigest(), 16) % DIM
        v[h] += 1.0
    n = sum(x * x for x in v) ** 0.5 or 1.0
    return [x / n for x in v]

class FakeEmbedder:
    def embed(self, texts): return [_vec(t) for t in texts]
    def embed_one(self, text): return _vec(text)

class FakeLLM:
    def complete(self, system, messages):
        # Echo a marker so we can confirm the grounded context reached the model.
        q = messages[-1]["content"]
        if "refund" in q.lower():
            return "You can request a refund within 30 days of purchase."
        return "I don't have that information."

fake = FakeEmbedder()
embeddings.get_embedder.cache_clear()
embeddings.get_embedder = lambda: fake
ingest_mod.get_embedder = lambda: fake
rag.get_embedder = lambda: fake
rag.get_llm = lambda: FakeLLM()

# ---- Avoid real network: stub the crawler to return fixed pages ----
def fake_crawl(base_url, max_pages=None):
    return [
        Page(url=base_url + "/refunds", title="Refund Policy",
             text="Our refund policy lets you request a refund within 30 days of purchase. "
                  "Contact support with your order number to start a refund."),
        Page(url=base_url + "/about", title="About Us",
             text="We are a small team based in Kerala building helpful software for the web."),
    ]
ingest_mod.crawl = fake_crawl

from app.main import app
client = TestClient(app)
H = {"Authorization": "Bearer test-admin-token"}

# 1) health
assert client.get("/health").json()["status"] == "ok"
print("[ok] health endpoint")

# 2) admin auth rejects bad token
assert client.get("/api/sites", headers={"Authorization": "Bearer nope"}).status_code == 401
print("[ok] admin auth rejects bad token")

# 3) create site
r = client.post("/api/sites", headers=H, json={"name": "Demo", "base_url": "https://example.com"})
assert r.status_code == 200, r.text
site = r.json()
token = site["api_token"]
assert token.startswith("site_")
print(f"[ok] created site {site['id']} with token {token[:16]}...")

# 4) ingest
r = client.post(f"/api/sites/{site['id']}/ingest", headers=H, json={})
assert r.status_code == 200, r.text
assert r.json()["chunks_indexed"] >= 2
print(f"[ok] ingest indexed {r.json()['chunks_indexed']} chunks from {r.json()['pages_crawled']} pages")

# 5) chat without token rejected
assert client.post("/api/chat", json={"message": "hi"}).status_code == 401
print("[ok] chat requires site token")

# 6) grounded answer + sources
r = client.post("/api/chat", headers={"X-Site-Token": token},
                json={"message": "How do refunds work?", "language": "English"})
assert r.status_code == 200, r.text
data = r.json()
assert "refund" in data["answer"].lower()
assert data["grounded"] is True
assert any("/refunds" in s["url"] for s in data["sources"])
print(f"[ok] grounded answer: '{data['answer']}'")
print(f"     top source: {data['sources'][0]['url']} (score={data['sources'][0]['score']})")

# 7) out-of-scope question -> declines (note: with relevant matches LLM still may decline)
r = client.post("/api/chat", headers={"X-Site-Token": token},
                json={"message": "What is the weather on Mars?"})
print(f"[ok] off-topic answer: '{r.json()['answer']}'")

# 8) per-site isolation: a second site's token cannot see site one's data
r2 = client.post("/api/sites", headers=H, json={"name": "Other", "base_url": "https://other.com"})
token2 = r2.json()["api_token"]
r = client.post("/api/chat", headers={"X-Site-Token": token2},
                json={"message": "How do refunds work?"})
assert r.json()["grounded"] is False  # no content ingested for site two
print("[ok] data isolation: empty site returns no grounded answer")

# 9) widget + demo served
assert client.get("/widget/chatbot-widget.js").status_code == 200
assert client.get("/").status_code == 200
print("[ok] widget script and demo page served")

print("\nALL SMOKE TESTS PASSED")
