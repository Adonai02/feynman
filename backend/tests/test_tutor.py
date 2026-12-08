from feynman.checks.generate import CheckQuestion, Rubric
from feynman.checks.judge import JudgeVerdict
from feynman.db import repo
from feynman.session.outer import SessionRunner

from .conftest import make_concept, make_course

RUBRIC = Rubric(key_ideas=["idea 1", "idea 2"], misconceptions=["wrong belief"])


def verdict(score, failure_type=None):
    return JudgeVerdict(
        score=score,
        rubric_hits=["idea 1"] if score > 0.5 else [],
        failure_type=failure_type,
        error_description=None if failure_type is None else "mixed up g and h",
        feedback_for_tutor="feedback",
    )


def events_of(gen):
    return list(gen)


def types(events):
    return [e["type"] for e in events]


def setup_course(conn, exam_date="2026-12-01"):
    course = make_course(conn, exam_date=exam_date)
    bfs = make_concept(conn, course, "BFS")
    dij = make_concept(conn, course, "Dijkstra", prereqs=[bfs])
    return course, bfs, dij


def start_session(deps, course, concept_ids, mode="have_to"):
    runner = SessionRunner(deps)
    sid = runner.create(course, {"mode": mode, "items": []})
    return runner, sid


def test_full_concept_run_enforces_rules(deps, conn, fake_llm):
    course, bfs, dij = setup_course(conn)
    runner, sid = start_session(deps, course, [dij])
    f = fake_llm

    # --- PREREQ_CHECK: BFS is unseen, so the run starts with a diagnostic.
    f.queue("tutor", calls=[("start_check", {"kind": "diagnostic", "prereq_id": bfs})])
    f.queue("rubric", parsed=RUBRIC)
    f.queue("check_item", parsed=CheckQuestion(question="What order does BFS visit vertices in?"))
    f.queue("tutor", text="Quick background check: What order does BFS visit vertices in?")
    ev = events_of(runner.start(sid, [dij], "have_to"))
    assert ev[0]["type"] == "concept_started" and ev[0]["phase"] == "PREREQ_CHECK"
    assert "check_started" in types(ev)
    assert ev[-1]["type"] == "awaiting_learner"

    # Learner answers; the diagnostic passes and BFS becomes passed_once.
    f.queue("tutor", calls=[("submit_answer_for_grading", {})])
    f.queue("judge", parsed=verdict(0.9))
    f.queue("tutor", calls=[("advance_phase", {"to": "PROBE", "reason": "prereqs ok"})])
    f.queue("tutor", text="Predict: what happens if an edge has a negative weight?")
    ev = events_of(runner.send(sid, "In order of distance from the start, layer by layer."))
    judge_prompt = f.requests[-3]["messages"][0].text
    assert "In order of distance from the start, layer by layer." in judge_prompt  # graded verbatim
    assert repo.get_state(conn, bfs)["mastery"] == "passed_once"
    assert {"type": "phase", "phase": "PROBE", "reason": "prereqs ok"} in ev

    # "Makes sense" changes nothing; illegal jump to FORMAL is refused by code.
    f.queue("tutor", calls=[("advance_phase", {"to": "FORMAL", "reason": "learner gets it"})])
    f.queue("tutor", text="Show me: explain why in your own words.")
    events_of(runner.send(sid, "that makes sense, I understand"))
    tool_reply = f.requests[-1]["messages"][-1].parts[0].function_response.response
    assert tool_reply["ok"] is False and "Cannot go from PROBE to FORMAL" in tool_reply["error"]
    assert repo.get_state(conn, dij)["mastery"] == "unseen"

    # Walk to CHECK and fail twice -> DIAGNOSE, concept becomes learning.
    f.queue("tutor", calls=[("advance_phase", {"to": "EXPLAIN", "reason": "r"})])
    f.queue("tutor", calls=[("advance_phase", {"to": "EXAMPLES", "reason": "r"})])
    f.queue("tutor", calls=[("advance_phase", {"to": "CHECK", "reason": "r"})])
    f.queue("tutor", calls=[("start_check", {"kind": "quiz"})])
    f.queue("rubric", parsed=RUBRIC)
    f.queue("check_item", parsed=CheckQuestion(question="Why does Dijkstra need non-negative weights?"))
    f.queue("tutor", text="Why does Dijkstra need non-negative weights?")
    events_of(runner.send(sid, "ok go on"))
    assert runner.tutor_state(sid)["phase"] == "CHECK"

    # Leaving CHECK with an open question is refused.
    f.queue("tutor", calls=[("advance_phase", {"to": "FORMAL", "reason": "skip"})])
    f.queue("tutor", text="Please answer the question first.")
    events_of(runner.send(sid, "can we skip this?"))
    assert "still open" in f.requests[-1]["messages"][-1].parts[0].function_response.response["error"]

    f.queue("tutor", calls=[("submit_answer_for_grading", {})])
    f.queue("judge", parsed=verdict(0.2, "wrong_model"))
    f.queue("tutor", text="Not quite. Hint: think about what extraction assumes. Try again.")
    ev = events_of(runner.send(sid, "because it is faster"))
    result = next(e for e in ev if e["type"] == "check_result")
    assert result["final"] is False and result["mastery"] is None
    assert repo.get_state(conn, dij)["mastery"] == "unseen"  # attempt 1 is not a resolution

    f.queue("tutor", calls=[("submit_answer_for_grading", {})])
    f.queue("judge", parsed=verdict(0.3, "wrong_model"))
    f.queue("tutor", text="Here is a worked example... explain step 1 to me.")
    ev = events_of(runner.send(sid, "because negative numbers are bad"))
    result = next(e for e in ev if e["type"] == "check_result")
    assert result["final"] is True and result["mastery"] == "learning"
    assert {"type": "phase", "phase": "DIAGNOSE", "reason": "check failed twice"} in ev
    assert runner.tutor_state(sid)["phase"] == "DIAGNOSE"
    # The second judge call only saw the second answer.
    assert "because it is faster" not in f.requests[-3]["messages"][0].text
    log = conn.execute("SELECT failure_type, response, resolved FROM router_log WHERE concept_id = ?", (dij,)).fetchall()
    assert [tuple(r) for r in log] == [("wrong_model", "alternative_explanation", 0), ("wrong_model", "alternative_explanation", None)]

    # New check passes -> passed_once; router log resolved; DONE refused until FORMAL.
    f.queue("tutor", calls=[("advance_phase", {"to": "CHECK", "reason": "retry"})])
    f.queue("tutor", calls=[("start_check", {"kind": "quiz"})])
    f.queue("check_item", parsed=CheckQuestion(question="What breaks in the proof with a negative edge?"))
    f.queue("tutor", text="What breaks in the proof with a negative edge?")
    events_of(runner.send(sid, "step 1 extracts the min vertex"))

    f.queue("tutor", calls=[("submit_answer_for_grading", {})])
    f.queue("judge", parsed=verdict(0.85))
    f.queue("tutor", calls=[("advance_phase", {"to": "DONE", "reason": "passed"})])
    f.queue("tutor", calls=[("advance_phase", {"to": "FORMAL", "reason": "required"})])
    f.queue("tutor", text="Now the formal proof sketch...")
    events_of(runner.send(sid, "a closed vertex could later get a cheaper path through the negative edge"))
    assert "FORMAL" in f.requests[-2]["messages"][-1].parts[0].function_response.response.get("error", "")
    assert repo.get_state(conn, dij)["mastery"] == "passed_once"
    assert conn.execute(
        "SELECT resolved FROM router_log WHERE concept_id = ? ORDER BY id DESC LIMIT 1", (dij,)
    ).fetchone()[0] == 1

    f.queue("tutor", calls=[("advance_phase", {"to": "DONE", "reason": "formal done"})])
    f.queue("tutor", text="Great work today.")
    ev = events_of(runner.send(sid, "the induction hypothesis fails"))
    assert types(ev)[-2:] == ["concept_done", "session_done"]
    assert ev[-2]["mastery"] == "passed_once"
    assert repo.get_session(conn, sid)["ended_at"] is not None
    assert f.pending("tutor") == 0


