"""Pipeline B — Query.

Ties retrieval and generation together. The single most important rule lives
here: the model is instructed to answer ONLY from the retrieved website content
and to say it does not have the information when the content does not cover the
question. This grounding is what keeps the bot accurate.
"""

from __future__ import annotations

from typing import Dict, List

from .config import settings
from .embeddings import get_embedder
from .llm import get_llm
from .models import ChatTurn, Source
from .vectorstore import Match, search

SYSTEM_TEMPLATE = """You are a helpful assistant for the website "{site_name}".

Rules you must follow:
1. Answer ONLY using the information in the CONTEXT below. Do not use outside
   knowledge and do not invent facts.
2. If the context does not contain the answer, reply exactly: "I don't have that
   information." (translated into the requested language). Do not guess.
3. Write the answer in {language}.
4. Be concise and friendly. Do not mention the words "context" or "chunks" to
   the visitor.

CONTEXT:
{context}
"""

NO_CONTEXT_MESSAGE = "I don't have that information."


def _build_context(matches: List[Match]) -> str:
    blocks = []
    for i, m in enumerate(matches, start=1):
        blocks.append(f"[Source {i} — {m.title} ({m.url})]\n{m.text}")
    return "\n\n".join(blocks)


def _dedupe_sources(matches: List[Match]) -> List[Source]:
    seen: Dict[str, Source] = {}
    for m in matches:
        existing = seen.get(m.url)
        if existing is None or m.score > existing.score:
            seen[m.url] = Source(url=m.url, title=m.title, score=round(m.score, 4))
    return sorted(seen.values(), key=lambda s: s.score, reverse=True)


def answer_question(
    site_id: str,
    site_name: str,
    question: str,
    language: str = "English",
    history: List[ChatTurn] | None = None,
) -> tuple[str, List[Source], bool]:
    """Return (answer_text, sources, grounded)."""
    history = history or []

    # 1) Embed the question and retrieve the closest stored chunks.
    query_vector = get_embedder().embed_one(question)
    matches = search(site_id, query_vector, top_k=settings.top_k)

    # 2) Nothing relevant found -> decline rather than hallucinate.
    if not matches:
        return NO_CONTEXT_MESSAGE, [], False

    # 3) Assemble the grounded prompt.
    system = SYSTEM_TEMPLATE.format(
        site_name=site_name,
        language=language,
        context=_build_context(matches),
    )

    messages: List[Dict[str, str]] = []
    for turn in history[-6:]:  # keep a short rolling window for follow-ups
        role = "assistant" if turn.role == "assistant" else "user"
        messages.append({"role": role, "content": turn.content})
    messages.append({"role": "user", "content": question})

    # 4) Generate the answer.
    answer = get_llm().complete(system, messages)

    grounded = NO_CONTEXT_MESSAGE.lower() not in answer.lower()
    sources = _dedupe_sources(matches) if grounded else []
    return answer, sources, grounded
