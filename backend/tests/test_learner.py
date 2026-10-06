from datetime import date, datetime, timedelta, timezone

import pytest
from fsrs import Rating

from feynman.db import repo
from feynman.learner.mastery import MasteryError, apply_check_result, apply_override
from feynman.learner.policy import DIAGNOSE_PREREQS, SOCRATIC, WORKED_EXAMPLE, promote_external_prereqs, teaching_style
from feynman.learner.scheduler import cap_due_for_exam, rating_for
from feynman.session.planner import propose_plan

from .conftest import insert_final_check, make_concept, make_course, make_session

DAY1 = datetime(2026, 10, 5, 15, 0, tzinfo=timezone.utc)
DAY2 = DAY1 + timedelta(days=1)


def mastery(conn, cid):
    return repo.get_state(conn, cid)["mastery"]


def test_first_pass_is_passed_once_not_mastered(conn):
    course = make_course(conn)
    c = make_concept(conn, course, "Dijkstra")
    s = make_session(conn, course)
    apply_check_result(conn, insert_final_check(conn, c, s, True), now=DAY1, fuzz=False)
    assert mastery(conn, c) == "passed_once"


def test_second_pass_same_session_does_not_master(conn):
    course = make_course(conn)
    c = make_concept(conn, course, "Dijkstra")
    s = make_session(conn, course)
    apply_check_result(conn, insert_final_check(conn, c, s, True), now=DAY1, fuzz=False)
    apply_check_result(conn, insert_final_check(conn, c, s, True), now=DAY1 + timedelta(hours=1), fuzz=False)
    assert mastery(conn, c) == "passed_once"


def test_second_pass_new_session_same_day_does_not_master(conn):
    course = make_course(conn)
    c = make_concept(conn, course, "Dijkstra")
    s1, s2 = make_session(conn, course), make_session(conn, course)
    apply_check_result(conn, insert_final_check(conn, c, s1, True), now=DAY1, fuzz=False)
    apply_check_result(conn, insert_final_check(conn, c, s2, True), now=DAY1 + timedelta(hours=2), fuzz=False)
    assert mastery(conn, c) == "passed_once"


def test_delayed_pass_in_later_session_masters(conn):
    course = make_course(conn)
    c = make_concept(conn, course, "Dijkstra")
    s1, s2 = make_session(conn, course), make_session(conn, course)
    apply_check_result(conn, insert_final_check(conn, c, s1, True), now=DAY1, fuzz=False)
    apply_check_result(conn, insert_final_check(conn, c, s2, True), now=DAY2, fuzz=False)
    assert mastery(conn, c) == "mastered"


def test_fail_lapses_to_learning(conn):
    course = make_course(conn)
    c = make_concept(conn, course, "Dijkstra")
    s1, s2 = make_session(conn, course), make_session(conn, course)
    apply_check_result(conn, insert_final_check(conn, c, s1, True), now=DAY1, fuzz=False)
    apply_check_result(conn, insert_final_check(conn, c, s2, False, attempt_no=2), now=DAY2, fuzz=False)
    state = repo.get_state(conn, c)
    assert state["mastery"] == "learning"
    assert state["passed_once_session_id"] is None


def test_non_final_check_cannot_change_mastery(conn):
    course = make_course(conn)
    c = make_concept(conn, course, "Dijkstra")
    s = make_session(conn, course)
    check = insert_final_check(conn, c, s, True)
    conn.execute("UPDATE checks SET final = 0 WHERE id = ?", (check,))
    with pytest.raises(MasteryError):
        apply_check_result(conn, check, now=DAY1)
    assert mastery(conn, c) == "unseen"


def test_override_reapplies_from_prior_state(conn):
    course = make_course(conn)
    c = make_concept(conn, course, "Dijkstra")
    s = make_session(conn, course)
    check = insert_final_check(conn, c, s, False, attempt_no=2)
    apply_check_result(conn, check, now=DAY1, fuzz=False)
    assert mastery(conn, c) == "learning"
    apply_override(conn, check, True, "judge missed my derivation", now=DAY1)
    assert mastery(conn, c) == "passed_once"
    apply_override(conn, check, False, "actually I was wrong", now=DAY1)
    assert mastery(conn, c) == "learning"


def test_only_latest_check_can_be_overridden(conn):
    course = make_course(conn)
    c = make_concept(conn, course, "Dijkstra")
    s = make_session(conn, course)
    first = insert_final_check(conn, c, s, False, attempt_no=2)
    apply_check_result(conn, first, now=DAY1)
    apply_check_result(conn, insert_final_check(conn, c, s, True), now=DAY1)
    with pytest.raises(MasteryError):
        apply_override(conn, first, True, "x", now=DAY1)


