import json
import shutil
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

from feynman.db import repo
from feynman.db.conn import transaction
from feynman.deps import get_deps
from feynman.ingest.pipeline import ingest_document, register_upload
from feynman.topics.open_topic import create_open_topic

router = APIRouter(prefix="/api")


def _valid_date(v: str | None) -> str | None:
    if v:
        date.fromisoformat(v)
    return v or None


def _valid_mode(v: str | None) -> str | None:
    if v not in (None, "have_to", "want_to"):
        raise ValueError("default_mode must be have_to or want_to")
    return v


class CourseIn(BaseModel):
    name: str = Field(min_length=1)
    exam_date: str | None = None
    default_mode: str | None = None

    _check_date = field_validator("exam_date")(_valid_date)
    _check_mode = field_validator("default_mode")(_valid_mode)


class CoursePatch(BaseModel):
    name: str | None = None
    exam_date: str | None = None
    default_mode: str | None = None

    _check_date = field_validator("exam_date")(_valid_date)
    _check_mode = field_validator("default_mode")(_valid_mode)


def _course_or_404(conn, course_id: int) -> dict:
    course = repo.get_course(conn, course_id)
    if course is None:
        raise HTTPException(404, "Course not found")
    return course


@router.get("/courses")
def list_courses():
    conn = get_deps().db()
    try:
        out = []
        for c in repo.list_courses(conn):
            counts = conn.execute(
                "SELECT s.mastery, COUNT(*) FROM concepts k JOIN concept_state s ON s.concept_id = k.id"
                " WHERE k.course_id = ? AND k.archived = 0 GROUP BY s.mastery",
                (c["id"],),
            ).fetchall()
            c["mastery_counts"] = {r[0]: r[1] for r in counts}
            out.append(c)
        return out
    finally:
        conn.close()


@router.post("/courses")
def create_course(body: CourseIn):
    conn = get_deps().db()
    try:
        cid = repo.create_course(conn, body.name.strip(), body.exam_date, body.default_mode)
        return repo.get_course(conn, cid)
    finally:
        conn.close()


@router.get("/courses/{course_id}")
def get_course(course_id: int):
    conn = get_deps().db()
    try:
        course = _course_or_404(conn, course_id)
        course["documents"] = repo.list_documents(conn, course_id)
        return course
    finally:
        conn.close()


@router.patch("/courses/{course_id}")
def patch_course(course_id: int, body: CoursePatch):
    conn = get_deps().db()
    try:
        _course_or_404(conn, course_id)
        repo.update_course(conn, course_id, **body.model_dump(exclude_unset=True))
        return repo.get_course(conn, course_id)
    finally:
        conn.close()


@router.delete("/courses/{course_id}")
def delete_course(course_id: int):
    """Delete a course with everything learned in it: syllabus, checks, sessions, uploaded PDFs and rendered pages.
    LLM usage rows stay, so cost totals remain true."""
    deps = get_deps()
    conn = deps.db()
    try:
        _course_or_404(conn, course_id)
        doc_ids = [d["id"] for d in repo.list_documents(conn, course_id)]
        with transaction(conn):
            _drop_page_index(conn, doc_ids)
            conn.execute("DELETE FROM courses WHERE id = ?", (course_id,))
    finally:
        conn.close()
    shutil.rmtree(deps.settings.pdf_dir / str(course_id), ignore_errors=True)
    for doc_id in doc_ids:
        shutil.rmtree(deps.settings.pages_dir / str(doc_id), ignore_errors=True)
    return {"ok": True}


def _drop_page_index(conn, doc_ids: list[int]) -> None:
    """The full-text index is a virtual table with no foreign keys, so its rows go by hand."""
    for doc_id in doc_ids:
        conn.execute(
            "DELETE FROM pages_fts WHERE page_id IN (SELECT id FROM pages WHERE document_id = ?)", (doc_id,)
        )


RESUME_WINDOW = timedelta(days=2)


