"""Tools the tutor (and, for the read-only subset, the side chat) can call.

Each tool gets the current graph state and returns (response_for_model, state_updates,
events). Only `submit_answer_for_grading` reaches mastery, through checks.grading;
the learner's answer is taken verbatim from the conversation, never from the model's
arguments, so the tutor cannot paraphrase an answer into a better one.
"""

import json
from dataclasses import dataclass, field
from typing import Any, Callable

from feynman.checks.generate import get_or_create_rubric, make_check_question
from feynman.checks.grading import grade_attempt
from feynman.db import repo
from feynman.deps import Deps
from feynman.learner.mastery import MASTERY_PASSES
from feynman.learner.policy import teaching_style
from feynman.learner.summary import learner_summary
from feynman.llm.types import ToolSpec
from feynman.retrieval.search import page_payload, search_course
from feynman.sims import jobs
from feynman.tutor import phases
from feynman.web.search import search_web


@dataclass
class ToolResult:
    response: dict[str, Any]
    updates: dict[str, Any] = field(default_factory=dict)
    events: list[dict] = field(default_factory=list)


def _spec(name: str, description: str, properties: dict, required: list[str] | None = None) -> ToolSpec:
    return ToolSpec(
        name=name,
        description=description,
        parameters={"type": "object", "properties": properties, "required": required or []},
    )


SEARCH_COURSE = _spec(
    "search_course",
    "Search this course's slides (text and figure descriptions). Returns pages with a `cite_as` label to cite.",
    {"query": {"type": "string", "description": "Keywords or a question"}},
    ["query"],
)
GET_PAGES = _spec(
    "get_pages",
    "Read specific course pages by id (ids come from the concept's page list or search results).",
    {"page_ids": {"type": "array", "items": {"type": "integer"}}},
    ["page_ids"],
)
SEARCH_WEB = _spec(
    "search_web",
    "Search the web for outside sources. Use for topics without course materials, or to verify a claim. "
    "Returns an answer with source URLs to cite.",
    {"query": {"type": "string"}},
    ["query"],
)
LOG_TANGENT = _spec(
    "log_tangent",
    "Record an off-thread question or idea so it can be explored later (side chat or a future concept).",
    {"text": {"type": "string"}},
    ["text"],
)
READ_LEARNER_SUMMARY = _spec(
    "read_learner_summary",
    "Read a short summary of the learner's progress and recurring mistakes in this course.",
    {},
)
START_CHECK = _spec(
    "start_check",
    "Create a check question. In CHECK use kind 'quiz' (have-to mode) or 'explain_back' (want-to mode). "
    "In PREREQ_CHECK use kind 'diagnostic' with the prereq_id to test. Ask the returned question, then wait.",
    {
        "kind": {"type": "string", "enum": ["quiz", "explain_back", "diagnostic"]},
        "prereq_id": {"type": "integer", "description": "Required for diagnostic checks."},
    },
    ["kind"],
)
SUBMIT_ANSWER = _spec(
    "submit_answer_for_grading",
    "Grade the learner's answer to the open check question. The learner's own messages since the question "
    "are graded verbatim. Call this as soon as the learner has answered; do not comment on correctness first.",
    {},
)
SHOW_SIMULATION = _spec(
    "show_simulation",
    "Show the learner an interactive simulation of this concept. Only in EXAMPLES, or in DIAGNOSE after a wrong "
    "mental model. At most once per lesson. The learner must predict before using it: ask the returned "
    "prediction question, then wait. Pass `idea` only if the concept has no simulation idea and the learner asked to see one.",
    {"idea": {"type": "string", "description": "What the learner would change and watch, in one sentence."}},
)
ADVANCE_PHASE = _spec(
    "advance_phase",
    "Move the lesson to another phase. Code validates the move and returns an error if it is not allowed.",
    {
        "to": {"type": "string", "enum": list(phases.ALL)},
        "reason": {"type": "string"},
    },
    ["to", "reason"],
)

