import json

import pymupdf
import pytest
from fastapi.testclient import TestClient

from feynman.api.main import app
from feynman.checks.generate import CheckQuestion, Rubric
from feynman.checks.judge import JudgeVerdict
from feynman.db import repo
from feynman.ingest.extract import DeckExtraction, ExtractedConcept, ExtractedQuestion, MergeItem, MergeResult
from feynman.llm.types import LLMResponse, Message, Source
from feynman.topics.open_topic import DraftConcept, TopicDraft

from .sim_fixtures import GOOD_HTML


@pytest.fixture
def client(deps):
    with TestClient(app) as c:
        yield c


def make_pdf(pages: list[str], with_figure_on: int | None = None) -> bytes:
    doc = pymupdf.open()
    for i, text in enumerate(pages):
        page = doc.new_page()
        page.insert_text((72, 72), text.split("\n")[0], fontsize=20)
        y = 110
        for line in text.split("\n")[1:]:
            page.insert_text((72, y), line, fontsize=12)
            y += 18
        if with_figure_on == i:
            for k in range(12):
                page.draw_circle((150 + 30 * k, 400), 10)
    data = doc.tobytes()
    doc.close()
    return data


def sse_events(resp) -> list[dict]:
    return [json.loads(line[6:]) for line in resp.text.splitlines() if line.startswith("data: ")]


def describe_handler(request):
    return LLMResponse(message=Message.model_text("Twelve circles in a row representing graph vertices."))