@router.get("/today")
def today():
    """What there is to do right now, across courses: sessions to resume, reviews due, new concepts ready."""
    conn = get_deps().db()
    try:
        now = datetime.now(timezone.utc)
        out = []
        for c in repo.list_courses(conn):
            concepts = repo.list_concepts(conn, c["id"])
            by_id = {k["id"]: k for k in concepts}
            due = [
                k
                for k in concepts
                if k["state"]["mastery"] != "unseen"
                and k["state"]["due_at"]
                and datetime.fromisoformat(k["state"]["due_at"]) <= now
            ]
            new = [
                k
                for k in concepts
                if k["state"]["mastery"] == "unseen"
                and k["source"] != "llm"
                and all(by_id.get(p, {}).get("state", {}).get("mastery") != "learning" for p in k["prereq_ids"])
            ]
            upcoming = sorted(
                k["state"]["due_at"]
                for k in concepts
                if k["state"]["mastery"] != "unseen" and k["state"]["due_at"] and k not in due
            )
            open_session = conn.execute(
                "SELECT s.id, s.chosen_plan_json, s.current_index,"
                " COALESCE((SELECT MAX(e.created_at) FROM session_events e WHERE e.session_id = s.id), s.started_at)"
                "   AS last_event_at"
                " FROM sessions s WHERE s.course_id = ? AND s.started_at IS NOT NULL AND s.ended_at IS NULL"
                " ORDER BY s.id DESC LIMIT 1",
                (c["id"],),
            ).fetchone()
            resume = None
            # A session left for days is not "in progress" any more: what is due matters more than where
            # an old lesson stopped. It can still be reopened from the course page.
            fresh = open_session and now - datetime.fromisoformat(open_session["last_event_at"]) <= RESUME_WINDOW
            if fresh:
                plan = json.loads(open_session["chosen_plan_json"] or "[]")
                index = min(open_session["current_index"], len(plan) - 1) if plan else 0
                resume = {
                    "session_id": open_session["id"],
                    "concept": plan[index]["name"] if plan else None,
                    "last_event_at": open_session["last_event_at"],
                }
            last = conn.execute(
                "SELECT MAX(ch.created_at) FROM checks ch JOIN concepts k ON k.id = ch.concept_id WHERE k.course_id = ?",
                (c["id"],),
            ).fetchone()[0]
            out.append(
                {
                    "course_id": c["id"],
                    "name": c["name"],
                    "mode": c["default_mode"],
                    "exam_date": c["exam_date"],
                    "due": len(due),
                    "due_names": [k["name"] for k in sorted(due, key=lambda k: k["state"]["due_at"])[:3]],
                    "new_ready": len(new),
                    "next_new": new[0]["name"] if new else None,
                    "next_due_at": upcoming[0] if upcoming else None,
                    "concepts": len(concepts),
                    "resume": resume,
                    "last_check_at": last,
                }
            )
        return out
    finally:
        conn.close()


@router.post("/courses/{course_id}/documents")
async def upload_documents(course_id: int, files: list[UploadFile], background: BackgroundTasks):
    deps = get_deps()
    conn = deps.db()
    try:
        _course_or_404(conn, course_id)
    finally:
        conn.close()
    ids = []
    for f in files:
        if not (f.filename or "").lower().endswith(".pdf"):
            raise HTTPException(400, f"Only PDF files are supported in v1: {f.filename}")
        data = await f.read()
        if not data.startswith(b"%PDF"):
            raise HTTPException(400, f"Not a PDF: {f.filename}")
        doc_id = register_upload(deps, course_id, f.filename, data)
        background.add_task(ingest_document, deps, doc_id)
        ids.append(doc_id)
    return {"document_ids": ids}


@router.get("/courses/{course_id}/documents")
def list_documents(course_id: int):
    conn = get_deps().db()
    try:
        return repo.list_documents(conn, course_id)
    finally:
        conn.close()