def test_rating_mapping():
    assert rating_for(False, 1, 0.1) == Rating.Again
    assert rating_for(False, 2, 0.5) == Rating.Again
    assert rating_for(True, 2, 0.95) == Rating.Hard
    assert rating_for(True, 1, 0.8) == Rating.Good
    assert rating_for(True, 1, 0.95) == Rating.Easy


def test_exam_cap_in_have_to_mode():
    now = DAY1
    far = now + timedelta(days=30)
    capped = cap_due_for_exam(far, now, "2026-10-12", "have_to")
    assert capped.astimezone().date() == date(2026, 10, 11)
    assert cap_due_for_exam(far, now, "2026-10-12", "want_to") == far
    assert cap_due_for_exam(far, now, None, "have_to") == far
    # Exam tomorrow: review is due now, not in the past.
    assert cap_due_for_exam(far, now, "2026-10-06", "have_to") >= now


def test_check_applies_exam_cap(conn):
    course = make_course(conn, exam_date="2026-10-09")
    c = make_concept(conn, course, "A*")
    s = make_session(conn, course, mode="have_to")
    apply_check_result(conn, insert_final_check(conn, c, s, True, score=0.95), now=DAY1, fuzz=False)
    due = datetime.fromisoformat(repo.get_state(conn, c)["due_at"])
    assert due.astimezone().date() <= date(2026, 10, 8)


def test_policy_cold_start_diagnoses_unseen_prereqs(conn):
    course = make_course(conn)
    bfs = make_concept(conn, course, "BFS")
    dij = make_concept(conn, course, "Dijkstra", prereqs=[bfs])
    style = teaching_style(conn, dij)
    assert style.style == DIAGNOSE_PREREQS
    assert [p["name"] for p in style.prereqs_to_diagnose] == ["BFS"]


def test_policy_learning_prereq_means_worked_example(conn):
    course = make_course(conn)
    bfs = make_concept(conn, course, "BFS")
    dij = make_concept(conn, course, "Dijkstra", prereqs=[bfs])
    s = make_session(conn, course)
    apply_check_result(conn, insert_final_check(conn, bfs, s, False, kind="diagnostic"), now=DAY1)
    assert teaching_style(conn, dij).style == WORKED_EXAMPLE


def test_policy_passed_prereqs_means_socratic(conn):
    course = make_course(conn)
    bfs = make_concept(conn, course, "BFS")
    dij = make_concept(conn, course, "Dijkstra", prereqs=[bfs])
    s = make_session(conn, course)
    apply_check_result(conn, insert_final_check(conn, bfs, s, True, kind="diagnostic"), now=DAY1)
    assert teaching_style(conn, dij).style == SOCRATIC


def test_external_prereqs_are_promoted_and_diagnosed(conn):
    course = make_course(conn)
    rg = make_concept(conn, course, "Reachability graph", external=["STRIPS"])
    promote_external_prereqs(conn, rg)
    concept = repo.get_concept(conn, rg)
    assert concept["external_prereqs"] == []
    style = teaching_style(conn, rg)
    assert [p["name"] for p in style.prereqs_to_diagnose] == ["STRIPS"]


def test_planner_proposes_due_reviews_then_new(conn, deps):
    course = make_course(conn, exam_date="2026-10-20")
    a = make_concept(conn, course, "BFS")
    b = make_concept(conn, course, "Dijkstra", prereqs=[a])
    c = make_concept(conn, course, "A*", prereqs=[b])
    s = make_session(conn, course)
    apply_check_result(conn, insert_final_check(conn, a, s, True), now=DAY1, fuzz=False)
    plan = propose_plan(conn, deps.settings, course, minutes=40, now=DAY1 + timedelta(days=60))
    kinds = [(i["name"], i["kind"]) for i in plan["items"]]
    assert kinds[0] == ("BFS", "review")
    assert ("Dijkstra", "new") in kinds
    assert plan["mode"] == "have_to"


def test_planner_skips_new_concepts_with_learning_prereqs(conn, deps):
    course = make_course(conn)
    a = make_concept(conn, course, "BFS")
    b = make_concept(conn, course, "Dijkstra", prereqs=[a])
    s = make_session(conn, course)
    apply_check_result(conn, insert_final_check(conn, a, s, False, attempt_no=2), now=DAY1, fuzz=False)
    plan = propose_plan(conn, deps.settings, course, minutes=120, now=DAY1)
    assert "Dijkstra" not in [i["name"] for i in plan["items"]]
