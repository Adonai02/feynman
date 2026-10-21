"""Diagnose router for v1 (FEYNMAN_DESIGN.md §8.2).

Maps a failure type to the response the tutor should give with the tools v1 has.
The mapping is a design guess; router_log records whether it resolved the failure.
"""

FAILURE_TYPES = ("wrong_model", "procedural_slip", "missed_framing", "forgot_fact", "shaky_claim")

RESPONSES = {
    "wrong_model": (
        "alternative_explanation",
        "The learner's mental model is wrong. Give a different explanation from a new angle, then a fresh concrete "
        "example they have not seen, and ask them to predict its outcome before revealing it. If the Simulation line says one "
        "is available, use show_simulation as that example: predicting and then experimenting exposes a wrong model best.",
    ),
    "procedural_slip": (
        "worked_example_steps",
        "The learner made an error in a step. Show a step-by-step worked example in text; after each step ask the "
        "learner to say why that step is valid. Point to the exact step where their attempt went wrong.",
    ),
    "missed_framing": (
        "cite_course_framing",
        "The answer contradicts how the course presents this. Quote the relevant slide text (use search_course / "
        "get_pages), cite it, and contrast it with what the learner said.",
    ),
    "forgot_fact": (
        "requiz",
        "The learner knew this before but could not retrieve it. Give a minimal cue (not the answer), then re-quiz "
        "now with a short retrieval question.",
    ),
    "shaky_claim": (
        "source_verification",
        "A claim is disputed or uncertain. Verify it against the course pages first (search_course), then the web "
        "(search_web), and show the learner the evidence with citations.",
    ),
}

DEFAULT = (
    "alternative_explanation",
    "Explain the key idea the learner missed in a different way, with a new concrete example, and check again.",
)


def response_for(failure_type: str | None) -> tuple[str, str]:
    return RESPONSES.get(failure_type or "", DEFAULT)