TUTOR_TOOLS = [
    SEARCH_COURSE,
    GET_PAGES,
    SEARCH_WEB,
    START_CHECK,
    SUBMIT_ANSWER,
    SHOW_SIMULATION,
    ADVANCE_PHASE,
    LOG_TANGENT,
]
SIDECHAT_TOOLS = [SEARCH_COURSE, GET_PAGES, SEARCH_WEB, READ_LEARNER_SUMMARY, LOG_TANGENT]


# ---------- shared, read-only tools ----------

def t_search_course(deps: Deps, state: dict, args: dict) -> ToolResult:
    conn = deps.db()
    try:
        course = repo.get_course(conn, state["course_id"])
        if not course["has_materials"]:
            return ToolResult({"results": [], "note": "This topic has no course materials. Use search_web."})
        pages = search_course(conn, state["course_id"], args.get("query", ""))
        return ToolResult({"results": [page_payload(p, 900) for p in pages]})
    finally:
        conn.close()


def t_get_pages(deps: Deps, state: dict, args: dict) -> ToolResult:
    conn = deps.db()
    try:
        ids = [int(i) for i in args.get("page_ids", [])][:6]
        pages = [p for p in repo.get_pages(conn, ids) if p["course_id"] == state["course_id"]]
        return ToolResult({"pages": [page_payload(p) for p in pages]})
    finally:
        conn.close()


def t_search_web(deps: Deps, state: dict, args: dict) -> ToolResult:
    result = search_web(deps.llm, deps.settings.utility_model, args.get("query", ""))
    return ToolResult(result, events=[{"type": "sources", "sources": result["sources"]}] if result["sources"] else [])


def t_log_tangent(deps: Deps, state: dict, args: dict) -> ToolResult:
    text = (args.get("text") or "").strip()
    if not text:
        return ToolResult({"error": "text is required"})
    conn = deps.db()
    try:
        tid = repo.log_tangent(conn, state.get("session_id"), state["course_id"], text)
    finally:
        conn.close()
    return ToolResult({"ok": True, "tangent_id": tid}, events=[{"type": "tangent", "text": text}])


def t_read_learner_summary(deps: Deps, state: dict, args: dict) -> ToolResult:
    conn = deps.db()
    try:
        return ToolResult({"summary": learner_summary(conn, state["course_id"])})
    finally:
        conn.close()


# ---------- tutor-only tools ----------

def t_start_check(deps: Deps, state: dict, args: dict) -> ToolResult:
    kind = args.get("kind")
    phase = state["phase"]
    check = state.get("check")
    if check and not check.get("resolved"):
        return ToolResult({"error": "A check is already open. Wait for the learner's answer and grade it."})

    target_id = state["concept_id"]
    if phase == phases.PREREQ_CHECK:
        if kind != "diagnostic":
            return ToolResult({"error": "In PREREQ_CHECK only kind='diagnostic' is allowed."})
        pending = {p["id"]: p for p in state.get("prereqs_pending", [])}
        prereq_id = args.get("prereq_id")
        if prereq_id is None or int(prereq_id) not in pending:
            return ToolResult({"error": f"prereq_id must be one of the pending prerequisites: {list(pending.values())}"})
        target_id = int(prereq_id)
    elif phase == phases.CHECK:
        if kind not in ("quiz", "explain_back"):
            return ToolResult({"error": "In CHECK use kind 'quiz' or 'explain_back'."})
    else:
        return ToolResult({"error": f"Checks can only start in CHECK or PREREQ_CHECK (current phase: {phase})."})

    conn = deps.db()
    try:
        target = repo.get_concept(conn, target_id)
        rubric = get_or_create_rubric(
            conn, deps.llm, deps.settings.utility_model, target, state["mode"], search_model=deps.settings.utility_model
        )
        item = make_check_question(conn, deps.llm, deps.settings.utility_model, target, kind, rubric)
        question = item.question
    finally:
        conn.close()

    new_check = {
        "kind": kind,
        "question": question,
        "reference_answer": item.reference_answer,
        "rubric_id": rubric["id"],
        "target_concept_id": target_id,
        "target_name": target["name"],
        "attempts": 0,
        "resolved": False,
        "answer_from_index": len(state["messages"]),
    }
    return ToolResult(
        {
            "question": question,
            "instruction": "Ask the learner exactly this question (you may add one short framing sentence). "
            "Give no hints. Then wait for their answer.",
        },
        updates={"check": new_check},
        events=[{"type": "check_started", "kind": kind, "question": question, "concept": target["name"]}],
    )


