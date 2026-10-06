"""PDF -> pages (text, image, figure description) -> FTS index -> concepts."""

import hashlib
import json
import logging
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from feynman.db import repo
from feynman.deps import Deps
from feynman.ingest.describe import describe_figure
from feynman.ingest.extract import extract_deck, merge_into_course
from feynman.ingest.harvest import harvest_questions
from feynman.ingest.index import index_page
from feynman.ingest.pdf import render_pdf, short_name_for

log = logging.getLogger(__name__)

# Concept merging reads and writes the whole course syllabus; serialize it so two
# decks uploaded together cannot both decide a concept is new.
_merge_lock = threading.Lock()


def register_upload(deps: Deps, course_id: int, filename: str, data: bytes) -> int:
    sha = hashlib.sha256(data).hexdigest()
    dest_dir = deps.settings.pdf_dir / str(course_id)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{sha[:12]}-{Path(filename).name}"
    dest.write_bytes(data)
    conn = deps.db()
    try:
        return repo.create_document(conn, course_id, filename, short_name_for(filename), str(dest), sha)
    finally:
        conn.close()


def ingest_document(deps: Deps, document_id: int) -> None:
    conn = deps.db()
    try:
        _ingest(deps, conn, document_id)
    except Exception as e:  # surface failures in the UI instead of losing them in a background task
        log.exception("ingestion failed for document %s", document_id)
        repo.set_document_status(conn, document_id, "failed", error=f"{type(e).__name__}: {e}")
    finally:
        conn.close()


def _ingest(deps: Deps, conn, document_id: int) -> None:
    s = deps.settings
    doc = repo.get_document(conn, document_id)
    course = repo.get_course(conn, doc["course_id"])

    repo.set_document_status(conn, document_id, "processing", "rendering pages")
    pages_dir = s.pages_dir / str(document_id)
    if pages_dir.exists():
        shutil.rmtree(pages_dir)
    conn.execute("DELETE FROM pages WHERE document_id = ?", (document_id,))
    rendered = render_pdf(Path(doc["path"]), pages_dir, dpi=s.render_dpi)
    conn.execute("UPDATE documents SET page_count = ? WHERE id = ?", (len(rendered), document_id))
    conn.commit()

    heavy = [p for p in rendered if p.is_figure_heavy]
    repo.set_document_status(conn, document_id, "processing", f"describing {len(heavy)} figures")
    descriptions: dict[int, str | None] = {}
    with ThreadPoolExecutor(max_workers=s.describe_workers) as pool:
        futures = {
            p.page_no: pool.submit(describe_figure, deps.llm, s.utility_model, p.image_path, p.text) for p in heavy
        }
        for page_no, fut in futures.items():
            descriptions[page_no] = fut.result()

    repo.set_document_status(conn, document_id, "processing", "indexing")
    harvested: list[tuple[int, str]] = []
    for p in rendered:
        cur = conn.execute(
            "INSERT INTO pages (document_id, page_no, text, image_path, is_figure_heavy, figure_description, links_json)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                document_id,
                p.page_no,
                p.text,
                str(p.image_path),
                int(p.is_figure_heavy),
                descriptions.get(p.page_no),
                json.dumps(p.links),
            ),
        )
        page_id = cur.lastrowid
        index_page(conn, page_id, p.text, descriptions.get(p.page_no))
        for q in harvest_questions(p.text):
            conn.execute("INSERT INTO harvested_questions (page_id, text) VALUES (?, ?)", (page_id, q))
            harvested.append((p.page_no, q))
    conn.commit()

    repo.set_document_status(conn, document_id, "processing", "extracting concepts")
    pages = repo.pages_for_document(conn, document_id)
    extraction = extract_deck(deps.llm, s.utility_model, course["name"], doc["short_name"], pages, harvested)

    with _merge_lock:
        merge_into_course(conn, deps.llm, s.utility_model, course, doc, extraction)

    repo.set_document_status(conn, document_id, "ready", None)
