"""Web search as a separate grounded Gemini call.

We don't combine Gemini's built-in google_search with our function tools in one
request: that only works on some models/APIs. Instead the tutor calls a normal
`search_web` function tool, and this module answers it with a grounded request
that uses only google_search. Sources come back from grounding metadata.
"""

from feynman.llm.client import LLMClient
from feynman.llm.types import Message

_INSTRUCTION = (
    "Answer the question accurately and concisely (at most 200 words) using Google Search. "
    "Prefer university course pages, textbooks, papers, and well-known references. "
    "If sources disagree, say so."
)


def search_web(llm: LLMClient, model: str, query: str) -> dict:
    resp = llm.generate(
        purpose="search_web",
        model=model,
        system=_INSTRUCTION,
        messages=[Message.user(query)],
        google_search=True,
    )
    sources = [{"url": s.url, "title": s.title} for s in resp.sources[:6]]
    return {
        "answer": resp.text.strip(),
        "sources": sources,
        "note": "No sources returned; treat as uncited." if not sources else None,
    }
