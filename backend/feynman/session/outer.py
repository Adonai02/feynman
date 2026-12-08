"""Outer loop: plan → (learner picks) → tutor per concept → update → schedule.

Every UI event is persisted in session_events (so the Study screen can reload) and
yielded to the caller for streaming.
"""

import json
import threading
from collections import defaultdict
from typing import Iterator

from langgraph.types import Command

from feynman.db import repo
from feynman.db.conn import now_iso
from feynman.deps import Deps
from feynman.learner.policy import promote_external_prereqs, teaching_style
from feynman.sims import jobs
from feynman.tutor import phases
from feynman.tutor.graph import build_tutor_graph, get_checkpointer, system_note
from feynman.tutor.state import initial_state


class SessionError(RuntimeError):
    pass


def is_review(conn, concept: dict) -> bool:
    """A concept the learner has already shown they know, or was taught and failed, is reviewed by
    retrieval first (FEYNMAN_DESIGN.md §13.1). One that only failed a background diagnostic was never
    taught, so it still gets the full lesson."""
    mastery = concept["state"]["mastery"]
    if mastery in ("passed_once", "mastered"):
        return True
    if mastery != "learning":
        return False
    taught = conn.execute(
        "SELECT 1 FROM checks WHERE concept_id = ? AND kind != 'diagnostic' AND final = 1 LIMIT 1", (concept["id"],)
    ).fetchone()
    return taught is not None


_session_locks: dict[int, threading.Lock] = defaultdict(threading.Lock)