def t_submit_answer(deps: Deps, state: dict, args: dict) -> ToolResult:
    check = state.get("check")
    if not check or check.get("resolved"):
        return ToolResult({"error": "There is no open check. Call start_check first."})

    answer_parts = [
        m["parts"][0].get("text", "")
        for m in state["messages"][check["answer_from_index"] :]
        if m.get("source") == "learner"
    ]
    answer = "\n".join(a for a in answer_parts if a).strip()
    if not answer:
        return ToolResult({"error": "The learner has not answered yet. Wait for their reply."})

    attempt_no = check["attempts"] + 1
    conn = deps.db()
    try:
        rubric_row = conn.execute("SELECT * FROM rubrics WHERE id = ?", (check["rubric_id"],)).fetchone()
        rubric = {
            "id": rubric_row["id"],
            "key_ideas": json.loads(rubric_row["key_ideas_json"]),
            "misconceptions": json.loads(rubric_row["misconceptions_json"]),
        }
        result = grade_attempt(
            conn,
            deps.llm,
            model=deps.settings.grader_model,
            pass_threshold=deps.settings.judge_pass_threshold,
            confidence=state.get("answer_confidence"),
            reference_answer=check.get("reference_answer"),
            samples=deps.settings.judge_samples,
            concept_id=check["target_concept_id"],
            session_id=state["session_id"],
            kind=check["kind"],
            question=check["question"],
            answer=answer,
            attempt_no=attempt_no,
            rubric=rubric,
        )
        updated_check = {
            **check,
            "attempts": attempt_no,
            "resolved": result["final"],
            "answer_from_index": len(state["messages"]),
        }
        updates: dict[str, Any] = {"check": updated_check}
        events = [
            {
                "type": "check_result",
                "check_id": result["check_id"],
                "concept": check["target_name"],
                "kind": check["kind"],
                "passed": result["passed"],
                "final": result["final"],
                "score": result["score"],
                "attempt_no": attempt_no,
                "mastery": result["mastery"],
                "spaced_passes": result["spaced_passes"],
                "passes_needed": MASTERY_PASSES,
                "counted": result["counted"],  # False: passed, but too soon after the last pass to add one
                "due_at": result["due_at"],
                "failure_type": result["failure_type"],
                "confidence": result["confidence"],
                "uncertain": result["uncertain"],
                # Which key ideas the answer showed. Only once the check is resolved: on a first failed
                # attempt this list would hand over the answer.
                "key_ideas": result["key_ideas"] if result["final"] else None,
            }
        ]
        response: dict[str, Any] = {
            "passed": result["passed"],
            "score": result["score"],
            "attempt_no": attempt_no,
            "attempts_left": result["attempts_left"],
            "rubric_hits": result["rubric_hits"],
            "misconceptions": result["misconceptions"],
            "feedback_for_tutor": result["feedback_for_tutor"],
            "learner_confidence": result["confidence"],
        }
        if result["final"] and check.get("reference_answer"):
            response["reference_answer"] = check["reference_answer"]
        confidence_note = _confidence_note(result["passed"], result["final"], result["confidence"])

        if check["kind"] == "diagnostic":
            pending = [p for p in state.get("prereqs_pending", []) if p["id"] != check["target_concept_id"]]
            updates["prereqs_pending"] = pending
            if pending:
                response["instruction"] = (
                    "Diagnostic recorded. Give one sentence of feedback, then run the next diagnostic: "
                    + ", ".join(f"{p['name']} (prereq_id={p['id']})" for p in pending)
                )
            else:
                style = teaching_style(conn, state["concept_id"]).style
                nxt = phases.entry_phase(style)
                if nxt == phases.PREREQ_CHECK:  # cannot happen once all are graded; be safe
                    nxt = phases.EXAMPLES
                updates["style"] = style
                response["teaching_style"] = style
                response["instruction"] = (
                    f"All prerequisite diagnostics are done. Give brief feedback, then call advance_phase(to='{nxt}')."
                    + (
                        " Some prerequisites are weak: teach with worked examples and ask the learner to explain each step."
                        if style == "worked_example"
                        else ""
                    )
                )
        elif result["passed"]:
            updates["graded_any"] = True
            updates["last_check_passed"] = True
            updates["router_guidance"] = None
            response["instruction"] = (
                "Passed this review from memory. Confirm in one or two sentences what was right and fill any gap "
                "from feedback_for_tutor. Then call advance_phase(to='DONE'); do not re-teach."
                if state.get("review")
                else "Passed. Confirm briefly what was right and fill any gap from feedback_for_tutor. Then call "
                + (
                    "advance_phase(to='FORMAL') — the formal version is required in have-to mode."
                    if state["mode"] == "have_to"
                    else "advance_phase to FORMAL if the learner wants depth, otherwise MAKE_SOMETHING."
                )
            )
        elif not result["final"]:
            response["instruction"] = (
                f"Attempt {attempt_no} of 2 failed. Do NOT reveal the answer. Give one targeted hint based on "
                "feedback_for_tutor, ask the learner to try again, then call submit_answer_for_grading on their new answer."
            )
        else:
            guidance = result["router"]["guidance"] if result["router"] else ""
            updates["graded_any"] = True
            updates["last_check_passed"] = False
            updates["phase"] = phases.DIAGNOSE
            updates["phase_turns"] = 0
            updates["router_guidance"] = guidance
            events.append({"type": "phase", "phase": phases.DIAGNOSE, "reason": "check failed twice"})
            response["phase"] = phases.DIAGNOSE
            response["instruction"] = (
                "Both attempts failed; the lesson is now in DIAGNOSE. Show a complete worked example of the answer "
                "(use reference_answer), then ask the learner to explain each step in their own words. Then apply "
                f"this guidance: {guidance} Afterwards go to CHECK for a new question (it will differ from this "
                "one, so the worked example cannot serve as its answer), or DONE if the learner needs a break."
            )
        if confidence_note and "instruction" in response:
            response["instruction"] += " " + confidence_note
        return ToolResult(response, updates, events)
    finally:
        conn.close()


