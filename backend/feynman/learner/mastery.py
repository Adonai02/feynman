"""The only module that writes concept_state.mastery (plan, core rules 1-3).

Invariants (FEYNMAN_DESIGN.md §5.3):
- Only graded checks change mastery. A learner saying they understand never counts.
- `mastered` requires a delayed pass: a passed check in a later session, on a later
  calendar day, after the first pass.
"""

import json
import sqlite3
from datetime import datetime, timezone

from feynman.db import repo
from feynman.learner.scheduler import cap_due_for_exam, rating_for, review

STATE_FIELDS = ("mastery", "passed_once_session_id", "passed_once_at", "fsrs_card_json", "due_at", "last_review_at")


class MasteryError(RuntimeError):
    pass


def next_mastery(
    current: str,
    passed: bool,
    *,
    session_id: int | None,
    passed_once_session_id: int | None,
    passed_once_at: str | None,
    now: datetime,
) -> str:
    if not passed:
        return "learning"
    if current in ("unseen", "learning"):
        return "passed_once"
    if current == "passed_once":
        later_session = session_id is not None and session_id != passed_once_session_id
        later_day = (
            passed_once_at is not None
            and now.astimezone().date() > datetime.fromisoformat(passed_once_at).astimezone().date()
        )
        return "mastered" if later_session and later_day else "passed_once"
    return "mastered"


def apply_check_result(
    conn: sqlite3.Connection, check_id: int, *, now: datetime | None = None, fuzz: bool = True
) -> dict:
    """Apply a final (resolved) check to the concept's mastery and review schedule."""
    now = now or datetime.now(timezone.utc)
    check = dict(conn.execute("SELECT * FROM checks WHERE id = ?", (check_id,)).fetchone())
    if not check["final"]:
        raise MasteryError(f"check {check_id} is not final; only resolved checks update mastery")

    prior = repo.get_state(conn, check["concept_id"])
    conn.execute(
        "UPDATE checks SET prior_state_json = ? WHERE id = ?",
        (json.dumps({k: prior[k] for k in STATE_FIELDS}), check_id),
    )
    new_state = _transition(conn, check, prior, now, fuzz)
    conn.commit()
    return new_state


def apply_override(
    conn: sqlite3.Connection, check_id: int, passed: bool, reason: str, *, now: datetime | None = None
) -> dict:
    """Learner overrides a grade: restore the pre-check state and re-apply with the new verdict.

    Only the latest final check of a concept can be overridden; later checks were
    graded against the state this one produced.
    """
    now = now or datetime.now(timezone.utc)
    check = dict(conn.execute("SELECT * FROM checks WHERE id = ?", (check_id,)).fetchone())
    if not check["final"] or check["prior_state_json"] is None:
        raise MasteryError("only resolved checks can be overridden")
    latest = conn.execute(
        "SELECT MAX(id) FROM checks WHERE concept_id = ? AND final = 1", (check["concept_id"],)
    ).fetchone()[0]
    if latest != check_id:
        raise MasteryError("only the most recent resolved check of a concept can be overridden")

    conn.execute(
        "UPDATE checks SET learner_override = ?, override_reason = ? WHERE id = ?",
        (int(passed), reason, check_id),
    )
    prior = json.loads(check["prior_state_json"])
    check["learner_override"] = int(passed)
    new_state = _transition(conn, check, prior, now, fuzz=True)
    conn.commit()
    return new_state


def effective_passed(check: dict) -> bool:
    if check.get("learner_override") is not None:
        return bool(check["learner_override"])
    return bool(check["passed"])


def _transition(conn: sqlite3.Connection, check: dict, prior: dict, now: datetime, fuzz: bool) -> dict:
    passed = effective_passed(check)
    mastery = next_mastery(
        prior["mastery"],
        passed,
        session_id=check["session_id"],
        passed_once_session_id=prior["passed_once_session_id"],
        passed_once_at=prior["passed_once_at"],
        now=now,
    )
    if mastery == "passed_once" and prior["mastery"] != "passed_once":
        po_session, po_at = check["session_id"], now.isoformat()
    elif mastery in ("passed_once", "mastered"):
        po_session, po_at = prior["passed_once_session_id"], prior["passed_once_at"]
    else:
        po_session, po_at = None, None

    card_json, due = review(prior["fsrs_card_json"], rating_for(passed, check["attempt_no"], check["score"]), now, fuzz)
    course = conn.execute(
        "SELECT c.exam_date, s.mode FROM concepts k JOIN courses c ON c.id = k.course_id"
        " LEFT JOIN sessions s ON s.id = ? WHERE k.id = ?",
        (check["session_id"], check["concept_id"]),
    ).fetchone()
    mode = course["mode"] or "have_to"
    due = cap_due_for_exam(due, now, course["exam_date"], mode)

    state = {
        "mastery": mastery,
        "passed_once_session_id": po_session,
        "passed_once_at": po_at,
        "fsrs_card_json": card_json,
        "due_at": due.isoformat(),
        "last_review_at": now.isoformat(),
    }
    conn.execute(
        "UPDATE concept_state SET mastery = :mastery, passed_once_session_id = :passed_once_session_id,"
        " passed_once_at = :passed_once_at, fsrs_card_json = :fsrs_card_json, due_at = :due_at,"
        " last_review_at = :last_review_at WHERE concept_id = :concept_id",
        {**state, "concept_id": check["concept_id"]},
    )
    return state
