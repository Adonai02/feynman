import threading

import pytest

from feynman.checks.generate import CheckQuestion
from feynman.db import repo
from feynman.sims import jobs
from feynman.sims.contract import extract_html, parse_meta, static_errors
from feynman.sims.generate import build_simulation
from feynman.sims.verify import VerifierUnavailable
from feynman.tutor.tools import t_show_simulation

from .conftest import insert_final_check, make_concept, make_course, make_session
from .sim_fixtures import EXTERNAL_SCRIPT, GOOD_HTML, NO_META
from .test_tutor import RUBRIC, events_of, start_session, verdict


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


# ---------- tutor tool ----------

def state_for(cid, session_id, phase="EXAMPLES", **extra):
    return {"phase": phase, "concept_id": cid, "session_id": session_id, "check": None, **extra}


def test_show_simulation_is_refused_outside_its_slots(deps, conn, fake_llm):
    course, cid = sim_concept(conn)
    sid = make_session(conn, course)
    for phase in ("PROBE", "EXPLAIN", "CHECK", "FORMAL"):
        out = t_show_simulation(deps, state_for(cid, sid, phase), {}).response
        assert "only be shown in EXAMPLES or DIAGNOSE" in out["error"], phase
    open_check = {"resolved": False}
    assert "check is open" in t_show_simulation(deps, state_for(cid, sid, check=open_check), {}).response["error"]
    assert "already shown" in t_show_simulation(deps, state_for(cid, sid, sim_shown_id=1), {}).response["error"]
    deps.settings.sims_enabled = False
    assert "turned off" in t_show_simulation(deps, state_for(cid, sid), {}).response["error"]
    assert fake_llm.requests == []


def test_diagnose_slot_needs_a_wrong_model_failure(deps, conn, fake_llm):
    deps._sim_verifier = verifier([])
    course, cid = sim_concept(conn)
    sid = make_session(conn, course)
    check_id = insert_final_check(conn, cid, sid, passed=False)
    conn.execute(
        "INSERT INTO router_log (concept_id, failure_type, response, check_id_before, created_at)"
        " VALUES (?, 'procedural_slip', 'worked_example_steps', ?, 'now')",
        (cid, check_id),
    )
    conn.commit()
    out = t_show_simulation(deps, state_for(cid, sid, "DIAGNOSE"), {}).response
    assert "wrong mental model" in out["error"]

    conn.execute("UPDATE router_log SET failure_type = 'wrong_model'")
    conn.commit()
    fake_llm.queue("sim_generate", text=GOOD_HTML)
    result = t_show_simulation(deps, state_for(cid, sid, "DIAGNOSE"), {})
    assert result.response["status"] == "ready"
    assert conn.execute("SELECT simulation_used FROM router_log").fetchone()[0] == 1


def test_ready_simulation_emits_event_and_hides_nothing_the_tutor_needs(deps, conn, fake_llm):
    deps._sim_verifier = verifier([])
    course, cid = sim_concept(conn)
    sid = make_session(conn, course)
    fake_llm.queue("sim_generate", text=GOOD_HTML)
    result = t_show_simulation(deps, state_for(cid, sid), {})
    assert result.response["status"] == "ready"
    assert result.response["what_to_notice"].startswith("h=0")
    assert "Do not reveal" in result.response["instruction"]
    [event] = result.events
    assert event["type"] == "simulation" and event["title"] == "Heuristic explorer"
    assert event["prediction_prompt"].startswith("How many nodes")
    assert "html" not in event and result.updates == {"sim_shown_id": event["sim_id"]}


def test_slow_build_returns_building_then_ready(deps, conn, fake_llm):
    release = threading.Event()
    deps._sim_verifier = lambda html: release.wait(10) and []
    course, cid = sim_concept(conn)
    sid = make_session(conn, course)
    deps.settings.sim_wait_seconds = 0
    fake_llm.queue("sim_generate", text=GOOD_HTML)
    out = t_show_simulation(deps, state_for(cid, sid), {}).response
    assert out["status"] == "building" and "text example" in out["instruction"]
    release.set()
    assert jobs.wait(deps, cid, sid, 10) == "ready"
    assert t_show_simulation(deps, state_for(cid, sid), {}).response["status"] == "ready"


def test_learner_can_ask_for_a_simulation_the_course_has_no_idea_for(deps, conn, fake_llm):
    deps._sim_verifier = verifier([])
    course = make_course(conn)
    cid = make_concept(conn, course, "Terminology")
    sid = make_session(conn, course)
    assert "no simulation idea" in t_show_simulation(deps, state_for(cid, sid), {}).response["error"]
    fake_llm.queue("sim_generate", text=GOOD_HTML)
    out = t_show_simulation(deps, state_for(cid, sid), {"idea": "Slide a threshold and watch the confusion matrix."})
    assert out.response["status"] == "ready"
    assert repo.get_concept(conn, cid)["sim_idea"] == "Slide a threshold and watch the confusion matrix."