@router.post("/documents/{document_id}/retry")
def retry_document(document_id: int, background: BackgroundTasks):
    deps = get_deps()
    conn = deps.db()
    try:
        doc = repo.get_document(conn, document_id)
        if doc is None:
            raise HTTPException(404, "Document not found")
        if doc["status"] not in ("failed",):
            raise HTTPException(400, "Only failed documents can be retried")
        repo.set_document_status(conn, document_id, "pending")
    finally:
        conn.close()
    background.add_task(ingest_document, deps, document_id)
    return {"ok": True}


@router.delete("/documents/{document_id}")
def delete_document(document_id: int):
    """Remove a deck and its pages. Concepts stay (their progress is the learner's), minus the page links."""
    deps = get_deps()
    conn = deps.db()
    try:
        doc = repo.get_document(conn, document_id)
        if doc is None:
            raise HTTPException(404, "Document not found")
        if doc["status"] == "processing":
            raise HTTPException(409, "This document is still being read. Try again when it has finished.")
        with transaction(conn):
            _drop_page_index(conn, [document_id])
            conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))
    finally:
        conn.close()
    Path(doc["path"]).unlink(missing_ok=True)
    shutil.rmtree(deps.settings.pages_dir / str(document_id), ignore_errors=True)
    return {"ok": True}


# ---------- concepts ----------

class ConceptIn(BaseModel):
    key: str  # existing id as a string, or a client-generated key like "new-1"
    name: str = Field(min_length=1)
    summary: str = ""
    prereq_keys: list[str] = Field(default_factory=list)
    external_prereqs: list[str] = Field(default_factory=list)
    page_ids: list[int] | None = None
    sim_idea: str | None = None


class ConceptsPut(BaseModel):
    concepts: list[ConceptIn]
    accept: bool = False


@router.get("/courses/{course_id}/concepts")
def get_concepts(course_id: int):
    conn = get_deps().db()
    try:
        _course_or_404(conn, course_id)
        concepts = repo.list_concepts(conn, course_id)
        all_pages = {pid for c in concepts for pid in c["page_ids"]}
        labels = {p["id"]: p["label"] for p in repo.get_pages(conn, list(all_pages))}
        for c in concepts:
            c["pages"] = [{"id": pid, "label": labels.get(pid)} for pid in c["page_ids"]]
            c["sim_status"] = repo.sim_status(conn, c["id"])
            c["harvested_questions"] = [
                r[0] for r in conn.execute("SELECT text FROM harvested_questions WHERE concept_id = ?", (c["id"],))
            ]
        return concepts
    finally:
        conn.close()


