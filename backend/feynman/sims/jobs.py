"""Background generation, one chain per concept per session.

`ensure_started` is called when a concept starts (so the simulation builds while the
learner is still in PROBE/EXPLAIN); `wait` is called by the tutor tool.
"""

import logging
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

from feynman.db import repo
from feynman.deps import Deps
from feynman.llm.scope import llm_scope
from feynman.sims.generate import build_simulation

log = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="sim")
_lock = threading.Lock()
_futures: dict[tuple[str, int], Future] = {}  # (db path, concept id): tests and runs use different databases


def _key(deps: Deps, concept_id: int) -> tuple[str, int]:
    return (str(deps.settings.db_path), concept_id)


def _run(deps: Deps, sim_id: int, concept_id: int, session_id: int | None) -> None:
    try:
        with llm_scope(session_id, concept_id):
            build_simulation(deps, sim_id)
    except Exception:
        log.exception("simulation %s crashed", sim_id)
        conn = deps.db()
        try:
            repo.finish_simulation(conn, sim_id, "failed", None, None, [{"errors": ["internal error, see server log"]}])
        finally:
            conn.close()


def ensure_started(deps: Deps, concept_id: int, session_id: int | None) -> str:
    """Start a build unless one is usable. Returns ready | building | failed | none."""
    with _lock:
        conn = deps.db()
        try:
            if repo.get_ready_simulation(conn, concept_id):
                return "ready"
            future = _futures.get(_key(deps, concept_id))
            if future and not future.done():
                return "building"
            # A 'building' row with no live job is left over from a server restart.
            conn.execute("DELETE FROM simulations WHERE concept_id = ? AND status = 'building'", (concept_id,))
            conn.commit()
            if repo.sim_status(conn, concept_id, session_id) == "failed":
                return "failed"
            concept = repo.get_concept(conn, concept_id)
            if not concept or not concept["sim_idea"]:
                return "none"
            sim_id = repo.insert_simulation(conn, concept_id, session_id)
        finally:
            conn.close()
        _futures[_key(deps, concept_id)] = _executor.submit(_run, deps, sim_id, concept_id, session_id)
        return "building"


def wait(deps: Deps, concept_id: int, session_id: int | None, timeout: float) -> str:
    """Block up to `timeout` seconds for a running build. Returns the status afterwards."""
    future = _futures.get(_key(deps, concept_id))
    if future:
        try:
            future.result(timeout=timeout)
        except FutureTimeout:
            pass
    conn = deps.db()
    try:
        return repo.sim_status(conn, concept_id, session_id)
    finally:
        conn.close()