def test_ingest_edit_study_flow(client, fake_llm, conn):
    f = fake_llm
    course = client.post("/api/courses", json={"name": "PSR", "exam_date": "2026-12-01"}).json()
    assert course["default_mode"] == "have_to"

    pdf = make_pdf(
        [
            "Search-Based Planning\nJoydeep Biswas",
            "Breadth-First Search\nEdges all have the same cost\nVertices explored in order of distance from start",
            "Dijkstra's Algorithm\nPriority queue on cost\nWhy is it important to have\nnon-negative weights for edges?",
        ],
        with_figure_on=2,
    )
    f.handle("describe", describe_handler)
    f.queue(
        "extract",
        parsed=DeckExtraction(
            concepts=[
                ExtractedConcept(name="BFS", summary="Uniform-cost exploration.", pages=[2]),
                ExtractedConcept(
                    name="Dijkstra", summary="Priority by cost.", pages=[3], prereqs=["BFS"], external_prereqs=["Priority queues"]
                ),
            ],
            questions=[ExtractedQuestion(page=3, question="Why non-negative?", concept="Dijkstra")],
        ),
    )
    r = client.post(
        f"/api/courses/{course['id']}/documents", files=[("files", ("w03-01 Search.pdf", pdf, "application/pdf"))]
    )
    assert r.status_code == 200, r.text
    docs = client.get(f"/api/courses/{course['id']}/documents").json()
    assert docs[0]["status"] == "ready", docs
    assert docs[0]["short_name"] == "w03-01" and docs[0]["page_count"] == 3

    concepts = client.get(f"/api/courses/{course['id']}/concepts").json()
    assert [c["name"] for c in concepts] == ["BFS", "Dijkstra"]
    dij = concepts[1]
    assert dij["pages"][0]["label"] == "[w03-01 p.3]"
    assert dij["external_prereqs"] == ["Priority queues"]
    assert dij["harvested_questions"] == ["Why is it important to have non-negative weights for edges?"]

    page = client.get(f"/api/pages/{dij['pages'][0]['id']}").json()
    assert page["figure_description"].startswith("Twelve circles")
    assert client.get(page["image_url"]).headers["content-type"] == "image/png"
    hit = client.get(f"/api/courses/{course['id']}/pages/lookup", params={"short_name": "w03-01", "page_no": 2})
    assert hit.json()["page_no"] == 2

    # Learner edits: rename, add a concept, drop the external prereq, accept.
    bfs = concepts[0]
    body = {
        "accept": True,
        "concepts": [
            {"key": str(bfs["id"]), "name": "Breadth-first search", "summary": bfs["summary"]},
            {"key": "new-1", "name": "Relaxation", "summary": "Edit only if better.", "prereq_keys": [str(bfs["id"])]},
            {"key": str(dij["id"]), "name": "Dijkstra", "summary": dij["summary"], "prereq_keys": ["new-1"]},
        ],
    }
    edited = client.put(f"/api/courses/{course['id']}/concepts", json=body).json()
    assert [c["name"] for c in edited] == ["Breadth-first search", "Relaxation", "Dijkstra"]
    assert all(c["reviewed_by_learner"] for c in edited)
    cyc = dict(body)
    cyc["concepts"] = [dict(body["concepts"][0], prereq_keys=[str(dij["id"])]), *body["concepts"][1:]]
    assert client.put(f"/api/courses/{course['id']}/concepts", json=cyc).status_code == 400

    # Plan and study one concept with all prerequisites already passed.
    conn.execute("UPDATE concept_state SET mastery = 'passed_once' WHERE concept_id != ?", (dij["id"],))
    conn.commit()
    planned = client.post(f"/api/courses/{course['id']}/sessions", json={"minutes": 30}).json()
    assert dij["id"] in [i["concept_id"] for i in planned["proposal"]["items"]]
    sid = planned["session_id"]

    f.queue("tutor", text="Before I explain: predict what Dijkstra does with a negative edge.")
    r = client.post(f"/api/sessions/{sid}/start", json={"concept_ids": [dij["id"]], "mode": "have_to"})
    ev = sse_events(r)
    assert [e["type"] for e in ev] == ["concept_started", "message", "awaiting_learner", "end"]
    assert ev[0]["style"] == "socratic"

    # The course lists it as open, so the UI can offer to resume it.
    listed = client.get(f"/api/courses/{course['id']}/sessions").json()
    assert listed[0]["id"] == sid and listed[0]["ended_at"] is None
    assert listed[0]["concepts"] == ["Dijkstra"] and listed[0]["current_index"] == 0
    assert listed[0]["last_event_at"] is not None

    # Starting twice is a 400, not a broken stream.
    assert client.post(f"/api/sessions/{sid}/start", json={"concept_ids": [dij["id"]], "mode": "have_to"}).status_code == 400

    # Side chat answers without touching the lesson or mastery.
    f.queue("sidechat", calls=[("search_course", {"query": "breadth first search"})])
    f.queue("sidechat", text="BFS explores layer by layer [w03-01 p.2].")
    ev = sse_events(client.post(f"/api/sessions/{sid}/sidechat", json={"text": "remind me what BFS does?"}))
    assert ev[-2]["text"].startswith("BFS explores")
    tool_reply = f.requests[-1]["messages"][-1].parts[0].function_response.response
    assert tool_reply["results"][0]["cite_as"] == "[w03-01 p.2]"
    assert "start_check" not in f.requests[-1]["tools"] and "submit_answer_for_grading" not in f.requests[-1]["tools"]
    assert {e.get("thread") for e in ev if e["type"] != "end"} == {1}
    session = client.get(f"/api/sessions/{sid}").json()
    assert session["tutor"]["phase"] == "PROBE" and session["tutor"]["awaiting_learner"]
    assert session["tutor"]["open_check"] is None

    # No thread starts a new one with its own history; passing a thread continues it.
    f.queue("sidechat", text="UCS is Dijkstra that stops at the goal.")
    ev = sse_events(client.post(f"/api/sessions/{sid}/sidechat", json={"text": "Dijkstra vs UCS?"}))
    assert {e.get("thread") for e in ev if e["type"] != "end"} == {2}
    assert len(f.requests[-1]["messages"]) == 1
    f.queue("sidechat", text="Yes, layer by layer.")
    ev = sse_events(client.post(f"/api/sessions/{sid}/sidechat", json={"text": "so BFS is layers?", "thread": 1}))
    assert {e.get("thread") for e in ev if e["type"] != "end"} == {1}
    assert len(f.requests[-1]["messages"]) > 1
    assert "Dijkstra vs UCS?" not in json.dumps([m.model_dump() for m in f.requests[-1]["messages"]])

    # Jump to a check and pass it; then override the grade.
    for to in ("EXPLAIN", "EXAMPLES", "CHECK"):
        f.queue("tutor", calls=[("advance_phase", {"to": to, "reason": "r"})])
    f.queue("tutor", calls=[("start_check", {"kind": "quiz"})])
    f.queue("rubric", parsed=Rubric(key_ideas=["closed vertices are final"], misconceptions=[]))
    f.queue("check_item", parsed=CheckQuestion(question="Why must weights be non-negative?"))
    f.queue("tutor", text="Why must weights be non-negative?")
    sse_events(client.post(f"/api/sessions/{sid}/messages", json={"text": "it would loop forever"}))

    # While the check is open, side chat is paused (it could hand over the answer).
    open_check = client.get(f"/api/sessions/{sid}").json()["tutor"]["open_check"]
    assert open_check == {"kind": "quiz", "concept": "Dijkstra", "attempts": 0}
    r = client.post(f"/api/sessions/{sid}/sidechat", json={"text": "what's the answer?"})
    assert r.status_code == 409

    f.queue("tutor", calls=[("submit_answer_for_grading", {})])
    f.queue("judge", parsed=JudgeVerdict(score=0.8, feedback_for_tutor="good"))
    f.queue("tutor", text="Correct. Now the formal argument...")
    ev = sse_events(
        client.post(f"/api/sessions/{sid}/messages", json={"text": "a closed vertex could get cheaper later"})
    )
    result = next(e for e in ev if e["type"] == "check_result")
    assert result["passed"] and result["mastery"] == "passed_once"
    assert client.get(f"/api/sessions/{sid}").json()["tutor"]["open_check"] is None

    o = client.post(f"/api/checks/{result['check_id']}/override", json={"passed": False, "reason": "I guessed"})
    assert o.json()["mastery"] == "learning"

    prog = client.get(f"/api/courses/{course['id']}/progress").json()
    assert next(c for c in prog["concepts"] if c["id"] == dij["id"])["mastery"] == "learning"

    # Events persisted for reload.
    session = client.get(f"/api/sessions/{sid}").json()
    channels = {e["channel"] for e in session["events"]}
    assert channels == {"main", "side"}

    assert client.post(f"/api/sessions/{sid}/end").json()["ended_at"]
    assert client.post(f"/api/sessions/{sid}/messages", json={"text": "hello"}).status_code == 400


