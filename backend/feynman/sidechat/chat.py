"""Side chats: quick questions that don't derail the main study thread.

Reads course pages, the web, and the learner summary. Has no grading or phase tools,
so it cannot change mastery or advance the lesson (FEYNMAN_DESIGN.md §7).
"""

import json
from typing import Iterator

from feynman.db import repo
from feynman.db.conn import now_iso
from feynman.deps import Deps
from feynman.llm.types import FunctionResponse, Message, Part
from feynman.tutor.tools import SIDECHAT_IMPL, SIDECHAT_TOOLS

SYSTEM = """You answer quick side questions for a learner who is in the middle of a study session on "{concept}" ({course}).
Be brief (under 150 words), accurate, and cite course pages like [w03-01 p.4] (use search_course) or URLs (search_web).
Mark unsourced statements "(uncited)". If the question deserves its own study later, call log_tangent.
Do not quiz the learner and do not try to teach the main concept in depth; the main thread does that.
Use LaTeX with $...$ inline and $$...$$ for display."""

MAX_ROUNDS = 5


def side_chat(deps: Deps, session_id: int, text: str) -> Iterator[dict]:
    conn = deps.db()
    try:
        session = repo.get_session(conn, session_id)
        if session is None:
            raise ValueError("Session not found")
        course = repo.get_course(conn, session["course_id"])
        concept_name = "this course"
        plan = session.get("chosen_plan") or []
        if plan and session["current_index"] < len(plan):
            concept_name = plan[session["current_index"]]["name"]
        history = [
            Message.model_validate(json.loads(r[0]))
            for r in conn.execute(
                "SELECT message_json FROM sidechat_messages WHERE session_id = ? ORDER BY id", (session_id,)
            )
        ]
    finally:
        conn.close()

    state = {"course_id": session["course_id"], "session_id": session_id}
    new_messages = [Message.user(text)]
    learner_event = {"type": "message", "role": "learner", "text": text}
    _persist_event(deps, session_id, learner_event)
    yield learner_event

    system = SYSTEM.format(concept=concept_name, course=course["name"])
    for _ in range(MAX_ROUNDS):
        resp = deps.llm.generate(
            purpose="sidechat",
            model=deps.settings.cheap_model,
            system=system,
            messages=history + new_messages,
            tools=SIDECHAT_TOOLS,
        )
        new_messages.append(resp.message)
        if resp.text.strip():
            ev = {"type": "message", "role": "assistant", "text": resp.text.strip()}
            _persist_event(deps, session_id, ev)
            yield ev
        if not resp.function_calls:
            break
        parts = []
        for call in resp.function_calls:
            impl = SIDECHAT_IMPL.get(call.name)
            if impl is None:
                result = {"error": f"Unknown tool {call.name}"}
            else:
                try:
                    out = impl(deps, state, call.args)
                    result = out.response
                    for ev in out.events:
                        _persist_event(deps, session_id, ev)
                        yield ev
                except Exception as e:
                    result = {"error": f"{type(e).__name__}: {e}"}
            parts.append(Part(function_response=FunctionResponse(id=call.id, name=call.name, response=result)))
        new_messages.append(Message(role="user", parts=parts))

    conn = deps.db()
    try:
        conn.executemany(
            "INSERT INTO sidechat_messages (session_id, message_json, created_at) VALUES (?, ?, ?)",
            [(session_id, m.model_dump_json(), now_iso()) for m in new_messages],
        )
        conn.commit()
    finally:
        conn.close()


def _persist_event(deps: Deps, session_id: int, event: dict) -> None:
    conn = deps.db()
    try:
        repo.add_event(conn, session_id, "side", event["type"], event)
    finally:
        conn.close()
