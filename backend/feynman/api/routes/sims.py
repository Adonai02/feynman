from fastapi import APIRouter, HTTPException, Response

from feynman.db import repo
from feynman.deps import get_deps
from feynman.sims.contract import CSP

router = APIRouter(prefix="/api")


@router.get("/simulations/{sim_id}/html")
def simulation_html(sim_id: int):
    """The generated page, loaded by a sandboxed iframe (allow-scripts, no same-origin)."""
    conn = get_deps().db()
    try:
        sim = repo.get_simulation(conn, sim_id)
    finally:
        conn.close()
    if sim is None or sim["status"] != "ready":
        raise HTTPException(404, "Simulation not found")
    return Response(
        sim["html"],
        media_type="text/html",
        headers={"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600"},
    )


@router.get("/concepts/{concept_id}/simulation")
def concept_simulation(concept_id: int):
    conn = get_deps().db()
    try:
        concept = repo.get_concept(conn, concept_id)
        if concept is None:
            raise HTTPException(404, "Concept not found")
        sim = repo.get_ready_simulation(conn, concept_id)
        return {
            "status": repo.sim_status(conn, concept_id),
            "sim_idea": concept["sim_idea"],
            "sim_id": sim["id"] if sim else None,
            "meta": sim["meta"] if sim else None,
            "tiers_used": len(sim["attempts"]) if sim else None,
        }
    finally:
        conn.close()