def test_second_deck_merges_into_existing_concepts(client, fake_llm):
    f = fake_llm
    course = client.post("/api/courses", json={"name": "PSR"}).json()
    f.handle("describe", lambda r: LLMResponse(message=Message.model_text("NO_FIGURE")))
    f.queue("extract", parsed=DeckExtraction(concepts=[ExtractedConcept(name="A*", summary="g+h", pages=[2])]))
    pdf1 = make_pdf(["Title", "A* search\npriority = cost + heuristic\nmore text to make this page long enough " * 3])
    client.post(f"/api/courses/{course['id']}/documents", files=[("files", ("w03-01 a.pdf", pdf1, "application/pdf"))])
    a_star = client.get(f"/api/courses/{course['id']}/concepts").json()[0]

    f.queue(
        "extract",
        parsed=DeckExtraction(
            concepts=[
                ExtractedConcept(name="A* search", summary="same", pages=[1]),
                ExtractedConcept(name="Tie-breaking", summary="prefer larger g", pages=[2], prereqs=["A* search"]),
            ]
        ),
    )
    f.queue(
        "merge",
        parsed=MergeResult(
            items=[
                MergeItem(new_name="A* search", same_as_id=a_star["id"]),
                MergeItem(new_name="Tie-breaking", same_as_id=None),
            ]
        ),
    )
    pdf2 = make_pdf(["A* recap\n" + "recap text " * 20, "Tie-Breaking\n" + "prefer the larger cost so far " * 8])
    client.post(f"/api/courses/{course['id']}/documents", files=[("files", ("w03-02 b.pdf", pdf2, "application/pdf"))])
    concepts = client.get(f"/api/courses/{course['id']}/concepts").json()
    assert [c["name"] for c in concepts] == ["A*", "Tie-breaking"]
    assert sorted(p["label"] for p in concepts[0]["pages"]) == ["[w03-01 p.2]", "[w03-02 p.1]"]
    assert concepts[1]["prereq_ids"] == [a_star["id"]]


