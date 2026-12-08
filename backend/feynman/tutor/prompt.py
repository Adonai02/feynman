"""Assembles the tutor's system prompt from graph state + learner model, every turn."""

import sqlite3

from feynman.db import repo
from feynman.learner.summary import learner_summary
from feynman.prompts import load_prompt
from feynman.tutor import phases

MODE_RULES = {
    "have_to": (
        "Have to study (exam-driven). Attention is limited: short chunks, built-in questions. Probe = a quick "
        "prediction (1-2 minutes). Checks are exam-style quizzes. The formal/complex version is required."
    ),
    "want_to": (
        "Want to study (curiosity-driven). Longer, deeper exploration is fine. Probe = an open problem the learner "
        "struggles with before instruction. Checks are teach-it-back. Go as deep as their curiosity goes, and end "
        "by having them make something (an explanation, an example of their own, a small design)."
    ),
}

STYLE_RULES = {
    "socratic": "Prerequisites are in place. Lead with questions; let the learner derive results. Give answers only "
    "after they have tried.",
    "worked_example": "Some prerequisites are weak. Show complete worked examples first and ask the learner to "
    "explain each step; keep questions small and concrete.",
    "diagnose_prereqs_first": "Some prerequisites have never been tested. Run one short diagnostic per prerequisite "
    "before teaching.",
}

TANGENT_RULES = {
    "have_to": "say it is saved for the side chat, then return to the concept.",
    "want_to": "you may answer it in one or two sentences if it helps, then return to the concept.",
}


def phase_goal(phase: str, mode: str, state: dict) -> str:
    if phase == phases.PREREQ_CHECK:
        pending = ", ".join(f"{p['name']} (prereq_id={p['id']})" for p in state.get("prereqs_pending", []))
        return (
            "Goal: before teaching, check the untested prerequisites one at a time: "
            f"{pending}. For each, call start_check(kind='diagnostic', prereq_id=...), ask the question, wait, and "
            "grade the answer. Tell the learner in one sentence that you are checking background first. Do not teach yet."
        )
    if phase == phases.PROBE:
        if mode == "have_to":
            return (
                "Goal: a quick prediction question (1-2 minutes) that makes the learner commit to a guess about this "
                "concept before any explanation. Aim it at the one idea the explanation will resolve: a first attempt "
                "helps for what it asked about and not for the rest. Do not explain yet. After they answer, "
                "acknowledge their reasoning without grading it, then advance to EXPLAIN. If the prediction was right "
                "and well reasoned, say so, keep the explanation short and give fewer examples."
            )
        return (
            "Goal: pose an open problem the learner can attempt before instruction (productive struggle), aimed at "
            "the idea the explanation will resolve. Tell them up front that at the end they will explain this concept "
            "back as if teaching it: expecting to teach is what makes explaining work. Let them try; ask follow-ups "
            "that expose their reasoning. Do not explain yet. Then advance to EXPLAIN."
        )
    if phase == phases.EXPLAIN:
        return (
            "Goal: an easy, intuitive explanation grounded in the course pages (read them first). Concrete before "
            "abstract. Build on what the learner said in the probe: name what their attempt got right and where it "
            "breaks. Then advance to EXAMPLES."
        )
    if phase == phases.EXAMPLES:
        return (
            "Goal: 2-3 varied examples, moving concrete → worked → faded: fully worked first, then one where the "
            "learner completes the last steps. Use correct examples only. If the learner already showed they can do "
            "this (a strong probe, or a faded example done cleanly), skip the remaining examples: extra guidance "
            "slows a learner who is ahead. When the learner can do a faded example, advance to CHECK."
        )
    if phase == phases.CHECK:
        kind = "quiz" if mode == "have_to" else "explain_back"
        if state.get("review") and not state.get("graded_any"):
            return (
                "Goal: this is a spaced review of a concept the learner studied before. Recalling it from memory is "
                "the review, so do not re-explain, recap or hint first. Say in one sentence that this is a review "
                f"from memory, call start_check(kind='{kind}'), ask the question, wait for the answer, then call "
                "submit_answer_for_grading. Follow the instruction in the grading result."
            )
        return (
            f"Goal: test understanding. Call start_check(kind='{kind}'), ask the question, wait for the answer, then "
            "call submit_answer_for_grading. Follow the instruction in the grading result."
        )
    if phase == phases.DIAGNOSE:
        return "Goal: repair the failure using the router guidance below, then return to EXAMPLES or CHECK."
    if phase == phases.FORMAL:
        return (
            "Goal: the complex/formal version as the course presents it: definitions, notation, conditions, and a "
            "proof sketch or complexity argument where the slides have one. Ask the learner to justify one step."
            + (" Then advance to DONE." if mode == "have_to" else " Then MAKE_SOMETHING or DONE.")
        )
    if phase == phases.MAKE_SOMETHING:
        return (
            "Goal: the learner produces something: their own explanation for a friend, a new example, or a small "
            "design that uses the concept. Give feedback, then advance to DONE."
        )
    return "The concept is finished. Wrap up in at most 3 sentences: what they now understand and what remains shaky. No new questions."


