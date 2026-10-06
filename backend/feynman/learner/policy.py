"""Socratic vs. guided instruction (FEYNMAN_DESIGN.md §6)."""

import sqlite3
from dataclasses import dataclass, field

from feynman.db import repo

SOCRATIC = "socratic"
WORKED_EXAMPLE = "worked_example"
DIAGNOSE_PREREQS = "diagnose_prereqs_first"


@dataclass
class TeachingStyle:
    style: str
    prereqs_to_diagnose: list[dict] = field(default_factory=list)  # [{id, name}]
    weak_prereqs: list[dict] = field(default_factory=list)


def promote_external_prereqs(conn: sqlite3.Connection, concept_id: int) -> None:
    """Turn assumed knowledge ("STRIPS") into real concepts so diagnostics can track it.

    Reuses an existing concept with the same name in the course if there is one.
    """
    concept = repo.get_concept(conn, concept_id)
    if not concept["external_prereqs"]:
        return
    by_name = {c["name"].strip().lower(): c["id"] for c in repo.list_concepts(conn, concept["course_id"], True)}
    for name in concept["external_prereqs"]:
        pid = by_name.get(name.strip().lower())
        if pid is None:
            pid = repo.insert_concept(
                conn,
                concept["course_id"],
                name,
                f"Background assumed by “{concept['name']}”.",
                "llm",
            )
        if pid != concept_id:
            conn.execute("INSERT OR IGNORE INTO prerequisites (concept_id, prereq_id) VALUES (?, ?)", (concept_id, pid))
        conn.execute("DELETE FROM external_prereqs WHERE concept_id = ? AND name = ?", (concept_id, name))
    conn.commit()


def teaching_style(conn: sqlite3.Connection, concept_id: int) -> TeachingStyle:
    concept = repo.get_concept(conn, concept_id)
    prereqs = [repo.get_concept(conn, pid) for pid in concept["prereq_ids"]]
    prereqs = [p for p in prereqs if p and not p["archived"]]

    unseen = [{"id": p["id"], "name": p["name"]} for p in prereqs if p["state"]["mastery"] == "unseen"]
    learning = [{"id": p["id"], "name": p["name"]} for p in prereqs if p["state"]["mastery"] == "learning"]

    if unseen:
        return TeachingStyle(DIAGNOSE_PREREQS, prereqs_to_diagnose=unseen, weak_prereqs=learning)
    if learning:
        return TeachingStyle(WORKED_EXAMPLE, weak_prereqs=learning)
    return TeachingStyle(SOCRATIC)
