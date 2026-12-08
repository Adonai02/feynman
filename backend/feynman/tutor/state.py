from typing import Any, TypedDict


class TutorState(TypedDict, total=False):
    session_id: int
    course_id: int
    concept_id: int
    mode: str  # have_to | want_to
    style: str  # socratic | worked_example | diagnose_prereqs_first
    review: bool  # a spaced review of a concept taught before: opens with a retrieval check, not a lesson
    phase: str
    phase_turns: int  # learner replies in the current phase, compared with the pacing budget
    prereqs_pending: list[dict]  # [{id, name}] still to diagnose
    messages: list[dict]  # serialized feynman.llm.types.Message
    # Open or last check item:
    # {kind, question, rubric_id, target_concept_id, attempts, resolved, answer_from_index}
    check: dict | None
    graded_any: bool
    last_check_passed: bool | None
    formal_done: bool
    router_guidance: str | None
    sim_shown_id: int | None  # simulation shown in this concept run (at most one)
    answer_confidence: str | None  # low | medium | high, sent with the learner's latest reply
    tool_rounds: int
    empty_turns: int


def initial_state(
    *,
    session_id: int,
    course_id: int,
    concept_id: int,
    mode: str,
    style: str,
    phase: str,
    prereqs_pending: list[dict],
    review: bool = False,
) -> dict[str, Any]:
    return {
        "session_id": session_id,
        "course_id": course_id,
        "concept_id": concept_id,
        "mode": mode,
        "style": style,
        "review": review,
        "phase": phase,
        "phase_turns": 0,
        "prereqs_pending": prereqs_pending,
        "messages": [],
        "check": None,
        "graded_any": False,
        "last_check_passed": None,
        "formal_done": False,
        "router_guidance": None,
        "sim_shown_id": None,
        "tool_rounds": 0,
        "empty_turns": 0,
    }
