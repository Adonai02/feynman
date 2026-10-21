from feynman.db import repo
from feynman.sims import jobs
from feynman.sims.contract import extract_html, parse_meta, static_errors
from feynman.sims.generate import build_simulation
from feynman.sims.verify import VerifierUnavailable

from .conftest import make_concept, make_course, make_session
from .sim_fixtures import EXTERNAL_SCRIPT, GOOD_HTML, NO_META


def sim_concept(conn, name="A*", idea="Grid where you pick a heuristic and watch which nodes A* expands."):
    course = make_course(conn, exam_date="2026-12-01")
    cid = make_concept(conn, course, name)
    conn.execute("UPDATE concepts SET sim_idea = ? WHERE id = ?", (idea, cid))
    conn.commit()
    return course, cid


def verifier(*results):
    """A fake headless check returning each result in turn (the last one repeats)."""
    queue = list(results)
    calls = []

    def check(html):
        calls.append(html)
        out = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(out, Exception):
            raise out
        return out

    check.calls = calls
    return check


# ---------- contract ----------

def test_extract_html_strips_fences_and_chatter():
    assert extract_html(f"Here you go:\n```html\n{GOOD_HTML}\n```\nEnjoy!") == GOOD_HTML
    assert extract_html("I cannot do that.") is None
    assert extract_html("<!doctype html><html>never closed") is None


def test_meta_and_static_checks():
    meta, error = parse_meta(GOOD_HTML)
    assert error is None and meta["title"] == "Heuristic explorer" and "set_h" in meta["events"]
    assert static_errors(GOOD_HTML) == []
    assert "exactly one" in static_errors(NO_META)[0]
    assert any("external resource" in e for e in static_errors(EXTERNAL_SCRIPT))
    assert any("KB" in e for e in static_errors(GOOD_HTML + "<!-- " + "x" * 90_000 + " -->"))
    bad = GOOD_HTML.replace('"prediction_prompt"', '"prompt"')
    assert "prediction_prompt" in static_errors(bad)[0]


# ---------- generation ladder ----------

def build(deps, conn, cid, session_id=None):
    sim_id = repo.insert_simulation(conn, cid, session_id)
    build_simulation(deps, sim_id)
    return repo.get_simulation(conn, sim_id)


def test_first_try_passes(deps, conn, fake_llm):
    deps._sim_verifier = verifier([])
    _, cid = sim_concept(conn)
    fake_llm.queue("sim_generate", text=f"```html\n{GOOD_HTML}\n```")
    sim = build(deps, conn, cid)
    assert sim["status"] == "ready" and sim["html"] == GOOD_HTML
    assert sim["meta"]["prediction_prompt"].startswith("How many nodes")
    assert [a["model"] for a in sim["attempts"]] == [deps.settings.utility_model]
    prompt = fake_llm.requests[0]["messages"][0].text
    assert "Grid where you pick a heuristic" in prompt and "feynman-meta" in prompt


def test_repair_climbs_from_cheap_to_strong_model(deps, conn, fake_llm):
    check = verifier(["Uncaught error: x is not defined"], ["Never sent ready"], [])
    deps._sim_verifier = check
    _, cid = sim_concept(conn)
    fake_llm.queue("sim_generate", text=GOOD_HTML)
    fake_llm.queue("sim_repair", text=GOOD_HTML)
    fake_llm.queue("sim_repair", text=GOOD_HTML)
    sim = build(deps, conn, cid)
    assert sim["status"] == "ready"
    assert [r["model"] for r in fake_llm.requests] == [
        deps.settings.utility_model,
        deps.settings.utility_model,
        deps.settings.tutor_model,
    ]
    assert [r["purpose"] for r in fake_llm.requests] == ["sim_generate", "sim_repair", "sim_repair"]
    repair_prompt = fake_llm.requests[1]["messages"][0].text
    assert "Uncaught error: x is not defined" in repair_prompt and "feynman-meta" in repair_prompt
    assert "Never sent ready" in fake_llm.requests[2]["messages"][0].text


def test_every_rung_failing_marks_the_simulation_failed(deps, conn, fake_llm):
    deps._sim_verifier = verifier(["still broken"])
    _, cid = sim_concept(conn)
    fake_llm.queue("sim_generate", text="Sorry, I can't write HTML.")  # no document at all
    fake_llm.queue("sim_generate", text=GOOD_HTML)  # nothing to repair yet, so the next rung writes from scratch
    fake_llm.queue("sim_repair", text=GOOD_HTML)
    sim = build(deps, conn, cid)
    assert sim["status"] == "failed" and sim["html"] is None
    assert len(sim["attempts"]) == 3
    assert sim["attempts"][0]["errors"] == ["The reply contained no complete HTML document."]
    assert sim["attempts"][2]["errors"] == ["still broken"]


