"""The only module that writes concept_state.mastery (plan, core rules 1-3).

Invariants (FEYNMAN_DESIGN.md §5.3):
- Only graded checks change mastery. A learner saying they understand never counts.
- `mastered` requires spaced successes: MASTERY_PASSES passed checks, each in a different
  session and on a later calendar day than the one before (successive relearning: Rawson &
  Dunlosky 2022 recommend one correct recall in each of 3-4 spaced sessions; §13.3).
- A failed check moves the concept to `learning` and takes one counted pass away.
"""

import json
import sqlite3
from datetime import datetime, timezone

from feynman.db import repo
from feynman.learner.scheduler import cap_due_for_exam, rating_for, review

MASTERY_PASSES = 3

# passed_once_session_id / passed_once_at hold the session and time of the last result that counted
# (the last counted pass, or the last fail), so the next pass can be checked for "later session, later day".
STATE_FIELDS = (
    "mastery",
    "spaced_passes",
    "passed_once_session_id",
    "passed_once_at",
    "fsrs_card_json",
    "due_at",
    "last_review_at",
)


class MasteryError(RuntimeError):
    pass


def next_mastery(
    current: str,
    passed: bool,
    *,
    spaced_passes: int,
    session_id: int | None,
    passed_once_session_id: int | None,
    passed_once_at: str | None,
    now: datetime,
) -> tuple[str, int, bool]:
    """Returns (mastery, spaced_passes, counted): `counted` says whether this result moved the count."""
    if not passed:
        return "learning", max(0, spaced_passes - 1), True
    if spaced_passes == 0:
        counted = True
    else:
        later_session = session_id is not None and session_id != passed_once_session_id
        later_day = (
            passed_once_at is not None
            and now.astimezone().date() > datetime.fromisoformat(passed_once_at).astimezone().date()
        )
        counted = later_session and later_day
    count = spaced_passes + (1 if counted else 0)
    return ("mastered" if count >= MASTERY_PASSES else "passed_once"), count, counted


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
    mastery, spaced_passes, counted = next_mastery(
        prior["mastery"],
        passed,
        spaced_passes=prior.get("spaced_passes") or 0,
        session_id=check["session_id"],
        passed_once_session_id=prior["passed_once_session_id"],
        passed_once_at=prior["passed_once_at"],
        now=now,
    )
    if counted:
        po_session, po_at = check["session_id"], now.isoformat()
    else:
        po_session, po_at = prior["passed_once_session_id"], prior["passed_once_at"]

    card_json, due = review(prior["fsrs_card_json"], rating_for(passed, check["attempt_no"], check["score"], check.get("confidence")), now, fuzz)
    course = conn.execute(
        "SELECT c.exam_date, s.mode FROM concepts k JOIN courses c ON c.id = k.course_id"
        " LEFT JOIN sessions s ON s.id = ? WHERE k.id = ?",
        (check["session_id"], check["concept_id"]),
    ).fetchone()
    mode = course["mode"] or "have_to"
    due = cap_due_for_exam(due, now, course["exam_date"], mode)

    state = {
        "mastery": mastery,
        "spaced_passes": spaced_passes,
        "passed_once_session_id": po_session,
        "passed_once_at": po_at,
        "fsrs_card_json": card_json,
        "due_at": due.isoformat(),
        "last_review_at": now.isoformat(),
    }
    conn.execute(
        "UPDATE concept_state SET mastery = :mastery, spaced_passes = :spaced_passes, passed_once_session_id = :passed_once_session_id,"
        " passed_once_at = :passed_once_at, fsrs_card_json = :fsrs_card_json, due_at = :due_at,"
        " last_review_at = :last_review_at WHERE concept_id = :concept_id",
        {**state, "concept_id": check["concept_id"]},
    )
    # Not stored: whether this result moved the count (a pass on the same day as the last one does not).
    return {**state, "counted": counted}
