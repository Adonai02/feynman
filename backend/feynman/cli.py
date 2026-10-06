"""Command line helpers.

    uv run python -m feynman.cli ingest --course "Planning, Search & Reasoning" --exam 2026-10-12 slides/*.pdf
    uv run python -m feynman.cli usage
"""

import argparse
import sys
from pathlib import Path

from feynman.db import repo
from feynman.deps import get_deps
from feynman.ingest.pipeline import ingest_document, register_upload


def cmd_ingest(args: argparse.Namespace) -> int:
    deps = get_deps()
    conn = deps.db()
    try:
        existing = [c for c in repo.list_courses(conn) if c["name"] == args.course]
        course_id = existing[0]["id"] if existing else repo.create_course(conn, args.course, args.exam)
    finally:
        conn.close()
    for path in args.pdfs:
        p = Path(path)
        doc_id = register_upload(deps, course_id, p.name, p.read_bytes())
        print(f"ingesting {p.name} …", flush=True)
        ingest_document(deps, doc_id)
        conn = deps.db()
        try:
            doc = repo.get_document(conn, doc_id)
        finally:
            conn.close()
        print(f"  {doc['status']}" + (f": {doc['error']}" if doc["error"] else ""))
    conn = deps.db()
    try:
        for i, c in enumerate(repo.list_concepts(conn, course_id), 1):
            pages = ", ".join(p["label"] for p in repo.get_pages(conn, c["page_ids"]))
            print(f"{i:2}. {c['name']}  {pages}")
    finally:
        conn.close()
    return 0


def cmd_usage(_args: argparse.Namespace) -> int:
    conn = get_deps().db()
    try:
        rows = conn.execute(
            "SELECT purpose, model, COUNT(*), COALESCE(SUM(input_tokens),0), COALESCE(SUM(output_tokens),0)"
            " FROM llm_calls GROUP BY purpose, model ORDER BY 3 DESC"
        ).fetchall()
    finally:
        conn.close()
    print(f"{'purpose':14} {'model':28} {'calls':>6} {'in tok':>10} {'out tok':>10}")
    for r in rows:
        print(f"{r[0]:14} {r[1]:28} {r[2]:6} {r[3]:10} {r[4]:10}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="feynman")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("ingest", help="Ingest PDFs into a course (created if missing)")
    p.add_argument("--course", required=True)
    p.add_argument("--exam", help="Exam date YYYY-MM-DD (only used when creating the course)")
    p.add_argument("pdfs", nargs="+")
    p.set_defaults(fn=cmd_ingest)
    u = sub.add_parser("usage", help="LLM calls and tokens by purpose")
    u.set_defaults(fn=cmd_usage)
    args = parser.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