def test_worked_example_entry_when_prereq_is_learning(deps, conn, fake_llm):
    course, bfs, dij = setup_course(conn)
    conn.execute("UPDATE concept_state SET mastery = 'learning' WHERE concept_id = ?", (bfs,))
    conn.commit()
    runner, sid = start_session(deps, course, [dij])
    fake_llm.queue("tutor", text="Let's walk through a worked example together.")
    ev = events_of(runner.start(sid, [dij], "have_to"))
    assert ev[0]["style"] == "worked_example" and ev[0]["phase"] == "EXAMPLES"


def test_submit_without_answer_is_refused(deps, conn, fake_llm):
    course, bfs, dij = setup_course(conn)
    conn.execute("UPDATE concept_state SET mastery = 'passed_once' WHERE concept_id = ?", (bfs,))
    conn.commit()
    runner, sid = start_session(deps, course, [dij])
    f = fake_llm
    f.queue("tutor", calls=[("advance_phase", {"to": "EXPLAIN", "reason": "r"})])
    f.queue("tutor", calls=[("advance_phase", {"to": "EXAMPLES", "reason": "r"})])
    f.queue("tutor", calls=[("advance_phase", {"to": "CHECK", "reason": "r"})])
    f.queue("tutor", calls=[("start_check", {"kind": "quiz"}), ("submit_answer_for_grading", {})])
    f.queue("rubric", parsed=RUBRIC)
    f.queue("check_item", parsed=CheckQuestion(question="Q?"))
    f.queue("tutor", text="Q?")
    ev = events_of(runner.start(sid, [dij], "have_to"))
    assert ev[0]["style"] == "socratic"
    responses = [p.function_response.response for p in f.requests[-1]["messages"][-1].parts]
    assert responses[1] == {"error": "The learner has not answered yet. Wait for their reply."}
    assert f.pending("judge") == 0 and not any(r["purpose"] == "judge" for r in f.requests)


