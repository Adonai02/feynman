import re
import sqlite3

from feynman.db import repo

_STOP = {
    "the", "a", "an", "and", "or", "of", "to", "in", "is", "are", "why", "how", "what", "does", "do",
    "it", "for", "on", "with", "be", "can", "this", "that", "when", "which", "i", "me", "my",
}


def fts_query(text: str) -> str | None:
    tokens = [t for t in re.findall(r"[A-Za-z0-9*]+", text.lower()) if t not in _STOP and len(t) > 1]
    if not tokens:
        return None
    # Quote each token so FTS5 syntax characters in user text can't break the query.
    return " OR ".join(f'"{t}"' for t in dict.fromkeys(tokens))


def search_course(conn: sqlite3.Connection, course_id: int, query: str, limit: int = 5) -> list[dict]:
    """BM25 over page text + figure descriptions, restricted to one course."""
    q = fts_query(query)
    if q is None:
        return []
    rows = conn.execute(
        "SELECT f.page_id, bm25(pages_fts, 1.0, 0.7) AS score"
        " FROM pages_fts f JOIN pages p ON p.id = f.page_id JOIN documents d ON d.id = p.document_id"
        " WHERE pages_fts MATCH ? AND d.course_id = ? ORDER BY score LIMIT ?",
        (q, course_id, limit),
    ).fetchall()
    order = [r["page_id"] for r in rows]
    pages = {p["id"]: p for p in repo.get_pages(conn, order)}
    return [pages[i] for i in order if i in pages]


def page_payload(page: dict, max_chars: int = 1500) -> dict:
    """What a tool returns to the model for one page."""
    out = {"page_id": page["id"], "cite_as": page["label"], "text": page["text"][:max_chars]}
    if page.get("figure_description"):
        out["figure"] = page["figure_description"]
    return out
