import json
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator

from feynman.api.sse import sse_response
from feynman.db import repo
from feynman.db.conn import transaction
from feynman.deps import get_deps
from feynman.learner.mastery import MASTERY_PASSES, MasteryError, apply_override
from feynman.session.outer import SessionError, SessionRunner
from feynman.session.planner import propose_plan
from feynman.sidechat.chat import side_chat

router = APIRouter(prefix="/api")

_runner: SessionRunner | None = None


def runner() -> SessionRunner:
    global _runner
    deps = get_deps()
    if _runner is None or _runner.deps is not deps:
        _runner = SessionRunner(deps)
    return _runner


class PlanIn(BaseModel):
    minutes: int | None = Field(default=None, ge=5, le=240)
    practice: bool = False  # a practice exam: everything studied so far, from memory


class StartIn(BaseModel):
    concept_ids: list[int] = Field(min_length=1)
    mode: str


class SideChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    thread: int | None = Field(default=None, ge=1)


class MessageIn(BaseModel):
    text: str = Field(default="", max_length=20000)
    sim_events: list[dict] | None = Field(default=None, max_length=50)
    # How sure the learner is of a graded answer, given before they see the grade.
    confidence: Literal["low", "medium", "high"] | None = None

    @model_validator(mode="after")
    def _something_to_send(self):
        if not self.text.strip() and not self.sim_events:
            raise ValueError("Send some text or simulation events.")
        if self.sim_events and len(json.dumps(self.sim_events)) > 20000:
            raise ValueError("Simulation events are too large.")
        return self


class OverrideIn(BaseModel):
    passed: bool
    reason: str = Field(min_length=1)


class TangentPatch(BaseModel):
    status: str


@router.post("/courses/{course_id}/sessions")
def plan_session(course_id: int, body: PlanIn):
    deps = get_deps()
    conn = deps.db()
    try:
        if repo.get_course(conn, course_id) is None:
            raise HTTPException(404, "Course not found")
        proposal = propose_plan(conn, deps.settings, course_id, body.minutes, practice=body.practice)
    finally:
        conn.close()
    session_id = runner().create(course_id, proposal)
    return {"session_id": session_id, "proposal": proposal}


@router.post("/sessions/{session_id}/start")
def start_session(session_id: int, body: StartIn):
    return sse_response(runner().start(session_id, body.concept_ids, body.mode))


@router.post("/sessions/{session_id}/messages")
def send_message(session_id: int, body: MessageIn):
    return sse_response(runner().send(session_id, body.text, body.sim_events, body.confidence))


@router.post("/sessions/{session_id}/retry")
def retry(session_id: int):
    return sse_response(runner().retry(session_id))


@router.post("/sessions/{session_id}/end")
def end_session(session_id: int):
    return runner().end(session_id)


@router.post("/sessions/{session_id}/sidechat")
def sidechat(session_id: int, body: SideChatIn):
    # Side chats could hand over the answer, so they pause while a graded check is open (§5.3).
    tutor = runner().tutor_state(session_id)
    if tutor and tutor["open_check"]:
        raise HTTPException(409, "Side chat is paused while a check is open.")
    return sse_response(side_chat(get_deps(), session_id, body.text, body.thread))


@router.get("/sessions/{session_id}")
def get_session(session_id: int):
    conn = get_deps().db()
    try:
        session = repo.get_session(conn, session_id)
        if session is None:
            raise HTTPException(404, "Session not found")
        session["events"] = repo.list_events(conn, session_id)
    finally:
        conn.close()
    session["tutor"] = runner().tutor_state(session_id)
    return session


@router.get("/sessions/{session_id}/usage")
def session_usage(session_id: int):
    conn = get_deps().db()
    try:
        return repo.usage_summary(conn, session_id)
    finally:
        conn.close()