def test_llm_failure_is_retryable(deps, conn, fake_llm):
    course, bfs, dij = setup_course(conn)
    conn.execute("UPDATE concept_state SET mastery = 'passed_once' WHERE concept_id = ?", (bfs,))
    conn.commit()
    runner, sid = start_session(deps, course, [dij])
    fake_llm.queue("tutor", text="Predict something.")
    events_of(runner.start(sid, [dij], "have_to"))
    # No scripted reply -> the FakeLLM raises -> error event, then retry works.
    ev = events_of(runner.send(sid, "my guess"))
    assert ev[-1]["type"] == "error" and ev[-1]["retryable"]
    assert runner.tutor_state(sid)["can_retry"]
    fake_llm.queue("tutor", text="Interesting guess. Why?")
    ev = events_of(runner.retry(sid))
    assert [e["type"] for e in ev] == ["message", "awaiting_learner"]


def test_llm_calls_are_scoped_to_session_and_concept(deps, conn, fake_llm, monkeypatch):
    from feynman.llm import scope

    course, bfs, dij = setup_course(conn)
    runner, sid = start_session(deps, course, [dij])
    seen = []
    generate = fake_llm.generate

    def recording(**kw):
        seen.append((kw["purpose"], scope.current()))
        return generate(**kw)

    monkeypatch.setattr(fake_llm, "generate", recording)
    fake_llm.queue("tutor", calls=[("start_check", {"kind": "diagnostic", "prereq_id": bfs})])
    fake_llm.queue("rubric", parsed=RUBRIC)
    fake_llm.queue("check_item", parsed=CheckQuestion(question="What order does BFS visit vertices in?"))
    fake_llm.queue("tutor", text="Quick background check.")
    events_of(runner.start(sid, [dij], "have_to"))

    # The tutor node and the tools it runs (rubric, check question) are both tagged.
    assert [p for p, _ in seen] == ["tutor", "rubric", "check_item", "tutor"]
    assert all(s == {"session_id": sid, "concept_id": dij} for _, s in seen)
    assert scope.current() == {"session_id": None, "concept_id": None}


def test_starting_a_session_closes_open_ones_in_the_same_course(deps, conn, fake_llm):
    course, bfs, dij = setup_course(conn)
    other = make_course(conn, name="ADL")
    other_concept = make_concept(conn, other, "Attention")
    conn.execute("UPDATE concept_state SET mastery = 'learning' WHERE concept_id = ?", (bfs,))
    conn.commit()

    runner, first = start_session(deps, course, [dij])
    fake_llm.queue("tutor", text="Worked example.")
    events_of(runner.start(first, [dij], "have_to"))
    other_sid = runner.create(other, {"mode": "want_to", "items": []})
    fake_llm.queue("tutor", text="Let's start.")
    events_of(runner.start(other_sid, [other_concept], "want_to"))

    second = runner.create(course, {"mode": "have_to", "items": []})
    fake_llm.queue("tutor", text="Worked example again.")
    events_of(runner.start(second, [dij], "have_to"))

    closed = repo.get_session(conn, first)
    last_tutor_event = [e for e in repo.list_events(conn, first) if e["type"] == "message"][-1]
    assert closed["ended_at"] == last_tutor_event["created_at"]
    assert repo.list_events(conn, first)[-1]["payload"] == {"reason": f"superseded by session {second}"}
    assert repo.get_session(conn, second)["ended_at"] is None
    assert repo.get_session(conn, other_sid)["ended_at"] is None


