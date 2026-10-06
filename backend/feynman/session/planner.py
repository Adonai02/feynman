"""Proposes a study session; the learner picks any subset (FEYNMAN_DESIGN.md §8)."""

import sqlite3
from datetime import datetime, timezone

from feynman.config import Settings
from feynman.db import repo


def propose_plan(
    conn: sqlite3.Connection,
    settings: Settings,
    course_id: int,
    minutes: int | None = None,
    now: datetime | None = None,
) -> dict:
    now = now or datetime.now(timezone.utc)
    budget = minutes or settings.default_session_minutes
    course = repo.get_course(conn, course_id)
    concepts = repo.list_concepts(conn, course_id)
    by_id = {c["id"]: c for c in concepts}

    reviews = sorted(
        (
            c
            for c in concepts
            if c["state"]["mastery"] != "unseen"
            and c["state"]["due_at"]
            and datetime.fromisoformat(c["state"]["due_at"]) <= now
        ),
        key=lambda c: c["state"]["due_at"],
    )
    new = [
        c
        for c in concepts
        if c["state"]["mastery"] == "unseen"
        and c["source"] != "llm"  # promoted background prereqs are diagnosed in context, not scheduled
        and all(by_id.get(p, {}).get("state", {}).get("mastery") != "learning" for p in c["prereq_ids"])
    ]

    items: list[dict] = []
    used = 0
    for c in reviews:
        if used + settings.minutes_per_review > budget and items:
            break
        items.append(_item(c, "review", settings.minutes_per_review))
        used += settings.minutes_per_review
    for c in new:
        if used + settings.minutes_per_new_concept > budget and items:
            break
        items.append(_item(c, "new", settings.minutes_per_new_concept))
        used += settings.minutes_per_new_concept

    return {
        "mode": course["default_mode"],
        "budget_minutes": budget,
        "total_minutes": used,
        "items": items,
        "overdue_count": len(reviews),
        "exam_date": course["exam_date"],
    }


def _item(concept: dict, kind: str, minutes: int) -> dict:
    return {
        "concept_id": concept["id"],
        "name": concept["name"],
        "kind": kind,
        "minutes": minutes,
        "mastery": concept["state"]["mastery"],
        "due_at": concept["state"]["due_at"],
    }
