"""Data access helpers. Plain sqlite3; rows are returned as dicts."""

import json
import sqlite3
from typing import Any, Iterable

from feynman.db.conn import now_iso


def _row(r: sqlite3.Row | None) -> dict | None:
    return dict(r) if r is not None else None


def _rows(rs: Iterable[sqlite3.Row]) -> list[dict]:
    return [dict(r) for r in rs]


# ---------- courses ----------

def create_course(
    conn: sqlite3.Connection,
    name: str,
    exam_date: str | None = None,
    default_mode: str | None = None,
    has_materials: bool = True,
) -> int:
    if default_mode is None:
        default_mode = "have_to" if exam_date else "want_to"
    cur = conn.execute(
        "INSERT INTO courses (name, exam_date, default_mode, has_materials, created_at) VALUES (?, ?, ?, ?, ?)",
        (name, exam_date, default_mode, int(has_materials), now_iso()),
    )
    conn.commit()
    return cur.lastrowid


def get_course(conn: sqlite3.Connection, course_id: int) -> dict | None:
    return _row(conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone())


def list_courses(conn: sqlite3.Connection) -> list[dict]:
    return _rows(conn.execute("SELECT * FROM courses ORDER BY created_at DESC"))


def update_course(conn: sqlite3.Connection, course_id: int, **fields: Any) -> None:
    allowed = {"name", "exam_date", "default_mode"}
    sets = {k: v for k, v in fields.items() if k in allowed}
    if not sets:
        return
    assignments = ", ".join(f"{k} = ?" for k in sets)
    conn.execute(f"UPDATE courses SET {assignments} WHERE id = ?", (*sets.values(), course_id))
    conn.commit()


# ---------- documents & pages ----------

def create_document(
    conn: sqlite3.Connection, course_id: int, filename: str, short_name: str, path: str, sha256: str
) -> int:
    cur = conn.execute(
        "INSERT INTO documents (course_id, filename, short_name, path, sha256, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        (course_id, filename, short_name, path, sha256, now_iso()),
    )
    conn.commit()
    return cur.lastrowid


def get_document(conn: sqlite3.Connection, document_id: int) -> dict | None:
    return _row(conn.execute("SELECT * FROM documents WHERE id = ?", (document_id,)).fetchone())


def list_documents(conn: sqlite3.Connection, course_id: int) -> list[dict]:
    return _rows(
        conn.execute(
            "SELECT id, course_id, filename, short_name, page_count, status, progress, error, created_at"
            " FROM documents WHERE course_id = ? ORDER BY filename",
            (course_id,),
        )
    )


def set_document_status(
    conn: sqlite3.Connection, document_id: int, status: str, progress: str | None = None, error: str | None = None
) -> None:
    conn.execute(
        "UPDATE documents SET status = ?, progress = ?, error = ? WHERE id = ?",
        (status, progress, error, document_id),
    )
    conn.commit()


def page_label(short_name: str, page_no: int) -> str:
    return f"[{short_name} p.{page_no}]"


def get_pages(conn: sqlite3.Connection, page_ids: list[int]) -> list[dict]:
    if not page_ids:
        return []
    q = ",".join("?" * len(page_ids))
    rows = _rows(
        conn.execute(
            f"SELECT p.*, d.short_name, d.course_id FROM pages p JOIN documents d ON d.id = p.document_id"
            f" WHERE p.id IN ({q}) ORDER BY d.filename, p.page_no",
            page_ids,
        )
    )
    for r in rows:
        r["label"] = page_label(r["short_name"], r["page_no"])
    return rows


def pages_for_document(conn: sqlite3.Connection, document_id: int) -> list[dict]:
    rows = _rows(
        conn.execute(
            "SELECT p.*, d.short_name FROM pages p JOIN documents d ON d.id = p.document_id"
            " WHERE p.document_id = ? ORDER BY p.page_no",
            (document_id,),
        )
    )
    for r in rows:
        r["label"] = page_label(r["short_name"], r["page_no"])
    return rows