def test_review_opens_with_a_check_and_finishes_on_a_pass(deps, conn, fake_llm):
    """A concept passed before is reviewed by recalling it: no probe, no explanation, no formal step."""
    course, bfs, dij = setup_course(conn)
    conn.execute("UPDATE concept_state SET mastery = 'passed_once' WHERE concept_id IN (?, ?)", (bfs, dij))
    conn.commit()
    runner, sid = start_session(deps, course, [dij])
    f = fake_llm

    f.queue("tutor", calls=[("start_check", {"kind": "quiz"})])
    f.queue("rubric", parsed=RUBRIC)
    f.queue("check_item", parsed=CheckQuestion(question="Why non-negative weights?"))
    f.queue("tutor", text="Review from memory: why non-negative weights?")
    ev = events_of(runner.start(sid, [dij], "have_to"))
    assert ev[0]["phase"] == "CHECK" and ev[0]["review"] is True
    assert "spaced review" in f.requests[0]["system"]

    f.queue("tutor", calls=[("submit_answer_for_grading", {})])
    f.queue("judge", parsed=verdict(0.9))
    f.queue("tutor", calls=[("advance_phase", {"to": "DONE", "reason": "review passed"})])
    f.queue("tutor", text="Right: a closed vertex could get cheaper later.")
    ev = events_of(runner.send(sid, "a closed vertex could later get a cheaper path"))
    grading = f.requests[-2]["messages"][-1].parts[0].function_response.response
    assert "do not re-teach" in grading["instruction"]
    assert types(ev)[-2:] == ["concept_done", "session_done"]  # DONE allowed without FORMAL in a review


def test_a_concept_that_only_failed_a_background_diagnostic_still_gets_the_lesson(deps, conn, fake_llm):
    from feynman.session.outer import is_review

    from .conftest import insert_final_check, make_session

    course, bfs, dij = setup_course(conn)
    other = make_session(conn, course)
    insert_final_check(conn, bfs, other, passed=False, kind="diagnostic")
    conn.execute("UPDATE concept_state SET mastery = 'learning' WHERE concept_id = ?", (bfs,))
    conn.commit()
    assert is_review(conn, repo.get_concept(conn, bfs)) is False  # never taught

    insert_final_check(conn, bfs, other, passed=False, kind="quiz")
    assert is_review(conn, repo.get_concept(conn, bfs)) is True  # taught and failed: recall first, then repair


def test_pacing_tells_the_tutor_to_move_on_when_a_phase_runs_long(deps, conn, fake_llm):
    course, bfs, dij = setup_course(conn)
    conn.execute("UPDATE concept_state SET mastery = 'passed_once' WHERE concept_id = ?", (bfs,))
    conn.commit()
    runner, sid = start_session(deps, course, [dij])
    f = fake_llm
    f.queue("tutor", text="Predict: what happens with a negative edge?")
    events_of(runner.start(sid, [dij], "have_to"))
    assert "Pacing:" not in f.requests[-1]["system"]

    # Have-to mode gives the probe one reply; after it the tutor is told to advance.
    f.queue("tutor", calls=[("advance_phase", {"to": "EXPLAIN", "reason": "probe done"})])
    f.queue("tutor", text="Here is the idea...")
    events_of(runner.send(sid, "it breaks, I think"))
    probe_turn, explain_turn = f.requests[-2]["system"], f.requests[-1]["system"]
    assert "Pacing: the learner has replied 1 times in this phase (budget 1)" in probe_turn
    assert "advance_phase(to='EXPLAIN')" in probe_turn
    assert "Pacing:" not in explain_turn  # the count restarts with the new phase


