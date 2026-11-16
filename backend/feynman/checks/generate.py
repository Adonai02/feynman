import json
import sqlite3

from pydantic import BaseModel, Field

from feynman.db import repo
from feynman.db.conn import now_iso
from feynman.llm.client import LLMClient
from feynman.llm.types import Message
from feynman.prompts import load_prompt
from feynman.web.search import search_web


class Rubric(BaseModel):
    key_ideas: list[str] = Field(min_length=1)
    misconceptions: list[str] = Field(default_factory=list)


class CheckQuestion(BaseModel):
    question: str
    # A correct answer, written with the question. Tutors that were given a vetted solution helped;
    # the one that solved live did not (Bastani et al. 2025; Kestin et al. 2025).
    reference_answer: str = ""


KIND_INSTRUCTIONS = {
    "quiz": "Exam-style: a question like the ones on a written exam for this course (explain why, compare, predict "
    "the outcome on a small example, or a short derivation).",
    "explain_back": "Explain-it-back: ask the student to explain the concept in their own words as if teaching a "
    "classmate, including why it works, not just what it is.",
    "diagnostic": "Diagnostic: one short question (answerable in 1-3 sentences) that reveals whether the student "
    "already knows this prerequisite. Not a trick question.",
}


def concept_material(conn: sqlite3.Connection, concept: dict, max_chars: int = 6000) -> tuple[str, list[int]]:
    """Course pages for a concept, or its web sources for open topics."""
    pages = repo.get_pages(conn, concept["page_ids"])
    if pages:
        blocks = []
        for p in pages:
            b = f"{p['label']}\n{p['text']}"
            if p.get("figure_description"):
                b += f"\nFIGURE: {p['figure_description']}"
            blocks.append(b)
        return "\n\n".join(blocks)[:max_chars], [p["id"] for p in pages]
    if concept["sources"]:
        return "Web sources: " + ", ".join(s["url"] for s in concept["sources"]), []
    return "(no course material; rely on standard references)", []


def get_or_create_rubric(
    conn: sqlite3.Connection, llm: LLMClient, model: str, concept: dict, mode: str, search_model: str | None = None
) -> dict:
    row = conn.execute(
        "SELECT * FROM rubrics WHERE concept_id = ? ORDER BY id DESC LIMIT 1", (concept["id"],)
    ).fetchone()
    if row:
        return _rubric_dict(row)

    material, page_ids = concept_material(conn, concept)
    if not page_ids and search_model:
        found = search_web(llm, search_model, f"{concept['name']}: {concept['summary']}")
        material = found["answer"] + "\nSources: " + ", ".join(s["url"] for s in found["sources"])

    resp = llm.generate(
        purpose="rubric",
        model=model,
        messages=[
            Message.user(
                load_prompt("rubric", name=concept["name"], summary=concept["summary"], mode=mode, material=material)
            )
        ],
        response_schema=Rubric,
    )
    rubric: Rubric = resp.parsed
    cur = conn.execute(
        "INSERT INTO rubrics (concept_id, key_ideas_json, misconceptions_json, source_page_ids_json, created_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (concept["id"], json.dumps(rubric.key_ideas), json.dumps(rubric.misconceptions), json.dumps(page_ids), now_iso()),
    )
    conn.commit()
    return _rubric_dict(conn.execute("SELECT * FROM rubrics WHERE id = ?", (cur.lastrowid,)).fetchone())


def previous_questions(conn: sqlite3.Connection, concept_id: int, limit: int = 6) -> list[str]:
    rows = conn.execute(
        "SELECT prompt FROM checks WHERE concept_id = ? GROUP BY prompt ORDER BY MAX(id) DESC LIMIT ?",
        (concept_id, limit),
    ).fetchall()
    return [r[0] for r in rows]


def make_check_question(
    conn: sqlite3.Connection, llm: LLMClient, model: str, concept: dict, kind: str, rubric: dict
) -> CheckQuestion:
    """A new question each time: answering different questions on a concept transfers better than
    repeating one (Butler et al. 2017), and it stops a remembered answer from passing as understanding."""
    material, _ = concept_material(conn, concept)
    harvested = [
        r[0] for r in conn.execute("SELECT text FROM harvested_questions WHERE concept_id = ?", (concept["id"],))
    ]
    asked = previous_questions(conn, concept["id"])
    resp = llm.generate(
        purpose="check_item",
        model=model,
        messages=[
            Message.user(
                load_prompt(
                    "check_item",
                    name=concept["name"],
                    summary=concept["summary"],
                    kind=kind,
                    kind_instructions=KIND_INSTRUCTIONS[kind],
                    key_ideas="\n".join(f"- {k}" for k in rubric["key_ideas"]),
                    harvested="\n".join(f"- {q}" for q in harvested) or "(none)",
                    asked="\n".join(f"- {q}" for q in asked) or "(none yet)",
                    material=material,
                )
            )
        ],
        response_schema=CheckQuestion,
    )
    item: CheckQuestion = resp.parsed
    return CheckQuestion(question=item.question.strip(), reference_answer=item.reference_answer.strip())


def _rubric_dict(row) -> dict:
    return {
        "id": row["id"],
        "concept_id": row["concept_id"],
        "key_ideas": json.loads(row["key_ideas_json"]),
        "misconceptions": json.loads(row["misconceptions_json"]),
        "source_page_ids": json.loads(row["source_page_ids_json"]),
    }