@router.get("/courses/{course_id}/sessions")
def list_sessions(course_id: int):
    conn = get_deps().db()
    try:
        rows = conn.execute(
            "SELECT s.id, s.mode, s.chosen_plan_json, s.current_index, s.started_at, s.ended_at, s.created_at,"
            " (SELECT MAX(e.created_at) FROM session_events e WHERE e.session_id = s.id) AS last_event_at,"
            " (SELECT SUM(l.cost_usd) FROM llm_calls l WHERE l.session_id = s.id) AS cost_usd,"
            " (SELECT COUNT(*) FROM checks ch WHERE ch.session_id = s.id AND ch.final = 1 AND ch.kind != 'diagnostic')"
            "   AS checks,"
            " (SELECT COUNT(*) FROM checks ch WHERE ch.session_id = s.id AND ch.final = 1 AND ch.kind != 'diagnostic'"
            "   AND COALESCE(ch.learner_override, ch.passed) = 1) AS checks_passed"
            " FROM sessions s WHERE s.course_id = ? AND s.started_at IS NOT NULL ORDER BY s.id DESC LIMIT 50",
            (course_id,),
        ).fetchall()
        out = []
        for r in rows:
            row = dict(r)
            plan = json.loads(row.pop("chosen_plan_json") or "[]")
            row["concepts"] = [p["name"] for p in plan]
            out.append(row)
        return out
    finally:
        conn.close()


@router.post("/checks/{check_id}/override")
def override(check_id: int, body: OverrideIn):
    conn = get_deps().db()
    try:
        state = apply_override(conn, check_id, body.passed, body.reason)
        return {
            "ok": True,
            "mastery": state["mastery"],
            "spaced_passes": state["spaced_passes"],
            "due_at": state["due_at"],
        }
    except MasteryError as e:
        raise HTTPException(400, str(e)) from e
    finally:
        conn.close()


@router.get("/courses/{course_id}/progress")
def progress(course_id: int):
    conn = get_deps().db()
    try:
        concepts = repo.list_concepts(conn, course_id)
        out = []
        for c in concepts:
            errors = conn.execute(
                "SELECT failure_type, description, created_at FROM errors WHERE concept_id = ? ORDER BY id DESC LIMIT 3",
                (c["id"],),
            ).fetchall()
            last = conn.execute(
                "SELECT id, score, passed, learner_override, uncertain, confidence, created_at FROM checks"
                " WHERE concept_id = ? AND final = 1 ORDER BY id DESC LIMIT 1",
                (c["id"],),
            ).fetchone()
            out.append(
                {
                    "id": c["id"],
                    "name": c["name"],
                    "mastery": c["state"]["mastery"],
                    "spaced_passes": c["state"]["spaced_passes"],
                    "due_at": c["state"]["due_at"],
                    "last_review_at": c["state"]["last_review_at"],
                    "recent_errors": [dict(e) for e in errors],
                    "last_check": dict(last) if last else None,
                }
            )
        router_stats = conn.execute(
            "SELECT r.failure_type, r.response, COUNT(*) AS n, SUM(r.resolved) AS resolved"
            " FROM router_log r JOIN concepts k ON k.id = r.concept_id"
            " WHERE k.course_id = ? AND r.resolved IS NOT NULL GROUP BY r.failure_type, r.response",
            (course_id,),
        ).fetchall()
        return {"concepts": out, "router": [dict(r) for r in router_stats], "passes_needed": MASTERY_PASSES}
    finally:
        conn.close()


@router.get("/courses/{course_id}/tangents")
def list_tangents(course_id: int):
    conn = get_deps().db()
    try:
        rows = conn.execute(
            "SELECT * FROM tangents WHERE course_id = ? AND status = 'logged' ORDER BY id DESC", (course_id,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


@router.patch("/tangents/{tangent_id}")
def patch_tangent(tangent_id: int, body: TangentPatch):
    if body.status not in ("promoted", "dismissed"):
        raise HTTPException(400, "status must be promoted or dismissed")
    conn = get_deps().db()
    try:
        t = conn.execute("SELECT * FROM tangents WHERE id = ?", (tangent_id,)).fetchone()
        if t is None:
            raise HTTPException(404, "Tangent not found")
        with transaction(conn):
            concept_id = None
            if body.status == "promoted":
                concept_id = repo.insert_concept(conn, t["course_id"], t["text"][:120], t["text"], "learner")
            conn.execute(
                "UPDATE tangents SET status = ?, concept_id = ? WHERE id = ?", (body.status, concept_id, tangent_id)
            )
        return {"ok": True, "concept_id": concept_id}
    finally:
        conn.close()


@router.get("/usage")
def usage():
    conn = get_deps().db()
    try:
        return repo.usage_summary(conn)
    finally:
        conn.close()