def test_failed_ingestion_is_reported_and_retryable(client, fake_llm):
    course = client.post("/api/courses", json={"name": "PSR"}).json()
    fake_llm.handle("describe", lambda r: LLMResponse(message=Message.model_text("NO_FIGURE")))
    # No extract response scripted -> extraction fails.
    pdf = make_pdf(["Title only"])
    client.post(f"/api/courses/{course['id']}/documents", files=[("files", ("x.pdf", pdf, "application/pdf"))])
    doc = client.get(f"/api/courses/{course['id']}/documents").json()[0]
    assert doc["status"] == "failed" and "no scripted response" in doc["error"]
    fake_llm.queue("extract", parsed=DeckExtraction(concepts=[ExtractedConcept(name="X", summary="x", pages=[1])]))
    assert client.post(f"/api/documents/{doc['id']}/retry").status_code == 200
    assert client.get(f"/api/courses/{course['id']}/documents").json()[0]["status"] == "ready"


def test_rejects_non_pdf(client):
    course = client.post("/api/courses", json={"name": "PSR"}).json()
    r = client.post(f"/api/courses/{course['id']}/documents", files=[("files", ("x.pdf", b"hello", "application/pdf"))])
    assert r.status_code == 400


def test_open_topic_creates_editable_concepts(client, fake_llm):
    fake_llm.queue(
        "search_web",
        text="Start with wave-particle duality, then the wavefunction...",
        sources=[Source(url="https://example.edu/qm", title="QM notes")],
    )
    fake_llm.queue(
        "topic_draft",
        parsed=TopicDraft(
            title="Quantum mechanics basics",
            concepts=[
                DraftConcept(name="Wave-particle duality", summary="...", source_urls=["https://example.edu/qm"]),
                DraftConcept(name="Wavefunction", summary="...", prereqs=["Wave-particle duality"]),
            ],
        ),
    )
    course = client.post("/api/topics", json={"request": "explain quantum mechanics to me"}).json()
    assert course["default_mode"] == "want_to" and not course["has_materials"]
    concepts = client.get(f"/api/courses/{course['id']}/concepts").json()
    assert [c["name"] for c in concepts] == ["Wave-particle duality", "Wavefunction"]
    assert concepts[0]["sources"][0]["url"] == "https://example.edu/qm"
    assert concepts[1]["prereq_ids"] == [concepts[0]["id"]]
    assert not any(c["reviewed_by_learner"] for c in concepts)


def test_course_validation(client):
    assert client.post("/api/courses", json={"name": "X", "exam_date": "not-a-date"}).status_code == 422
    assert client.post("/api/courses", json={"name": "X", "default_mode": "maybe"}).status_code == 422
    c = client.post("/api/courses", json={"name": "X"}).json()
    assert c["default_mode"] == "want_to"
    assert client.patch(f"/api/courses/{c['id']}", json={"exam_date": "2026-12-01"}).json()["exam_date"] == "2026-12-01"


