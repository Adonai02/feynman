"""Grade one attempt, persist it, and resolve the check when it is final.

Hint ladder (FEYNMAN_DESIGN.md §8): two attempts per check item. A check item is
resolved (and only then applied to mastery) when it passes, when the second attempt
fails, or immediately for diagnostics (one attempt).
"""

import json
import sqlite3
from datetime import datetime, timezone

from feynman.checks.generate import concept_material
from feynman.checks.judge import JudgeVerdict, judge_answer, score_verdict
from feynman.db import repo
from feynman.db.conn import now_iso
from feynman.learner.mastery import apply_check_result
from feynman.llm.client import LLMClient
from feynman.tutor.router import response_for

MAX_ATTEMPTS = 2


UNCERTAIN_MARGIN = 0.1


def _judge(llm, model, samples: int, **kw) -> tuple[JudgeVerdict, float, list[str], bool]:
    """Run the judge `samples` times and keep the middle verdict. Returns (verdict, score, hits, split):
    `split` is True when the runs disagree on pass/fail at any threshold between their scores."""
    key_ideas = kw["rubric"]["key_ideas"]
    runs = []
    for _ in range(max(1, samples)):
        verdict = judge_answer(llm, model, temperature=0 if samples <= 1 else 0.4, **kw)
        score, hits = score_verdict(verdict, key_ideas)
        runs.append((score, verdict, hits))
    runs.sort(key=lambda r: r[0])
    score, verdict, hits = runs[len(runs) // 2]
    return verdict, score, hits, runs[0][0] != runs[-1][0]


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
    confidence: str | None = None,
    reference_answer: str | None = None,
    samples: int = 1,
    now: datetime | None = None,
    fuzz: bool = True,
) -> dict:
    now = now or datetime.now(timezone.utc)
    concept = repo.get_concept(conn, concept_id)
    material, _ = concept_material(conn, concept)
    verdict, score, hits, split = _judge(
        llm,
        model,
        samples,
        concept=concept,
        kind=kind,
        question=question,
        answer=answer,
        attempt_no=attempt_no,
        rubric=rubric,
        material=material,
        reference_answer=reference_answer,
    )
    passed = score >= pass_threshold
    final = passed or kind == "diagnostic" or attempt_no >= MAX_ATTEMPTS
    failure_type = None if passed else (verdict.failure_type or "wrong_model")
    # A grade near the pass mark, or one the judge did not reproduce, is shown as uncertain so the
    # learner knows this is the kind of grade worth contesting.
    uncertain = split or abs(score - pass_threshold) < UNCERTAIN_MARGIN
    if confidence not in ("low", "medium", "high"):
        confidence = None

    cur = conn.execute(
        "INSERT INTO checks (concept_id, session_id, kind, prompt, answer, attempt_no, final, score, passed, rubric_id,"
        " rubric_hits_json, misconceptions_json, failure_type, feedback, judge_model, confidence, reference_answer,"
        " uncertain, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            concept_id,
            session_id,
            kind,
            question,
            answer,
            attempt_no,
            int(final),
            score,
            int(passed),
            rubric["id"],
            json.dumps(hits),
            json.dumps(verdict.misconceptions),
            failure_type,
            verdict.feedback_for_tutor,
            model,
            confidence,
            reference_answer or None,
            int(uncertain),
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
        "score": round(score, 2),
        "attempt_no": attempt_no,
        "attempts_left": 0 if final else MAX_ATTEMPTS - attempt_no,
        "failure_type": failure_type,
        "rubric_hits": hits,
        "key_ideas": [{"idea": k, "shown": k in hits} for k in rubric["key_ideas"]],
        "misconceptions": verdict.misconceptions,
        "feedback_for_tutor": verdict.feedback_for_tutor,
        "confidence": confidence,
        "uncertain": uncertain,
        "router": router_response,
        "mastery": new_state["mastery"] if new_state else None,
        "spaced_passes": new_state["spaced_passes"] if new_state else None,
        "counted": new_state["counted"] if new_state else None,
        "due_at": new_state["due_at"] if new_state else None,
    }