class SessionRunner:
    def __init__(self, deps: Deps):
        self.deps = deps
        self.graph = build_tutor_graph(deps, get_checkpointer(deps))

    # ---------- public API ----------

    def create(self, course_id: int, proposal: dict) -> int:
        conn = self.deps.db()
        try:
            cur = conn.execute(
                "INSERT INTO sessions (course_id, mode, proposed_plan_json, created_at) VALUES (?, ?, ?, ?)",
                (course_id, proposal["mode"], json.dumps(proposal), now_iso()),
            )
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()

    def start(self, session_id: int, concept_ids: list[int], mode: str) -> Iterator[dict]:
        if not concept_ids:
            raise SessionError("Pick at least one concept.")
        if mode not in ("have_to", "want_to"):
            raise SessionError("mode must be have_to or want_to")
        with self._locked(session_id):
            conn = self.deps.db()
            try:
                session = repo.get_session(conn, session_id)
                if session is None:
                    raise SessionError("Session not found.")
                if session["started_at"]:
                    raise SessionError("Session already started.")
                names = {c["id"]: c["name"] for c in repo.list_concepts(conn, session["course_id"])}
                unknown = [c for c in concept_ids if c not in names]
                if unknown:
                    raise SessionError(f"Concepts not in this course: {unknown}")
                chosen = [{"concept_id": c, "name": names[c]} for c in concept_ids]
                conn.execute(
                    "UPDATE sessions SET chosen_plan_json = ?, mode = ?, started_at = ?, current_index = 0 WHERE id = ?",
                    (json.dumps(chosen), mode, now_iso(), session_id),
                )
                # Starting a new session means the learner moved on: close the ones left open.
                for old in repo.close_open_sessions(conn, session["course_id"], session_id):
                    repo.add_event(conn, old, "main", "session_done", {"reason": f"superseded by session {session_id}"})
                conn.commit()
            finally:
                conn.close()
            yield from self._start_concept(session_id, 0)

    def send(
        self, session_id: int, text: str, sim_events: list[dict] | None = None, confidence: str | None = None
    ) -> Iterator[dict]:
        text = text.strip()
        if not text and not sim_events:
            raise SessionError("Empty message.")
        with self._locked(session_id):
            session, concept_id = self._active(session_id)
            config = self._config(session_id, concept_id)
            snap = self.graph.get_state(config)
            if not snap.interrupts:
                raise SessionError("The tutor is not waiting for a reply (retry the last turn if it failed).")
            if sim_events:
                yield self._event(session_id, {"type": "sim_report", "count": len(sim_events)})
            if text:
                yield self._event(session_id, {"type": "message", "role": "learner", "text": text})
            yield from self._run(session_id, concept_id, Command(resume={"text": text, "sim_events": sim_events, "confidence": confidence}))

    def retry(self, session_id: int) -> Iterator[dict]:
        """Resume a turn that failed mid-way (e.g. an LLM error)."""
        with self._locked(session_id):
            session, concept_id = self._active(session_id)
            snap = self.graph.get_state(self._config(session_id, concept_id))
            if snap.interrupts or not snap.next:
                raise SessionError("Nothing to retry.")
            yield from self._run(session_id, concept_id, None)

    def end(self, session_id: int) -> dict:
        conn = self.deps.db()
        try:
            conn.execute("UPDATE sessions SET ended_at = COALESCE(ended_at, ?) WHERE id = ?", (now_iso(), session_id))
            conn.commit()
            repo.add_event(conn, session_id, "main", "session_done", {"reason": "ended by learner"})
            return repo.get_session(conn, session_id)
        finally:
            conn.close()

    def tutor_state(self, session_id: int) -> dict | None:
        conn = self.deps.db()
        try:
            session = repo.get_session(conn, session_id)
        finally:
            conn.close()
        if not session or not session["chosen_plan"] or session["current_index"] >= len(session["chosen_plan"]):
            return None
        concept_id = session["chosen_plan"][session["current_index"]]["concept_id"]
        snap = self.graph.get_state(self._config(session_id, concept_id))
        values = snap.values or {}
        check = values.get("check")
        return {
            "concept_id": concept_id,
            "phase": values.get("phase"),
            "style": values.get("style"),
            "awaiting_learner": bool(snap.interrupts),
            "can_retry": bool(snap.next) and not snap.interrupts,
            "open_check": (
                {"kind": check["kind"], "concept": check.get("target_name"), "attempts": check["attempts"]}
                if check and not check.get("resolved")
                else None
            ),
        }

    # ---------- internals ----------

    def _locked(self, session_id: int):
        lock = _session_locks[session_id]
        if not lock.acquire(blocking=False):
            raise SessionError("This session is already processing a message.")

        class _Release:
            def __enter__(self_inner):
                return None

            def __exit__(self_inner, *exc):
                lock.release()
                return False

        return _Release()

    def _active(self, session_id: int) -> tuple[dict, int]:
        conn = self.deps.db()
        try:
            session = repo.get_session(conn, session_id)
        finally:
            conn.close()
        if session is None or not session["started_at"]:
            raise SessionError("Session not started.")
        if session["ended_at"] or session["current_index"] >= len(session["chosen_plan"]):
            raise SessionError("Session has ended.")
        return session, session["chosen_plan"][session["current_index"]]["concept_id"]

    @staticmethod
    def _config(session_id: int, concept_id: int) -> dict:
        return {"configurable": {"thread_id": f"{session_id}:{concept_id}"}}

    def _event(self, session_id: int, event: dict) -> dict:
        conn = self.deps.db()
        try:
            repo.add_event(conn, session_id, "main", event["type"], event)
        finally:
            conn.close()
        return event

    def _start_concept(self, session_id: int, index: int) -> Iterator[dict]:
        conn = self.deps.db()
        try:
            session = repo.get_session(conn, session_id)
            item = session["chosen_plan"][index]
            concept_id = item["concept_id"]
            promote_external_prereqs(conn, concept_id)
            style = teaching_style(conn, concept_id)
            concept = repo.get_concept(conn, concept_id)
            review = is_review(conn, concept)
        finally:
            conn.close()
        if self.deps.settings.sims_enabled and concept["sim_idea"]:
            jobs.ensure_started(self.deps, concept_id, session_id)  # builds while the learner is still in PROBE/EXPLAIN

        phase = phases.entry_phase(style.style, review)
        state = initial_state(
            session_id=session_id,
            course_id=concept["course_id"],
            concept_id=concept_id,
            mode=session["mode"],
            style=style.style,
            phase=phase,
            prereqs_pending=[] if review else style.prereqs_to_diagnose,
            review=review,
        )
        state["messages"] = [system_note("A new concept starts now. Open the lesson according to the current phase.")]
        yield self._event(
            session_id,
            {
                "type": "concept_started",
                "concept_id": concept_id,
                "name": concept["name"],
                "index": index,
                "total": len(session["chosen_plan"]),
                "style": style.style,
                "phase": phase,
                "review": review,
            },
        )
        yield from self._run(session_id, concept_id, state)

    def _run(self, session_id: int, concept_id: int, graph_input) -> Iterator[dict]:
        config = self._config(session_id, concept_id)
        try:
            for event in self.graph.stream(graph_input, config, stream_mode="custom"):
                yield self._event(session_id, event)
        except Exception as e:
            yield self._event(session_id, {"type": "error", "message": f"{type(e).__name__}: {e}", "retryable": True})
            return

        snap = self.graph.get_state(config)
        if snap.next:  # waiting for the learner
            yield {"type": "awaiting_learner", "phase": snap.values.get("phase")}
            return

        # Concept finished.
        conn = self.deps.db()
        try:
            state = repo.get_state(conn, concept_id)
            conn.execute("UPDATE sessions SET current_index = current_index + 1 WHERE id = ?", (session_id,))
            conn.commit()
            session = repo.get_session(conn, session_id)
        finally:
            conn.close()
        yield self._event(
            session_id,
            {"type": "concept_done", "concept_id": concept_id, "mastery": state["mastery"], "due_at": state["due_at"]},
        )
        if session["current_index"] < len(session["chosen_plan"]):
            yield from self._start_concept(session_id, session["current_index"])
        else:
            conn = self.deps.db()
            try:
                conn.execute("UPDATE sessions SET ended_at = ? WHERE id = ?", (now_iso(), session_id))
                conn.commit()
            finally:
                conn.close()
            yield self._event(session_id, {"type": "session_done", "reason": "plan completed"})