def test_sim_idea_flows_through_extraction_edits_and_the_html_endpoint(client, fake_llm, conn):
    f = fake_llm
    course = client.post("/api/courses", json={"name": "PSR"}).json()
    f.handle("describe", lambda r: LLMResponse(message=Message.model_text("NO_FIGURE")))
    f.queue(
        "extract",
        parsed=DeckExtraction(
            concepts=[
                ExtractedConcept(name="A*", summary="g+h", pages=[2], sim_idea="Grid with a heuristic picker."),
                ExtractedConcept(name="Definitions", summary="Terms", pages=[2]),
            ]
        ),
    )
    pdf = make_pdf(["Title", "A* search\npriority = cost + heuristic\nmore text to make this page long enough " * 3])
    client.post(f"/api/courses/{course['id']}/documents", files=[("files", ("w03-01 a.pdf", pdf, "application/pdf"))])
    a_star, definitions = client.get(f"/api/courses/{course['id']}/concepts").json()
    assert a_star["sim_idea"] == "Grid with a heuristic picker." and a_star["sim_status"] == "none"
    assert definitions["sim_idea"] is None

    def put(entries):
        return client.put(f"/api/courses/{course['id']}/concepts", json={"concepts": entries}).json()

    base = [{"key": str(c["id"]), "name": c["name"], "summary": c["summary"]} for c in (a_star, definitions)]
    kept = put(base)  # a client that does not send sim_idea must not wipe it
    assert kept[0]["sim_idea"] == "Grid with a heuristic picker."
    edited = put([{**base[0], "sim_idea": "  Sliders for g and h.  "}, {**base[1], "sim_idea": None}])
    assert edited[0]["sim_idea"] == "Sliders for g and h." and edited[1]["sim_idea"] is None
    added = put([*base, {"key": "new-1", "name": "Tie-breaking", "sim_idea": "Pick a tie-break rule."}])
    assert added[2]["sim_idea"] == "Pick a tie-break rule."

    # Editing the idea discards the simulation built for the old one; leaving it alone keeps it.
    built = repo.insert_simulation(conn, a_star["id"], None)
    repo.finish_simulation(conn, built, "ready", GOOD_HTML, {"title": "t"}, [])
    same = [{**base[0], "sim_idea": "Sliders for g and h."}, base[1]]
    assert put(same)[0]["sim_status"] == "ready"
    assert put([{**base[0], "sim_idea": "A different idea."}, base[1]])[0]["sim_status"] == "none"

    assert client.get("/api/simulations/1/html").status_code == 404
    put([{**base[0], "sim_idea": "Sliders for g and h."}, base[1]])
    sim_id = repo.insert_simulation(conn, a_star["id"], None)
    repo.finish_simulation(conn, sim_id, "ready", GOOD_HTML, {"title": "t"}, [{"model": "m"}])
    page = client.get(f"/api/simulations/{sim_id}/html")
    assert page.status_code == 200 and page.text == GOOD_HTML
    assert "default-src 'none'" in page.headers["content-security-policy"]
    info = client.get(f"/api/concepts/{a_star['id']}/simulation").json()
    assert info["status"] == "ready" and info["sim_id"] == sim_id and info["meta"] == {"title": "t"}
    assert client.get(f"/api/courses/{course['id']}/concepts").json()[0]["sim_status"] == "ready"


def test_message_endpoint_accepts_simulation_events_and_rejects_empty(client, fake_llm, conn):
    course = client.post("/api/courses", json={"name": "PSR"}).json()
    sid = client.post(f"/api/courses/{course['id']}/sessions", json={}).json()["session_id"]
    for body in ({}, {"text": "  "}, {"text": "", "sim_events": []}, {"sim_events": [{"name": "x"}] * 51}):
        assert client.post(f"/api/sessions/{sid}/messages", json=body).status_code == 422, body
    big = [{"name": "drag", "data": {"blob": "x" * 25000}}]
    assert client.post(f"/api/sessions/{sid}/messages", json={"sim_events": big}).status_code == 422
    # Valid bodies get past validation (the session simply has not started).
    r = client.post(f"/api/sessions/{sid}/messages", json={"sim_events": [{"name": "reset", "data": {}}]})
    assert r.status_code == 400 and "not started" in r.json()["detail"]