# ---------- concepts ----------

def insert_concept(
    conn: sqlite3.Connection,
    course_id: int,
    name: str,
    summary: str,
    source: str,
    position: int | None = None,
    sim_idea: str | None = None,
) -> int:
    if position is None:
        position = conn.execute(
            "SELECT COALESCE(MAX(position), -1) + 1 FROM concepts WHERE course_id = ?", (course_id,)
        ).fetchone()[0]
    cur = conn.execute(
        "INSERT INTO concepts (course_id, name, summary, source, position, sim_idea) VALUES (?, ?, ?, ?, ?, ?)",
        (course_id, name, summary, source, position, (sim_idea or "").strip() or None),
    )
    conn.execute("INSERT INTO concept_state (concept_id) VALUES (?)", (cur.lastrowid,))
    return cur.lastrowid


def get_concept(conn: sqlite3.Connection, concept_id: int) -> dict | None:
    concepts = _hydrate_concepts(
        conn, _rows(conn.execute("SELECT * FROM concepts WHERE id = ?", (concept_id,)))
    )
    return concepts[0] if concepts else None


def list_concepts(conn: sqlite3.Connection, course_id: int, include_archived: bool = False) -> list[dict]:
    sql = "SELECT * FROM concepts WHERE course_id = ?"
    if not include_archived:
        sql += " AND archived = 0"
    sql += " ORDER BY position, id"
    return _hydrate_concepts(conn, _rows(conn.execute(sql, (course_id,))))


def _hydrate_concepts(conn: sqlite3.Connection, concepts: list[dict]) -> list[dict]:
    for c in concepts:
        cid = c["id"]
        c["prereq_ids"] = [r[0] for r in conn.execute("SELECT prereq_id FROM prerequisites WHERE concept_id = ?", (cid,))]
        c["external_prereqs"] = [
            r[0] for r in conn.execute("SELECT name FROM external_prereqs WHERE concept_id = ? ORDER BY name", (cid,))
        ]
        c["page_ids"] = [
            r[0]
            for r in conn.execute(
                "SELECT cp.page_id FROM concept_pages cp JOIN pages p ON p.id = cp.page_id"
                " JOIN documents d ON d.id = p.document_id WHERE cp.concept_id = ? ORDER BY d.filename, p.page_no",
                (cid,),
            )
        ]
        c["sources"] = _rows(conn.execute("SELECT url, title FROM concept_sources WHERE concept_id = ?", (cid,)))
        c["state"] = _row(conn.execute("SELECT * FROM concept_state WHERE concept_id = ?", (cid,)).fetchone())
        c["reviewed_by_learner"] = bool(c["reviewed_by_learner"])
        c["archived"] = bool(c["archived"])
    return concepts


def set_concept_links(
    conn: sqlite3.Connection,
    concept_id: int,
    *,
    prereq_ids: list[int] | None = None,
    external_prereqs: list[str] | None = None,
    page_ids: list[int] | None = None,
    sources: list[dict] | None = None,
) -> None:
    if prereq_ids is not None:
        conn.execute("DELETE FROM prerequisites WHERE concept_id = ?", (concept_id,))
        conn.executemany(
            "INSERT OR IGNORE INTO prerequisites (concept_id, prereq_id) VALUES (?, ?)",
            [(concept_id, p) for p in prereq_ids if p != concept_id],
        )
    if external_prereqs is not None:
        conn.execute("DELETE FROM external_prereqs WHERE concept_id = ?", (concept_id,))
        conn.executemany(
            "INSERT OR IGNORE INTO external_prereqs (concept_id, name) VALUES (?, ?)",
            [(concept_id, n) for n in external_prereqs if n.strip()],
        )
    if page_ids is not None:
        conn.execute("DELETE FROM concept_pages WHERE concept_id = ?", (concept_id,))
        conn.executemany(
            "INSERT OR IGNORE INTO concept_pages (concept_id, page_id) VALUES (?, ?)",
            [(concept_id, p) for p in page_ids],
        )
    if sources is not None:
        conn.execute("DELETE FROM concept_sources WHERE concept_id = ?", (concept_id,))
        conn.executemany(
            "INSERT INTO concept_sources (concept_id, url, title) VALUES (?, ?, ?)",
            [(concept_id, s["url"], s.get("title")) for s in sources],
        )