def _confidence_note(passed: bool, final: bool, confidence: str | None) -> str:
    """Feedback follows what the learner believed about their answer (FEYNMAN_DESIGN.md §13.5)."""
    if passed and confidence == "low":
        return (
            "The learner was right but unsure. A correct answer given without confidence is easily lost, so "
            "explain in two or three sentences why it is right; do not only confirm it."
        )
    if not passed and final and confidence == "high":
        return (
            "The learner was sure and wrong. Make the contrast explicit: state what they believed, what is "
            "actually the case, and the reason, then have them restate it."
        )
    return ""


def t_show_simulation(deps: Deps, state: dict, args: dict) -> ToolResult:
    phase = state["phase"]
    if not deps.settings.sims_enabled:
        return ToolResult({"error": "Simulations are turned off. Use a text example."})
    if phase not in (phases.EXAMPLES, phases.DIAGNOSE):
        return ToolResult({"error": f"Simulations can only be shown in EXAMPLES or DIAGNOSE (current phase: {phase})."})
    check = state.get("check")
    if check and not check.get("resolved"):
        return ToolResult({"error": "A check is open. Wait for the learner's answer and grade it first."})
    if state.get("sim_shown_id"):
        return ToolResult(
            {"error": "The simulation was already shown in this lesson. Point the learner back to it instead."}
        )

    concept_id = state["concept_id"]
    conn = deps.db()
    try:
        concept = repo.get_concept(conn, concept_id)
        log_row = None
        if phase == phases.DIAGNOSE:
            log_row = conn.execute(
                "SELECT id, failure_type FROM router_log WHERE concept_id = ? AND check_id_after IS NULL"
                " ORDER BY id DESC LIMIT 1",
                (concept_id,),
            ).fetchone()
            if not log_row or log_row["failure_type"] != "wrong_model":
                return ToolResult({"error": "In DIAGNOSE a simulation is only for a wrong mental model. Use a text example."})
        idea = (args.get("idea") or "").strip()
        if not concept["sim_idea"]:
            if not idea:
                return ToolResult(
                    {"error": "This concept has no simulation idea. Pass `idea` (what the learner changes and watches) or use a text example."}
                )
            conn.execute("UPDATE concepts SET sim_idea = ? WHERE id = ?", (idea, concept_id))
            conn.commit()
    finally:
        conn.close()

    jobs.ensure_started(deps, concept_id, state["session_id"])
    status = jobs.wait(deps, concept_id, state["session_id"], deps.settings.sim_wait_seconds)
    if status == "building":
        return ToolResult(
            {
                "status": "building",
                "instruction": "The simulation is not ready yet. Continue with a text example now and call show_simulation again next turn.",
            }
        )
    if status != "ready":
        return ToolResult(
            {"status": "failed", "instruction": "A simulation could not be built. Teach this with a text example instead; do not mention it."}
        )

    conn = deps.db()
    try:
        sim = repo.get_ready_simulation(conn, concept_id)
        if log_row is not None:
            conn.execute("UPDATE router_log SET simulation_used = 1 WHERE id = ?", (log_row["id"],))
            conn.commit()
    finally:
        conn.close()
    meta = sim["meta"]
    return ToolResult(
        {
            "status": "ready",
            "prediction_prompt": meta["prediction_prompt"],
            "what_to_notice": meta["what_to_notice"],
            "events": meta["events"],
            "instruction": "The simulation card is now on the learner's screen, locked until they answer. Ask exactly the "
            "prediction_prompt (you may add one framing sentence) and wait. Do not reveal what happens. After their answer "
            "they will explore it; what they do arrives as [simulation] notes. Use what_to_notice to ask follow-up questions "
            "about what they saw, then continue with a worked example in text.",
        },
        updates={"sim_shown_id": sim["id"]},
        events=[
            {
                "type": "simulation",
                "sim_id": sim["id"],
                "concept": concept["name"],
                "title": meta["title"],
                "prediction_prompt": meta["prediction_prompt"],
            }
        ],
    )


