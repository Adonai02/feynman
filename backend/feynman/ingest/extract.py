import json
import sqlite3

from pydantic import BaseModel, Field

from feynman.db import repo
from feynman.llm.client import LLMClient
from feynman.llm.types import Message
from feynman.prompts import load_prompt


class ExtractedConcept(BaseModel):
    name: str
    summary: str
    pages: list[int] = Field(default_factory=list)
    prereqs: list[str] = Field(default_factory=list)
    external_prereqs: list[str] = Field(default_factory=list)
    sim_idea: str | None = None


class ExtractedQuestion(BaseModel):
    page: int
    question: str
    concept: str | None = None


class DeckExtraction(BaseModel):
    concepts: list[ExtractedConcept]
    questions: list[ExtractedQuestion] = Field(default_factory=list)


class MergeItem(BaseModel):
    new_name: str
    same_as_id: int | None = None
    prereq_existing_ids: list[int] = Field(default_factory=list)


class MergeResult(BaseModel):
    items: list[MergeItem]


def format_pages(pages: list[dict]) -> str:
    blocks = []
    for p in pages:
        block = f"--- page {p['page_no']} ---\n{p['text'] or '(no text)'}"
        if p.get("figure_description"):
            block += f"\nFIGURE: {p['figure_description']}"
        blocks.append(block)
    return "\n\n".join(blocks)


def extract_deck(
    llm: LLMClient, model: str, course_name: str, deck_name: str, pages: list[dict], harvested: list[tuple[int, str]]
) -> DeckExtraction:
    prompt = load_prompt(
        "extract",
        course_name=course_name,
        deck_name=deck_name,
        harvested="\n".join(f"- p{n}: {q}" for n, q in harvested) or "(none)",
        pages=format_pages(pages),
    )
    resp = llm.generate(
        purpose="extract", model=model, messages=[Message.user(prompt)], response_schema=DeckExtraction
    )
    return resp.parsed


def merge_into_course(
    conn: sqlite3.Connection,
    llm: LLMClient,
    model: str,
    course: dict,
    document: dict,
    extraction: DeckExtraction,
) -> list[int]:
    """Persist a deck's concepts into the course, merging with existing ones.

    Returns ids of concepts created or extended. Learner-reviewed concepts are never
    renamed or removed; new deck concepts either link pages onto an existing concept
    or are appended at the end of the syllabus.
    """
    pages = repo.pages_for_document(conn, document["id"])
    page_id_by_no = {p["page_no"]: p["id"] for p in pages}
    existing = repo.list_concepts(conn, course["id"])

    merge: dict[str, MergeItem] = {}
    if existing:
        existing_txt = "\n".join(f"- id={c['id']}: {c['name']} — {c['summary']}" for c in existing)
        new_txt = "\n".join(
            f"- {c.name} — {c.summary} (prereqs: {', '.join(c.prereqs) or 'none'})" for c in extraction.concepts
        )
        resp = llm.generate(
            purpose="merge",
            model=model,
            messages=[
                Message.user(
                    load_prompt(
                        "merge",
                        course_name=course["name"],
                        existing=existing_txt,
                        new=new_txt,
                        deck_name=document["short_name"],
                    )
                )
            ],
            response_schema=MergeResult,
        )
        existing_ids = {c["id"] for c in existing}
        for item in resp.parsed.items:
            if item.same_as_id not in existing_ids:
                item.same_as_id = None
            item.prereq_existing_ids = [i for i in item.prereq_existing_ids if i in existing_ids]
            merge[item.new_name.strip().lower()] = item

    id_by_name: dict[str, int] = {}
    touched: list[int] = []
    for c in extraction.concepts:
        key = c.name.strip().lower()
        page_ids = [page_id_by_no[n] for n in c.pages if n in page_id_by_no]
        item = merge.get(key)
        if item and item.same_as_id:
            cid = item.same_as_id
            for pid in page_ids:
                conn.execute("INSERT OR IGNORE INTO concept_pages (concept_id, page_id) VALUES (?, ?)", (cid, pid))
            if (c.sim_idea or "").strip():
                conn.execute(
                    "UPDATE concepts SET sim_idea = ? WHERE id = ? AND sim_idea IS NULL", (c.sim_idea.strip(), cid)
                )
        else:
            cid = repo.insert_concept(
                conn, course["id"], c.name.strip(), c.summary.strip(), "pdf", sim_idea=c.sim_idea
            )
            repo.set_concept_links(conn, cid, page_ids=page_ids, external_prereqs=c.external_prereqs)
        id_by_name[key] = cid
        touched.append(cid)

    for c in extraction.concepts:
        cid = id_by_name[c.name.strip().lower()]
        prereq_ids = [id_by_name[p.strip().lower()] for p in c.prereqs if p.strip().lower() in id_by_name]
        item = merge.get(c.name.strip().lower())
        if item:
            prereq_ids += item.prereq_existing_ids
        for pid in prereq_ids:
            if pid != cid:
                conn.execute(
                    "INSERT OR IGNORE INTO prerequisites (concept_id, prereq_id) VALUES (?, ?)", (cid, pid)
                )

    # Attach harvested questions to concepts using the extraction's mapping.
    for q in extraction.questions:
        if q.concept and q.concept.strip().lower() in id_by_name and q.page in page_id_by_no:
            conn.execute(
                "UPDATE harvested_questions SET concept_id = ? WHERE page_id = ? AND concept_id IS NULL",
                (id_by_name[q.concept.strip().lower()], page_id_by_no[q.page]),
            )

    conn.execute(
        "UPDATE documents SET extraction_json = ? WHERE id = ?",
        (json.dumps(extraction.model_dump()), document["id"]),
    )
    conn.commit()
    return touched
