"""Writes one simulation, cheapest model first (FEYNMAN_DESIGN.md §9.2).

    UTILITY_MODEL writes → check → UTILITY_MODEL repairs → check → TUTOR_MODEL repairs → check

The check is `contract.static_errors` plus the headless browser (`deps.sim_verifier`).
If every rung fails the simulation row is marked failed and the tutor falls back to text.
"""

import logging
import time

from feynman.db import repo
from feynman.deps import Deps
from feynman.ingest.extract import format_pages
from feynman.llm.types import Message
from feynman.prompts import load_prompt
from feynman.sims.contract import CONTRACT, extract_html, parse_meta, static_errors
from feynman.sims.verify import VerifierUnavailable

log = logging.getLogger(__name__)

MAX_PAGES = 8
MAX_PAGE_CHARS = 1200


def build_simulation(deps: Deps, sim_id: int) -> None:
    conn = deps.db()
    try:
        sim = repo.get_simulation(conn, sim_id)
        concept = repo.get_concept(conn, sim["concept_id"])
        course = repo.get_course(conn, concept["course_id"])
        pages = repo.get_pages(conn, concept["page_ids"][:MAX_PAGES])
    finally:
        conn.close()

    for p in pages:
        p["text"] = p["text"][:MAX_PAGE_CHARS]
    s = deps.settings
    ladder = [s.utility_model, s.utility_model, s.tutor_model]
    shared = {
        "concept_name": concept["name"],
        "concept_summary": concept["summary"],
        "course_name": course["name"],
        "sim_idea": concept["sim_idea"],
        "contract": CONTRACT,
    }

    attempts: list[dict] = []
    html: str | None = None
    errors: list[str] = []
    final_html: str | None = None
    for model in ladder:
        # A rung that has no document to repair (the first call failed or returned no HTML) writes from scratch.
        purpose = "sim_repair" if html else "sim_generate"
        prompt = (
            load_prompt("sim_repair", **shared, html=html, errors="\n".join(f"- {e}" for e in errors))
            if html
            else load_prompt("sim_generate", **shared, pages=format_pages(pages) or "(no course pages)")
        )
        start = time.monotonic()
        try:
            resp = deps.llm.generate(purpose=purpose, model=model, messages=[Message.user(prompt)])
            candidate = extract_html(resp.text)
            errors = ["The reply contained no complete HTML document."] if candidate is None else []
            if candidate is not None:
                html = candidate
                errors = static_errors(candidate)
                if not errors:
                    errors = deps.sim_verifier(candidate)
        except VerifierUnavailable as e:
            attempts.append({"purpose": purpose, "model": model, "errors": [str(e)], "verifier_unavailable": True})
            log.warning("simulation %s: %s", sim_id, e)
            break
        except Exception as e:  # an LLM error on one rung should not abort the ladder
            errors = [f"{type(e).__name__}: {e}"]
            log.warning("simulation %s: %s call failed: %s", sim_id, purpose, e)
        attempts.append(
            {
                "purpose": purpose,
                "model": model,
                "errors": errors,
                "latency_ms": int((time.monotonic() - start) * 1000),
                "chars": len(html or ""),
            }
        )
        if not errors:
            final_html = html
            break

    meta = parse_meta(final_html)[0] if final_html else None
    conn = deps.db()
    try:
        repo.finish_simulation(conn, sim_id, "ready" if final_html else "failed", final_html, meta, attempts)
    finally:
        conn.close()