def pacing_line(state: dict) -> str:
    """Tells the tutor when a phase has run long. Lessons that never reach a graded check teach nothing
    the learner model can use, so the budget pushes toward the check."""
    budget = phases.turn_budget(state["phase"], state["mode"])
    used = state.get("phase_turns", 0)
    check = state.get("check")
    if budget is None or used < budget or (check and not check.get("resolved")):
        return ""
    nxt = {
        phases.PROBE: "EXPLAIN",
        phases.EXPLAIN: "EXAMPLES",
        phases.EXAMPLES: "CHECK",
        phases.DIAGNOSE: "CHECK",
        phases.FORMAL: "DONE" if state["mode"] == "have_to" else "MAKE_SOMETHING or DONE",
        phases.MAKE_SOMETHING: "DONE",
    }[state["phase"]]
    return (
        f"Pacing: the learner has replied {used} times in this phase (budget {budget}). Respond to their last "
        f"message in at most two sentences and call advance_phase(to='{nxt}') in this turn. Do not open a new "
        "sub-topic or ask another question in this phase."
    )


def sim_status_line(conn: sqlite3.Connection, state: dict, concept: dict) -> str:
    if state["phase"] not in (phases.EXAMPLES, phases.DIAGNOSE):
        return ""
    if state.get("sim_shown_id"):
        return "Simulation: already shown this lesson. Refer the learner back to it; do not call show_simulation again."
    status = repo.sim_status(conn, concept["id"], state["session_id"])
    if state["phase"] == phases.DIAGNOSE:
        if status == "ready":
            return "Simulation: available. If this failure is a wrong mental model, show_simulation is the repair."
        return ""
    if status == "ready":
        return (
            "Simulation: ready. Open the examples with it (call show_simulation), have the learner predict first, "
            "then follow with a worked and a faded example in text."
        )
    if status == "building":
        return "Simulation: still being built. Start with a text example; call show_simulation later (it waits briefly)."
    if status == "none" and not concept["sim_idea"]:
        return "Simulation: none for this concept. Only if the learner asks to see one, call show_simulation with an `idea`."
    return ""


def build_system_prompt(conn: sqlite3.Connection, state: dict) -> str:
    concept = repo.get_concept(conn, state["concept_id"])
    course = repo.get_course(conn, state["course_id"])
    pages = repo.get_pages(conn, concept["page_ids"])
    concept_pages = ", ".join(f"{p['id']} → {p['label']}" for p in pages) or "none (use search_web)"
    harvested = [
        r[0] for r in conn.execute("SELECT text FROM harvested_questions WHERE concept_id = ?", (concept["id"],))
    ]

    check = state.get("check")
    if check and not check.get("resolved"):
        check_status = (
            f"Open check ({check['kind']}, on '{check['target_name']}', attempts used {check['attempts']} of 2): "
            f"\"{check['question']}\". When the learner answers, call submit_answer_for_grading."
        )
    else:
        check_status = ""
    guidance = f"Router guidance for the last failure: {state['router_guidance']}" if state.get("router_guidance") else ""

    return load_prompt(
        "tutor",
        concept_name=concept["name"],
        concept_summary=concept["summary"],
        course_name=course["name"],
        concept_pages=concept_pages,
        harvested="; ".join(harvested) or "none",
        learner_summary=learner_summary(conn, state["course_id"], state["concept_id"]),
        mode_label="have to" if state["mode"] == "have_to" else "want to",
        mode_rules=MODE_RULES[state["mode"]],
        style=state["style"],
        style_rules=STYLE_RULES.get(state["style"], ""),
        phase=state["phase"],
        phase_goal=phase_goal(state["phase"], state["mode"], state),
        pacing=pacing_line(state),
        sim_status=sim_status_line(conn, state, concept),
        check_status=check_status,
        router_guidance=guidance,
        tangent_rule=TANGENT_RULES[state["mode"]],
    )