@router.put("/courses/{course_id}/concepts")
def put_concepts(course_id: int, body: ConceptsPut):
    """Replace the syllabus with the learner's edited list.

    Order of the list = syllabus order. Existing concepts missing from the list are
    archived (kept for history, hidden from planning). `accept` marks the list reviewed.
    """
    conn = get_deps().db()
    try:
        _course_or_404(conn, course_id)
        existing = {str(c["id"]): c for c in repo.list_concepts(conn, course_id, include_archived=True)}
        keys = [c.key for c in body.concepts]
        if len(keys) != len(set(keys)):
            raise HTTPException(400, "Duplicate concept keys")
        names = [c.name.strip().lower() for c in body.concepts]
        if len(names) != len(set(names)):
            raise HTTPException(400, "Two concepts have the same name")

        with transaction(conn):
            id_by_key: dict[str, int] = {}
            for pos, c in enumerate(body.concepts):
                if c.key in existing:
                    cid = existing[c.key]["id"]
                    conn.execute(
                        "UPDATE concepts SET name = ?, summary = ?, position = ?, archived = 0,"
                        " reviewed_by_learner = MAX(reviewed_by_learner, ?) WHERE id = ?",
                        (c.name.strip(), c.summary.strip(), pos, int(body.accept), cid),
                    )
                    if "sim_idea" in c.model_fields_set:  # omitted field = keep the stored idea
                        idea = (c.sim_idea or "").strip() or None
                        if idea != existing[c.key]["sim_idea"]:
                            # A simulation built for the old idea would otherwise be reused for ever.
                            conn.execute("DELETE FROM simulations WHERE concept_id = ?", (cid,))
                        conn.execute("UPDATE concepts SET sim_idea = ? WHERE id = ?", (idea, cid))
                else:
                    cid = repo.insert_concept(
                        conn, course_id, c.name.strip(), c.summary.strip(), "learner", pos, sim_idea=c.sim_idea
                    )
                    conn.execute("UPDATE concepts SET reviewed_by_learner = ? WHERE id = ?", (int(body.accept), cid))
                id_by_key[c.key] = cid
            for c in body.concepts:
                cid = id_by_key[c.key]
                unknown = [k for k in c.prereq_keys if k not in id_by_key]
                if unknown:
                    raise HTTPException(400, f"'{c.name}' has prerequisites not in the list: {unknown}")
                repo.set_concept_links(
                    conn,
                    cid,
                    prereq_ids=[id_by_key[k] for k in c.prereq_keys],
                    external_prereqs=c.external_prereqs,
                    page_ids=c.page_ids,
                )
            _reject_cycles(conn, list(id_by_key.values()))
            kept = set(id_by_key.values())
            for key, c in existing.items():
                if c["id"] not in kept and not c["archived"]:
                    conn.execute("UPDATE concepts SET archived = 1 WHERE id = ?", (c["id"],))
        return get_concepts(course_id)
    finally:
        conn.close()


def _reject_cycles(conn, ids: list[int]) -> None:
    graph = {i: [r[0] for r in conn.execute("SELECT prereq_id FROM prerequisites WHERE concept_id = ?", (i,))] for i in ids}
    state: dict[int, int] = {}

    def visit(n: int) -> None:
        state[n] = 1
        for m in graph.get(n, []):
            if state.get(m) == 1:
                raise HTTPException(400, "Prerequisites form a cycle")
            if state.get(m) is None:
                visit(m)
        state[n] = 2

    for i in ids:
        if state.get(i) is None:
            visit(i)


# ---------- pages ----------

@router.get("/pages/{page_id}")
def get_page(page_id: int):
    conn = get_deps().db()
    try:
        pages = repo.get_pages(conn, [page_id])
        if not pages:
            raise HTTPException(404, "Page not found")
        p = pages[0]
        return {
            "id": p["id"],
            "label": p["label"],
            "page_no": p["page_no"],
            "text": p["text"],
            "figure_description": p["figure_description"],
            "image_url": f"/api/pages/{p['id']}/image",
        }
    finally:
        conn.close()


@router.get("/pages/{page_id}/image")
def get_page_image(page_id: int):
    conn = get_deps().db()
    try:
        row = conn.execute("SELECT image_path FROM pages WHERE id = ?", (page_id,)).fetchone()
    finally:
        conn.close()
    if row is None:
        raise HTTPException(404, "Page not found")
    return FileResponse(row[0], media_type="image/png")


@router.get("/courses/{course_id}/pages/lookup")
def lookup_page(course_id: int, short_name: str, page_no: int):
    """Resolve a citation like [w03-01 p.10] to a page id."""
    conn = get_deps().db()
    try:
        row = conn.execute(
            "SELECT p.id FROM pages p JOIN documents d ON d.id = p.document_id"
            " WHERE d.course_id = ? AND d.short_name = ? AND p.page_no = ?",
            (course_id, short_name, page_no),
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        raise HTTPException(404, "Page not found")
    return get_page(row[0])


# ---------- open topics ----------

class TopicIn(BaseModel):
    request: str = Field(min_length=3)


@router.post("/topics")
def create_topic(body: TopicIn):
    deps = get_deps()
    course_id = create_open_topic(deps, body.request.strip())
    conn = deps.db()
    try:
        return repo.get_course(conn, course_id)
    finally:
        conn.close()