def test_today_lists_what_is_due_and_what_is_new(client, conn):
    from .conftest import insert_final_check, make_concept, make_course, make_session

    course = make_course(conn, "PSR")
    seen = make_concept(conn, course, "BFS")
    make_concept(conn, course, "Dijkstra")
    session = make_session(conn, course)
    conn.execute("UPDATE sessions SET chosen_plan_json = ? WHERE id = ?", (json.dumps([{"concept_id": seen, "name": "BFS"}]), session))
    insert_final_check(conn, seen, session, passed=True)
    conn.execute(
        "UPDATE concept_state SET mastery = 'passed_once', due_at = '2020-01-01T00:00:00+00:00' WHERE concept_id = ?", (seen,)
    )
    conn.commit()

    rows = client.get("/api/today").json()
    assert len(rows) == 1
    row = rows[0]
    assert (row["due"], row["due_names"], row["new_ready"], row["next_new"]) == (1, ["BFS"], 1, "Dijkstra")
    assert row["resume"]["session_id"] == session and row["resume"]["concept"] == "BFS"
    assert row["last_check_at"]

    # A session left for days no longer takes the place of what is due.
    conn.execute("UPDATE sessions SET started_at = '2020-01-01T00:00:00+00:00' WHERE id = ?", (session,))
    conn.commit()
    assert client.get("/api/today").json()[0]["resume"] is None

    listed = client.get(f"/api/courses/{course}/sessions").json()
    assert (listed[0]["checks"], listed[0]["checks_passed"]) == (1, 1)


def test_delete_document_keeps_concepts_and_delete_course_removes_everything(client, fake_llm, conn, deps):
    course = client.post("/api/courses", json={"name": "PSR"}).json()
    fake_llm.handle("describe", describe_handler)
    fake_llm.queue(
        "extract",
        parsed=DeckExtraction(concepts=[ExtractedConcept(name="BFS", summary="s", pages=[1])], questions=[]),
    )
    pdf = make_pdf(["Breadth-First Search\nEdges all have the same cost and vertices are explored in order of distance"])
    client.post(f"/api/courses/{course['id']}/documents", files=[("files", ("w03-01 Search.pdf", pdf, "application/pdf"))])
    doc = client.get(f"/api/courses/{course['id']}/documents").json()[0]
    assert doc["status"] == "ready", doc
    assert (deps.settings.pages_dir / str(doc["id"])).exists()

    assert client.delete(f"/api/documents/{doc['id']}").status_code == 200
    assert client.get(f"/api/courses/{course['id']}/documents").json() == []
    assert not (deps.settings.pages_dir / str(doc["id"])).exists()
    assert conn.execute("SELECT COUNT(*) FROM pages_fts").fetchone()[0] == 0
    concepts = client.get(f"/api/courses/{course['id']}/concepts").json()
    assert [c["name"] for c in concepts] == ["BFS"] and concepts[0]["page_ids"] == []
    assert client.delete(f"/api/documents/{doc['id']}").status_code == 404

    assert client.delete(f"/api/courses/{course['id']}").status_code == 200
    assert client.get(f"/api/courses/{course['id']}").status_code == 404
    assert conn.execute("SELECT COUNT(*) FROM concepts").fetchone()[0] == 0
    assert client.get("/api/today").json() == []


def test_gemini_key_can_be_saved_from_the_app_unless_the_environment_sets_one(client, deps, tmp_path, fake_llm):
    from feynman.config import Settings
    from feynman.deps import Deps, set_deps

    # The default fixture has a key from the environment: the app must not replace it.
    assert client.get("/api/health").json()["gemini_key_source"] == "env"
    assert client.put("/api/settings/gemini-key", json={"key": "AIza-new-key-123"}).status_code == 409

    bare = Deps(settings=Settings(_env_file=None, feynman_data_dir=tmp_path / "bare", gemini_api_key=""), _llm=fake_llm)
    set_deps(bare)
    assert client.get("/api/health").json()["gemini_key_set"] is False
    r = client.put("/api/settings/gemini-key", json={"key": "  AIza-new-key-123  "})
    assert r.status_code == 200 and r.json()["gemini_key_source"] == "app"
    assert bare.gemini_api_key == "AIza-new-key-123"
    assert oct(bare.settings.key_path.stat().st_mode)[-3:] == "600"
    assert client.put("/api/settings/gemini-key", json={"key": "x"}).status_code == 422
