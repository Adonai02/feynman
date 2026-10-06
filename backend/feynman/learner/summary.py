"""A short, human-readable learner summary injected into prompts."""

import sqlite3
from collections import Counter
from datetime import datetime, timezone

from feynman.db import repo


def learner_summary(conn: sqlite3.Connection, course_id: int, concept_id: int | None = None) -> str:
    concepts = repo.list_concepts(conn, course_id)
    counts = Counter(c["state"]["mastery"] for c in concepts)
    now = datetime.now(timezone.utc).isoformat()
    due = sum(1 for c in concepts if c["state"]["due_at"] and c["state"]["due_at"] <= now)

    lines = [
        f"Course progress: {counts['mastered']} mastered, {counts['passed_once']} passed once (awaiting delayed re-test), "
        f"{counts['learning']} learning, {counts['unseen']} not yet studied; {due} due for review."
    ]

    errors = conn.execute(
        "SELECT e.failure_type, e.description, k.name FROM errors e JOIN concepts k ON k.id = e.concept_id"
        " WHERE k.course_id = ? ORDER BY e.id DESC LIMIT 30",
        (course_id,),
    ).fetchall()
    if errors:
        top = Counter(e["failure_type"] for e in errors).most_common(2)
        lines.append("Most frequent failure types recently: " + ", ".join(f"{t} ({n})" for t, n in top) + ".")
        recent = [f"{e['name']}: {e['description']}" for e in errors[:3]]
        lines.append("Recent mistakes: " + " | ".join(recent))

    if concept_id is not None:
        concept = repo.get_concept(conn, concept_id)
        weak = []
        for pid in concept["prereq_ids"]:
            p = repo.get_concept(conn, pid)
            if p and p["state"]["mastery"] in ("unseen", "learning"):
                weak.append(f"{p['name']} ({p['state']['mastery']})")
        if weak:
            lines.append("Weak or untested prerequisites of the current concept: " + ", ".join(weak) + ".")
        past = conn.execute(
            "SELECT description FROM errors WHERE concept_id = ? ORDER BY id DESC LIMIT 3", (concept_id,)
        ).fetchall()
        if past:
            lines.append("Past mistakes on this concept: " + " | ".join(r[0] for r in past))
    return "\n".join(lines)
