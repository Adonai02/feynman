from typing import Literal

from pydantic import BaseModel, Field

from feynman.llm.client import LLMClient
from feynman.llm.types import Message
from feynman.prompts import load_prompt

FailureType = Literal["wrong_model", "procedural_slip", "missed_framing", "forgot_fact", "shaky_claim"]

MISCONCEPTION_PENALTY = 0.25


class IdeaVerdict(BaseModel):
    idea: int = Field(description="Number of the key idea in the rubric, starting at 1")
    evidence: str = Field(default="", description="The student's words that show it, quoted; empty if absent")
    demonstrated: bool


class JudgeVerdict(BaseModel):
    """Field order is deliberate: the judge reasons and decides idea by idea before anything else
    (reasoning before the verdict cut misclassification from 6.9% to 2.6% in Henkel et al. 2024)."""

    reasoning: str = ""
    ideas: list[IdeaVerdict] = Field(default_factory=list)
    misconceptions: list[str] = Field(default_factory=list)
    failure_type: FailureType | None = None
    error_description: str | None = None
    feedback_for_tutor: str = ""
    # Used only when `ideas` is empty (older judge replies and tests); otherwise code computes the score.
    score: float = Field(default=0.0, ge=0.0, le=1.0)
    rubric_hits: list[str] = Field(default_factory=list)


def score_verdict(verdict: JudgeVerdict, key_ideas: list[str]) -> tuple[float, list[str]]:
    """The score is computed here, not by the model: share of key ideas shown, minus a penalty for each
    misconception. Returns (score, key ideas demonstrated)."""
    if not verdict.ideas or not key_ideas:
        return verdict.score, verdict.rubric_hits
    shown = {v.idea for v in verdict.ideas if v.demonstrated and 1 <= v.idea <= len(key_ideas)}
    score = len(shown) / len(key_ideas) - MISCONCEPTION_PENALTY * len(verdict.misconceptions)
    return max(0.0, min(1.0, score)), [k for i, k in enumerate(key_ideas, 1) if i in shown]


def judge_answer(
    llm: LLMClient,
    model: str,
    *,
    concept: dict,
    kind: str,
    question: str,
    answer: str,
    attempt_no: int,
    rubric: dict,
    material: str,
    reference_answer: str | None = None,
    temperature: float = 0,
) -> JudgeVerdict:
    prompt = load_prompt(
        "judge",
        name=concept["name"],
        kind=kind,
        question=question,
        key_ideas="\n".join(f"{i}. {k}" for i, k in enumerate(rubric["key_ideas"], 1)),
        misconceptions="\n".join(f"- {m}" for m in rubric["misconceptions"]) or "(none listed)",
        reference_answer=reference_answer or "(none written; rely on the key ideas and the course material)",
        material=material,
        attempt_no=attempt_no,
        answer=answer,
    )
    resp = llm.generate(
        purpose="judge",
        model=model,
        messages=[Message.user(prompt)],
        response_schema=JudgeVerdict,
        temperature=temperature,
    )
    return resp.parsed
