"""Tutor phases and the transitions code allows (plan, core rule 6).

The model asks to move with `advance_phase`; this module decides. Invariants:
- A check item must be resolved before leaving CHECK.
- FORMAL needs a passed check in this concept run.
- DONE needs a graded check in this run; in have-to mode a pass also needs FORMAL.
"""

from feynman.learner.policy import DIAGNOSE_PREREQS, WORKED_EXAMPLE

PREREQ_CHECK = "PREREQ_CHECK"
PROBE = "PROBE"
EXPLAIN = "EXPLAIN"
EXAMPLES = "EXAMPLES"
CHECK = "CHECK"
DIAGNOSE = "DIAGNOSE"
FORMAL = "FORMAL"
MAKE_SOMETHING = "MAKE_SOMETHING"
DONE = "DONE"

ALL = (PREREQ_CHECK, PROBE, EXPLAIN, EXAMPLES, CHECK, DIAGNOSE, FORMAL, MAKE_SOMETHING, DONE)

ALLOWED: dict[str, set[str]] = {
    PREREQ_CHECK: {PROBE, EXPLAIN, EXAMPLES},
    PROBE: {EXPLAIN, EXAMPLES, CHECK},
    EXPLAIN: {EXAMPLES},
    EXAMPLES: {CHECK, EXPLAIN},
    CHECK: {DIAGNOSE, FORMAL, MAKE_SOMETHING, DONE},
    DIAGNOSE: {EXAMPLES, EXPLAIN, CHECK, DONE},
    FORMAL: {CHECK, MAKE_SOMETHING, DONE},
    MAKE_SOMETHING: {DONE},
    DONE: set(),
}


def entry_phase(style: str) -> str:
    if style == DIAGNOSE_PREREQS:
        return PREREQ_CHECK
    if style == WORKED_EXAMPLE:
        return EXAMPLES  # weak prerequisites: skip the probe, start with a worked example
    return PROBE


def validate_transition(state: dict, to: str) -> str | None:
    """Returns an error message for the model, or None if the move is allowed."""
    current = state["phase"]
    mode = state["mode"]
    if to not in ALL:
        return f"Unknown phase {to}. Valid phases: {', '.join(ALL)}."
    if to == current:
        return f"Already in {to}."
    if to not in ALLOWED[current]:
        return f"Cannot go from {current} to {to}. Allowed from {current}: {', '.join(sorted(ALLOWED[current])) or 'none'}."

    check = state.get("check")
    if check and not check.get("resolved"):
        return "A check question is still open. Get the learner's answer and call submit_answer_for_grading first."
    if current == PREREQ_CHECK and state.get("prereqs_pending"):
        names = ", ".join(p["name"] for p in state["prereqs_pending"])
        return f"Prerequisites still need a diagnostic question: {names}."
    if current == CHECK:
        if state.get("last_check_passed") is None:
            return "No check has been graded yet. Call start_check, ask the question, then submit_answer_for_grading."
        if state["last_check_passed"] is False and to != DIAGNOSE:
            return "The last check failed. Go to DIAGNOSE and apply the router guidance."
        if state["last_check_passed"] is True and to == DIAGNOSE:
            return "The last check passed; there is nothing to diagnose."
    if to == FORMAL and not state.get("last_check_passed"):
        return "FORMAL needs a passed check in this concept run."
    if to == MAKE_SOMETHING and mode != "want_to":
        return "MAKE_SOMETHING is only used in want-to mode."
    if to == DONE:
        if not state.get("graded_any"):
            return "Cannot finish a concept without at least one graded check."
        if mode == "have_to" and state.get("last_check_passed") and not state.get("formal_done"):
            return "In have-to mode the FORMAL (complex) version is required before finishing."
    return None