def test_static_errors_are_repaired_before_the_browser_runs(deps, conn, fake_llm):
    check = verifier([])
    deps._sim_verifier = check
    _, cid = sim_concept(conn)
    fake_llm.queue("sim_generate", text=NO_META)
    fake_llm.queue("sim_repair", text=GOOD_HTML)
    sim = build(deps, conn, cid)
    assert sim["status"] == "ready"
    assert check.calls == [GOOD_HTML]  # the browser never saw the broken file


def test_verifier_outage_stops_without_spending_stronger_models(deps, conn, fake_llm):
    deps._sim_verifier = verifier(VerifierUnavailable("Chromium could not start"))
    _, cid = sim_concept(conn)
    fake_llm.queue("sim_generate", text=GOOD_HTML)
    sim = build(deps, conn, cid)
    assert sim["status"] == "failed" and len(sim["attempts"]) == 1
    assert "Chromium" in sim["attempts"][0]["errors"][0]


def test_llm_error_on_one_rung_does_not_abort(deps, conn, fake_llm):
    deps._sim_verifier = verifier([])
    _, cid = sim_concept(conn)
    fake_llm.handle("sim_generate", lambda r: (_ for _ in ()).throw(RuntimeError("503")))
    fake_llm.queue("sim_repair", text=GOOD_HTML)
    sim = build(deps, conn, cid)
    assert sim["status"] == "failed"  # the repair purpose is only used once a document exists
    assert "503" in sim["attempts"][0]["errors"][0]


# ---------- jobs ----------

def test_one_chain_per_concept_per_session_and_ready_is_reused(deps, conn, fake_llm):
    deps._sim_verifier = verifier(["broken"], ["broken"], ["broken"], [])  # the 4th check onwards passes
    course, cid = sim_concept(conn)
    s1, s2 = make_session(conn, course), make_session(conn, course)
    fake_llm.queue("sim_generate", text=GOOD_HTML)
    fake_llm.queue("sim_repair", text=GOOD_HTML)
    fake_llm.queue("sim_repair", text=GOOD_HTML)
    assert jobs.ensure_started(deps, cid, s1) == "building"
    assert jobs.wait(deps, cid, s1, 10) == "failed"
    assert jobs.ensure_started(deps, cid, s1) == "failed"  # no second try this session
    assert len(fake_llm.requests) == 3

    fake_llm.queue("sim_generate", text=GOOD_HTML)
    assert jobs.ensure_started(deps, cid, s2) == "building"  # a later session may try again
    assert jobs.wait(deps, cid, s2, 10) == "ready"
    assert jobs.ensure_started(deps, cid, s2) == "ready"  # reused, no new LLM call
    assert len(fake_llm.requests) == 4


def test_no_idea_no_build(deps, conn):
    course = make_course(conn)
    cid = make_concept(conn, course, "Terminology")
    assert jobs.ensure_started(deps, cid, None) == "none"


# ---------- backfill ----------

def test_suggest_fills_only_missing_ideas(deps, conn, fake_llm):
    from feynman.sims.suggest import SimIdeaItem, SimIdeas, suggest_sim_ideas

    course = make_course(conn)
    a = make_concept(conn, course, "A*")
    terms = make_concept(conn, course, "Terminology")
    edited = make_concept(conn, course, "Heuristics")
    conn.execute("UPDATE concepts SET sim_idea = 'My own idea.' WHERE id = ?", (edited,))
    conn.commit()
    fake_llm.queue(
        "sim_suggest",
        parsed=SimIdeas(
            items=[
                SimIdeaItem(concept_id=a, sim_idea="Grid with a heuristic picker."),
                SimIdeaItem(concept_id=terms, sim_idea=None),
                SimIdeaItem(concept_id=edited, sim_idea="Model rewrite that must be ignored."),
            ]
        ),
    )
    assert suggest_sim_ideas(deps, course) == [("A*", "Grid with a heuristic picker.")]
    assert repo.get_concept(conn, a)["sim_idea"] == "Grid with a heuristic picker."
    assert repo.get_concept(conn, terms)["sim_idea"] is None
    assert repo.get_concept(conn, edited)["sim_idea"] == "My own idea."
    assert "Heuristics" not in fake_llm.requests[0]["messages"][0].text  # already has one, so not asked about
