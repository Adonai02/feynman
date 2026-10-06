import pytest

from feynman.config import Settings
from feynman.db import repo
from feynman.db.conn import now_iso
from feynman.deps import Deps, set_deps
from feynman.llm.fake import FakeLLM


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def deps(tmp_path, fake_llm) -> Deps:
    settings = Settings(_env_file=None, feynman_data_dir=tmp_path / "data", gemini_api_key="test")
    d = Deps(settings=settings, _llm=fake_llm)
    set_deps(d)
    return d


@pytest.fixture
def conn(deps):
    c = deps.db()
    yield c
    c.close()


def make_course(conn, name="PSR", exam_date=None, mode=None) -> int:
    return repo.create_course(conn, name, exam_date=exam_date, default_mode=mode)


def make_page(conn, course_id, text) -> int:
    doc = conn.execute("SELECT id FROM documents WHERE course_id = ?", (course_id,)).fetchone()
    doc_id = doc[0] if doc else repo.create_document(conn, course_id, "w03-01 Test.pdf", "w03-01", "/dev/null", "x")
    n = conn.execute("SELECT COUNT(*) FROM pages WHERE document_id = ?", (doc_id,)).fetchone()[0] + 1
    cur = conn.execute(
        "INSERT INTO pages (document_id, page_no, text, image_path) VALUES (?, ?, ?, '/dev/null')", (doc_id, n, text)
    )
    from feynman.ingest.index import index_page

    index_page(conn, cur.lastrowid, text, None)
    conn.commit()
    return cur.lastrowid


def make_concept(conn, course_id, name, prereqs=(), external=(), source="pdf", page_text=None) -> int:
    cid = repo.insert_concept(conn, course_id, name, f"Summary of {name}", source)
    page = make_page(conn, course_id, page_text or f"{name} slide text")
    repo.set_concept_links(conn, cid, prereq_ids=list(prereqs), external_prereqs=list(external), page_ids=[page])
    conn.commit()
    return cid


def make_session(conn, course_id, mode="have_to") -> int:
    cur = conn.execute(
        "INSERT INTO sessions (course_id, mode, proposed_plan_json, started_at, created_at) VALUES (?, ?, '{}', ?, ?)",
        (course_id, mode, now_iso(), now_iso()),
    )
    conn.commit()
    return cur.lastrowid


def insert_final_check(conn, concept_id, session_id, passed, attempt_no=1, score=None, kind="quiz") -> int:
    score = score if score is not None else (0.8 if passed else 0.2)
    cur = conn.execute(
        "INSERT INTO checks (concept_id, session_id, kind, prompt, answer, attempt_no, final, score, passed,"
        " judge_model, created_at) VALUES (?, ?, ?, 'q', 'a', ?, 1, ?, ?, 'fake', ?)",
        (concept_id, session_id, kind, attempt_no, score, int(passed), now_iso()),
    )
    conn.commit()
    return cur.lastrowid
