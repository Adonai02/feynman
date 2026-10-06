from typing import Literal

from pydantic import BaseModel, Field

from feynman.llm.client import LLMClient
from feynman.llm.types import Message
from feynman.prompts import load_prompt

FailureType = Literal["wrong_model", "procedural_slip", "missed_framing", "forgot_fact", "shaky_claim"]


class JudgeVerdict(BaseModel):
    score: float = Field(ge=0.0, le=1.0)
    rubric_hits: list[str] = Field(default_factory=list)
    misconceptions: list[str] = Field(default_factory=list)
    failure_type: FailureType | None = None
    error_description: str | None = None
    feedback_for_tutor: str = ""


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
) -> JudgeVerdict:
    prompt = load_prompt(
        "judge",
        name=concept["name"],
        kind=kind,
        question=question,
        key_ideas="\n".join(f"- {k}" for k in rubric["key_ideas"]),
        misconceptions="\n".join(f"- {m}" for m in rubric["misconceptions"]) or "(none listed)",
        material=material,
        attempt_no=attempt_no,
        answer=answer,
    )
    resp = llm.generate(
        purpose="judge", model=model, messages=[Message.user(prompt)], response_schema=JudgeVerdict, temperature=0
    )
    return resp.parsed