def test_grading_scores_per_key_idea_and_carries_confidence_and_reference(deps, conn, fake_llm):
    """The score comes from the judge's idea-by-idea decisions, the reference answer reaches the judge,
    and what the learner said about their confidence changes the feedback and the schedule."""
    from feynman.checks.judge import IdeaVerdict

    course, bfs, dij = setup_course(conn)
    conn.execute("UPDATE concept_state SET mastery = 'passed_once', spaced_passes = 1 WHERE concept_id IN (?, ?)", (bfs, dij))
    conn.commit()
    runner, sid = start_session(deps, course, [dij])
    f = fake_llm

    f.queue("tutor", calls=[("start_check", {"kind": "quiz"})])
    f.queue("rubric", parsed=RUBRIC)
    f.queue("check_item", parsed=CheckQuestion(question="Q1?", reference_answer="Because closed vertices are final."))
    f.queue("tutor", text="Q1?")
    events_of(runner.start(sid, [dij], "have_to"))
    assert "(none yet)" in next(r for r in f.requests if r["purpose"] == "check_item")["messages"][0].text

    # Both ideas shown, but the model's own `score` field says 0: code computes the score from the ideas.
    f.queue("tutor", calls=[("submit_answer_for_grading", {})])
    f.queue(
        "judge",
        parsed=JudgeVerdict(
            reasoning="Both ideas are present.",
            ideas=[IdeaVerdict(idea=1, evidence="closed is final", demonstrated=True), IdeaVerdict(idea=2, demonstrated=True)],
            score=0.0,
        ),
    )
    f.queue("tutor", calls=[("advance_phase", {"to": "DONE", "reason": "ok"})])
    f.queue("tutor", text="Right, and here is why.")
    ev = events_of(runner.send(sid, "closed vertices are final", confidence="low"))
    judge_prompt = next(r for r in reversed(f.requests) if r["purpose"] == "judge")["messages"][0].text
    assert "Because closed vertices are final." in judge_prompt and "1. idea 1" in judge_prompt
    result = next(e for e in ev if e["type"] == "check_result")
    assert result["passed"] and result["score"] == 1.0 and result["confidence"] == "low"
    assert result["key_ideas"] == [{"idea": "idea 1", "shown": True}, {"idea": "idea 2", "shown": True}]
    assert (result["spaced_passes"], result["passes_needed"], result["counted"]) == (1, 3, False)  # the earlier pass has no date to be later than, so this one does not add
    grading = f.requests[-2]["messages"][-1].parts[0].function_response.response
    assert "right but unsure" in grading["instruction"]
    row = conn.execute("SELECT confidence, reference_answer, uncertain FROM checks WHERE concept_id = ?", (dij,)).fetchone()
    assert tuple(row) == ("low", "Because closed vertices are final.", 0)


def test_a_new_check_is_told_what_was_asked_before_and_first_attempt_hides_the_ideas(deps, conn, fake_llm):
    course, bfs, dij = setup_course(conn)
    conn.execute("UPDATE concept_state SET mastery = 'passed_once', spaced_passes = 1 WHERE concept_id IN (?, ?)", (bfs, dij))
    conn.commit()
    runner, sid = start_session(deps, course, [dij])
    f = fake_llm
    f.queue("tutor", calls=[("start_check", {"kind": "quiz"})])
    f.queue("rubric", parsed=RUBRIC)
    f.queue("check_item", parsed=CheckQuestion(question="Why non-negative weights?"))
    f.queue("tutor", text="Why non-negative weights?")
    events_of(runner.start(sid, [dij], "have_to"))

    f.queue("tutor", calls=[("submit_answer_for_grading", {})])
    f.queue("judge", parsed=verdict(0.65, "wrong_model"))
    f.queue("tutor", text="Not yet. Think about what closing a vertex assumes.")
    ev = events_of(runner.send(sid, "because it is faster", confidence="high"))
    result = next(e for e in ev if e["type"] == "check_result")
    assert result["final"] is False and result["key_ideas"] is None  # the list would give the answer away
    assert result["uncertain"] is True  # 0.65 is within 0.1 of the 0.7 pass mark

    f.queue("tutor", calls=[("submit_answer_for_grading", {})])
    f.queue("judge", parsed=verdict(0.2, "wrong_model"))
    f.queue("tutor", calls=[("advance_phase", {"to": "CHECK", "reason": "retest"}), ("start_check", {"kind": "quiz"})])
    f.queue("check_item", parsed=CheckQuestion(question="What if one edge were negative?"))
    f.queue("tutor", text="What if one edge were negative?")
    ev = events_of(runner.send(sid, "negative is bad", confidence="high"))
    grading = next(
        p.function_response.response
        for r in f.requests[-3:]
        for p in r["messages"][-1].parts
        if p.function_response and "attempt_no" in p.function_response.response
    )
    assert "sure and wrong" in grading["instruction"]
    asked = [r for r in f.requests if r["purpose"] == "check_item"][-1]["messages"][0].text
    assert "- Why non-negative weights?" in asked