def get_state(conn: sqlite3.Connection, concept_id: int) -> dict:
    return _row(conn.execute("SELECT * FROM concept_state WHERE concept_id = ?", (concept_id,)).fetchone())


# ---------- simulations ----------

def _hydrate_simulation(sim: dict | None) -> dict | None:
    if sim:
        sim["meta"] = json.loads(sim.pop("meta_json")) if sim["meta_json"] else None
        sim["attempts"] = json.loads(sim.pop("attempts_json"))
    return sim


def insert_simulation(conn: sqlite3.Connection, concept_id: int, session_id: int | None) -> int:
    cur = conn.execute(
        "INSERT INTO simulations (concept_id, session_id, status, created_at, updated_at) VALUES (?, ?, 'building', ?, ?)",
        (concept_id, session_id, now_iso(), now_iso()),
    )
    conn.commit()
    return cur.lastrowid


def finish_simulation(
    conn: sqlite3.Connection, sim_id: int, status: str, html: str | None, meta: dict | None, attempts: list[dict]
) -> None:
    conn.execute(
        "UPDATE simulations SET status = ?, html = ?, meta_json = ?, attempts_json = ?, updated_at = ? WHERE id = ?",
        (status, html, json.dumps(meta) if meta else None, json.dumps(attempts), now_iso(), sim_id),
    )
    conn.commit()


def get_simulation(conn: sqlite3.Connection, sim_id: int) -> dict | None:
    return _hydrate_simulation(_row(conn.execute("SELECT * FROM simulations WHERE id = ?", (sim_id,)).fetchone()))


def get_ready_simulation(conn: sqlite3.Connection, concept_id: int) -> dict | None:
    return _hydrate_simulation(
        _row(
            conn.execute(
                "SELECT * FROM simulations WHERE concept_id = ? AND status = 'ready' ORDER BY id DESC LIMIT 1",
                (concept_id,),
            ).fetchone()
        )
    )


def sim_status(conn: sqlite3.Connection, concept_id: int, session_id: int | None = None) -> str:
    """ready | building | failed | none. `failed` only counts failures from `session_id` (one try per session)."""
    if get_ready_simulation(conn, concept_id):
        return "ready"
    if conn.execute("SELECT 1 FROM simulations WHERE concept_id = ? AND status = 'building'", (concept_id,)).fetchone():
        return "building"
    if session_id is not None and conn.execute(
        "SELECT 1 FROM simulations WHERE concept_id = ? AND session_id = ? AND status = 'failed'",
        (concept_id, session_id),
    ).fetchone():
        return "failed"
    return "none"


# ---------- sessions & events ----------

def get_session(conn: sqlite3.Connection, session_id: int) -> dict | None:
    s = _row(conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone())
    if s:
        s["proposed_plan"] = json.loads(s.pop("proposed_plan_json"))
        s["chosen_plan"] = json.loads(s.pop("chosen_plan_json")) if s["chosen_plan_json"] else None
    return s


def close_open_sessions(conn: sqlite3.Connection, course_id: int, except_id: int) -> list[int]:
    """End every other started-but-open session of the course, at its last event (the learner moved on).
    Returns the closed ids; the caller adds their `session_done` events."""
    ids = [
        r[0]
        for r in conn.execute(
            "SELECT id FROM sessions WHERE course_id = ? AND id != ? AND started_at IS NOT NULL AND ended_at IS NULL",
            (course_id, except_id),
        )
    ]
    for sid in ids:
        conn.execute(
            "UPDATE sessions SET ended_at = COALESCE("
            " (SELECT MAX(created_at) FROM session_events WHERE session_id = ?), ?) WHERE id = ?",
            (sid, now_iso(), sid),
        )
    return ids