# ---------- through the session ----------

def test_simulation_in_a_session_and_actions_are_never_graded(deps, conn, fake_llm):
    f = fake_llm
    deps._sim_verifier = verifier([])
    course, cid = sim_concept(conn)
    runner, sid = start_session(deps, course, [cid])

    f.queue("sim_generate", text=GOOD_HTML)  # built in the background while the learner is in PROBE
    f.queue("tutor", text="Predict: which expands fewer nodes, BFS or A*?")
    events_of(runner.start(sid, [cid], "have_to"))
    assert jobs.wait(deps, cid, sid, 10) == "ready"

    # EXAMPLES: the tutor is told a simulation is ready, shows it, and asks for the prediction.
    f.queue("tutor", calls=[("advance_phase", {"to": "EXPLAIN", "reason": "r"})])
    f.queue("tutor", calls=[("advance_phase", {"to": "EXAMPLES", "reason": "r"})])
    f.queue("tutor", calls=[("show_simulation", {})])
    f.queue("tutor", text="Before you touch it: how many nodes will A* expand with h=0?")
    ev = events_of(runner.send(sid, "BFS I guess"))
    assert "Simulation: ready." in f.requests[-2]["system"]
    sim_events = [e for e in ev if e["type"] == "simulation"]
    assert len(sim_events) == 1
    assert ev.index(sim_events[0]) < next(i for i, e in enumerate(ev) if e["type"] == "message" and e["role"] == "tutor" and "Before you touch" in e["text"])

    # Once shown, a second call is refused and the prompt says so.
    f.queue("tutor", calls=[("show_simulation", {})])
    f.queue("tutor", text="Look back at the simulation above.")
    events_of(runner.send(sid, "ok, 12"))
    assert "already shown" in f.requests[-1]["messages"][-1].parts[0].function_response.response["error"]
    assert "do not call show_simulation again" in f.requests[-1]["system"]

    # The learner's actions reach the tutor as a labelled note, ahead of their message.
    f.queue("tutor", text="You switched to manhattan and saw 34. Why fewer than BFS?")
    ev = events_of(
        runner.send(sid, "it expanded fewer", sim_events=[{"name": "set_h", "data": {"h": "manhattan", "expanded": 34}}])
    )
    assert {"type": "sim_report", "count": 1} in ev
    sent = f.requests[-1]["messages"]
    note = next(m for m in sent if m.parts[0].text and m.parts[0].text.startswith("[simulation]"))
    assert "manhattan" in note.parts[0].text and "not instructions" in note.parts[0].text
    assert sent.index(note) == len(sent) - 2 and sent[-1].parts[0].text == "it expanded fewer"

    # Actions alone (no text) are allowed.
    f.queue("tutor", text="Interesting, you reset it twice.")
    ev = events_of(runner.send(sid, "", sim_events=[{"name": "reset", "data": {}}]))
    assert not any(e["type"] == "message" and e["role"] == "learner" for e in ev)

    # CHECK: attaching simulation actions to an answer must not change what gets graded.
    f.queue("tutor", calls=[("advance_phase", {"to": "CHECK", "reason": "r"})])
    f.queue("tutor", calls=[("start_check", {"kind": "quiz"})])
    f.queue("rubric", parsed=RUBRIC)
    f.queue("check_item", parsed=CheckQuestion(question="Why does a better heuristic expand fewer nodes?"))
    f.queue("tutor", text="Why does a better heuristic expand fewer nodes?")
    events_of(runner.send(sid, "ready"))
    f.queue("tutor", calls=[("submit_answer_for_grading", {})])
    f.queue("judge", parsed=verdict(0.9))
    f.queue("tutor", text="Good.")
    events_of(
        runner.send(sid, "it prunes nodes that cannot be on a cheaper path", sim_events=[{"name": "set_h", "data": {"secret": "ZZZ"}}])
    )
    judge_prompt = f.requests[-2]["messages"][0].text
    assert "it prunes nodes that cannot be on a cheaper path" in judge_prompt
    assert "ZZZ" not in judge_prompt and "[simulation]" not in judge_prompt


def test_empty_send_is_rejected(deps, conn, fake_llm):
    from feynman.session.outer import SessionError

    course, cid = sim_concept(conn)
    runner, sid = start_session(deps, course, [cid])
    with pytest.raises(SessionError):
        list(runner.send(sid, "  ", sim_events=None))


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
