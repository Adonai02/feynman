"""Fill in `sim_idea` for concepts that were ingested before simulations existed."""

from pydantic import BaseModel

from feynman.db import repo
from feynman.deps import Deps
from feynman.llm.types import Message
from feynman.prompts import load_prompt


class SimIdeaItem(BaseModel):
    concept_id: int
    sim_idea: str | None = None


class SimIdeas(BaseModel):
    items: list[SimIdeaItem]


def suggest_sim_ideas(deps: Deps, course_id: int) -> list[tuple[str, str]]:
    """Writes ideas only where a concept has none (never overwrites an edit). Returns (concept, idea) pairs."""
    conn = deps.db()
    try:
        course = repo.get_course(conn, course_id)
        todo = [c for c in repo.list_concepts(conn, course_id) if not c["sim_idea"]]
        if not todo:
            return []
        resp = deps.llm.generate(
            purpose="sim_suggest",
            model=deps.settings.utility_model,
            messages=[
                Message.user(
                    load_prompt(
                        "sim_suggest",
                        course_name=course["name"],
                        concepts="\n".join(f"- id={c['id']}: {c['name']} — {c['summary']}" for c in todo),
                    )
                )
            ],
            response_schema=SimIdeas,
        )
        names = {c["id"]: c["name"] for c in todo}
        written = []
        for item in resp.parsed.items:
            idea = (item.sim_idea or "").strip()
            if idea and item.concept_id in names:
                conn.execute(
                    "UPDATE concepts SET sim_idea = ? WHERE id = ? AND sim_idea IS NULL", (idea, item.concept_id)
                )
                written.append((names[item.concept_id], idea))
        conn.commit()
        return written
    finally:
        conn.close()
