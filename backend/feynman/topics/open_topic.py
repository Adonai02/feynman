"""Open-topic mode (FEYNMAN_DESIGN.md §8.1): "explain quantum mechanics to me" with no PDFs.

Creates a course with no materials (want-to by default), drafts 5-10 concepts from a
grounded web search, and leaves them unreviewed so the learner edits the list first.
"""

from pydantic import BaseModel, Field

from feynman.db import repo
from feynman.deps import Deps
from feynman.llm.types import Message
from feynman.prompts import load_prompt
from feynman.web.search import search_web


class DraftConcept(BaseModel):
    name: str
    summary: str
    prereqs: list[str] = Field(default_factory=list)
    source_urls: list[str] = Field(default_factory=list)
    sim_idea: str | None = None


class TopicDraft(BaseModel):
    title: str
    concepts: list[DraftConcept] = Field(min_length=1)


def create_open_topic(deps: Deps, request: str) -> int:
    s = deps.settings
    research = search_web(
        deps.llm,
        s.tutor_model,
        f"Outline the core concepts, in learning order, a beginner must understand to learn: {request}",
    )
    notes = research["answer"] + "\n\nSources:\n" + "\n".join(
        f"- {src['title'] or ''} {src['url']}" for src in research["sources"]
    )
    resp = deps.llm.generate(
        purpose="topic_draft",
        model=s.utility_model,
        messages=[Message.user(load_prompt("topic_draft", request=request, notes=notes))],
        response_schema=TopicDraft,
    )
    draft: TopicDraft = resp.parsed
    known_urls = {src["url"]: src.get("title") for src in research["sources"]}

    conn = deps.db()
    try:
        course_id = repo.create_course(conn, draft.title, default_mode="want_to", has_materials=False)
        ids: dict[str, int] = {}
        for c in draft.concepts[:10]:
            cid = repo.insert_concept(conn, course_id, c.name.strip(), c.summary.strip(), "web", sim_idea=c.sim_idea)
            ids[c.name.strip().lower()] = cid
            sources = [{"url": u, "title": known_urls.get(u)} for u in c.source_urls if u in known_urls]
            if not sources:
                sources = [{"url": u, "title": t} for u, t in list(known_urls.items())[:2]]
            repo.set_concept_links(conn, cid, sources=sources)
        for c in draft.concepts[:10]:
            cid = ids[c.name.strip().lower()]
            prereq_ids = [ids[p.strip().lower()] for p in c.prereqs if p.strip().lower() in ids]
            repo.set_concept_links(conn, cid, prereq_ids=prereq_ids)
        conn.commit()
        return course_id
    finally:
        conn.close()
