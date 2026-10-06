"""Grade one attempt, persist it, and resolve the check when it is final.

Hint ladder (FEYNMAN_DESIGN.md §8): two attempts per check item. A check item is
resolved (and only then applied to mastery) when it passes, when the second attempt
fails, or immediately for diagnostics (one attempt).
"""

import json
import sqlite3
from datetime import datetime, timezone

from feynman.checks.generate import concept_material
from feynman.checks.judge import JudgeVerdict, judge_answer
from feynman.db import repo
from feynman.db.conn import now_iso
from feynman.learner.mastery import apply_check_result
from feynman.llm.client import LLMClient
from feynman.tutor.router import response_for

MAX_ATTEMPTS = 2


def grade_attempt(
    conn: sqlite3.Connection,
    llm: LLMClient,
    *,
    model: str,
    pass_threshold: float,
    concept_id: int,
    session_id: int | None,
    kind: str,
    question: str,
    answer: str,
    attempt_no: int,
    rubric: dict,
    now: datetime | None = None,
    fuzz: bool = True,
) -> dict:
    now = now or datetime.now(timezone.utc)
    concept = repo.get_concept(conn, concept_id)
    material, _ = concept_material(conn, concept)
    verdict: JudgeVerdict = judge_answer(
        llm,
        model,
        concept=concept,
        kind=kind,
        question=question,
        answer=answer,
        attempt_no=attempt_no,
        rubric=rubric,
        material=material,
    )
    passed = verdict.score >= pass_threshold
    final = passed or kind == "diagnostic" or attempt_no >= MAX_ATTEMPTS
    failure_type = None if passed else (verdict.failure_type or "wrong_model")

    cur = conn.execute(
        "INSERT INTO checks (concept_id, session_id, kind, prompt, answer, attempt_no, final, score, passed, rubric_id,"
        " rubric_hits_json, misconceptions_json, failure_type, feedback, judge_model, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            concept_id,
            session_id,
            kind,
            question,
            answer,
            attempt_no,
            int(final),
            verdict.score,
            int(passed),
            rubric["id"],
            json.dumps(verdict.rubric_hits),
            json.dumps(verdict.misconceptions),
            failure_type,
            verdict.feedback_for_tutor,
            model,
            now_iso(),
        ),
    )
    check_id = cur.lastrowid

    # Close the loop on earlier router decisions for this concept: did the response work?
    conn.execute(
        "UPDATE router_log SET check_id_after = ?, resolved = ? WHERE concept_id = ? AND check_id_after IS NULL",
        (check_id, int(passed), concept_id),
    )

    router_response = None
    if not passed:
        conn.execute(
            "INSERT INTO errors (concept_id, check_id, failure_type, description, created_at) VALUES (?, ?, ?, ?, ?)",
            (concept_id, check_id, failure_type, verdict.error_description or verdict.feedback_for_tutor, now_iso()),
        )
        name, guidance = response_for(failure_type)
        conn.execute(
            "INSERT INTO router_log (concept_id, failure_type, response, check_id_before, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (concept_id, failure_type, name, check_id, now_iso()),
        )
        router_response = {"response": name, "guidance": guidance}
    conn.commit()

    new_state = apply_check_result(conn, check_id, now=now, fuzz=fuzz) if final else None
    return {
        "check_id": check_id,
        "passed": passed,
        "final": final,
        "score": round(verdict.score, 2),
        "attempt_no": attempt_no,
        "attempts_left": 0 if final else MAX_ATTEMPTS - attempt_no,
        "failure_type": failure_type,
        "rubric_hits": verdict.rubric_hits,
        "misconceptions": verdict.misconceptions,
        "feedback_for_tutor": verdict.feedback_for_tutor,
        "router": router_response,
        "mastery": new_state["mastery"] if new_state else None,
        "due_at": new_state["due_at"] if new_state else None,
    }