def add_event(conn: sqlite3.Connection, session_id: int, channel: str, type_: str, payload: dict) -> None:
    conn.execute(
        "INSERT INTO session_events (session_id, channel, type, payload_json, created_at) VALUES (?, ?, ?, ?, ?)",
        (session_id, channel, type_, json.dumps(payload), now_iso()),
    )
    conn.commit()


def list_events(conn: sqlite3.Connection, session_id: int) -> list[dict]:
    rows = _rows(
        conn.execute("SELECT * FROM session_events WHERE session_id = ? ORDER BY id", (session_id,))
    )
    for r in rows:
        r["payload"] = json.loads(r.pop("payload_json"))
    return rows


def log_tangent(conn: sqlite3.Connection, session_id: int | None, course_id: int | None, text: str) -> int:
    cur = conn.execute(
        "INSERT INTO tangents (session_id, course_id, text, created_at) VALUES (?, ?, ?, ?)",
        (session_id, course_id, text, now_iso()),
    )
    conn.commit()
    return cur.lastrowid


# ---------- llm usage ----------

def usage_summary(conn: sqlite3.Connection, session_id: int | None = None) -> list[dict]:
    """Calls, tokens and cost per purpose and model, optionally for one session. `unpriced` counts rows
    with unknown cost (logged before thinking tokens were recorded, or a model missing from llm/pricing.py)."""
    where, params = ("WHERE session_id = ?", (session_id,)) if session_id is not None else ("", ())
    return _rows(
        conn.execute(
            "SELECT purpose, model, COUNT(*) AS calls,"
            " COALESCE(SUM(input_tokens), 0) AS input_tokens, COALESCE(SUM(output_tokens), 0) AS output_tokens,"
            " COALESCE(SUM(thinking_tokens), 0) AS thinking_tokens, COALESCE(SUM(cached_tokens), 0) AS cached_tokens,"
            " COALESCE(SUM(search_queries), 0) AS search_queries, COALESCE(SUM(cost_usd), 0) AS cost_usd,"
            " SUM(cost_usd IS NULL) AS unpriced, SUM(error IS NOT NULL) AS errors"
            f" FROM llm_calls {where} GROUP BY purpose, model ORDER BY cost_usd DESC, calls DESC",
            params,
        )
    )


def search_queries_this_month(conn: sqlite3.Connection) -> int:
    """Grounding searches since the 1st (UTC); the paid tier includes 5,000 free per month."""
    month = now_iso()[:7]
    return conn.execute(
        "SELECT COALESCE(SUM(search_queries), 0) FROM llm_calls WHERE substr(created_at, 1, 7) = ?", (month,)
    ).fetchone()[0]


def list_llm_calls(
    conn: sqlite3.Connection, session_id: int | None = None, purpose: str | None = None, limit: int = 20
) -> list[dict]:
    """Most recent calls first."""
    clauses, params = [], []
    if session_id is not None:
        clauses.append("session_id = ?")
        params.append(session_id)
    if purpose is not None:
        clauses.append("purpose = ?")
        params.append(purpose)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return _rows(
        conn.execute(f"SELECT * FROM llm_calls {where} ORDER BY id DESC LIMIT ?", (*params, limit))
    )


def get_llm_call(conn: sqlite3.Connection, call_id: int) -> dict | None:
    """The call row plus its `request` and `response` (None when not logged, e.g. before migration 005)."""
    call = _row(
        conn.execute(
            "SELECT c.*, p.request_json, p.response_json FROM llm_calls c"
            " LEFT JOIN llm_payloads p ON p.call_id = c.id WHERE c.id = ?",
            (call_id,),
        ).fetchone()
    )
    if call is None:
        return None
    for key in ("request", "response"):
        raw = call.pop(f"{key}_json")
        call[key] = json.loads(raw) if raw else None
    return call