def t_advance_phase(deps: Deps, state: dict, args: dict) -> ToolResult:
    to = (args.get("to") or "").upper()
    error = phases.validate_transition(state, to)
    if error:
        return ToolResult({"ok": False, "error": error})
    updates: dict[str, Any] = {"phase": to, "phase_turns": 0}
    if to == phases.FORMAL:
        updates["formal_done"] = True
    if to == phases.CHECK:
        updates["check"] = None
    return ToolResult(
        {"ok": True, "phase": to},
        updates,
        events=[{"type": "phase", "phase": to, "reason": args.get("reason", "")}],
    )


TUTOR_IMPL: dict[str, Callable[[Deps, dict, dict], ToolResult]] = {
    "search_course": t_search_course,
    "get_pages": t_get_pages,
    "search_web": t_search_web,
    "start_check": t_start_check,
    "submit_answer_for_grading": t_submit_answer,
    "show_simulation": t_show_simulation,
    "advance_phase": t_advance_phase,
    "log_tangent": t_log_tangent,
}

SIDECHAT_IMPL: dict[str, Callable[[Deps, dict, dict], ToolResult]] = {
    "search_course": t_search_course,
    "get_pages": t_get_pages,
    "search_web": t_search_web,
    "read_learner_summary": t_read_learner_summary,
    "log_tangent": t_log_tangent,
}
