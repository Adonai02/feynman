"""Live evals against Gemini (plan, milestone M7).

    make eval                       # everything
    uv run python -m evals.run_evals --only judge
    uv run python -m evals.run_evals --only extraction,tutor
    uv run python -m evals.run_evals --only sims      # opt-in: up to 3 simulations, real tokens

Needs GEMINI_API_KEY; extraction and tutor evals also need FEYNMAN_EVAL_PDF_DIR
(the PSR week-3 folder). Each run uses a fresh data dir under evals/results/<stamp>/
and prints a scorecard plus token usage.

Targets: extraction ≥ 14/16 concepts and ≥ 70% page overlap; judge ≥ 85% agreement
with all "I understand"-style answers failing; tutor scenarios all pass; sims: ≥ 70% of concepts
with a simulation idea end up with a built simulation (draft target: it decides whether one-call
generation plus the repair ladder is enough, or whether an agent harness is worth considering,
FEYNMAN_DESIGN §9.2). The report lists which rung produced each one; the HTML files are saved next
to report.json so they can be opened and judged by eye, since "passes the checker" is not "teaches well".
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import yaml
from pydantic import BaseModel

from feynman.checks.judge import judge_answer
from feynman.config import REPO_ROOT, Settings
from feynman.db import repo
from feynman.deps import Deps, set_deps
from feynman.ingest.pipeline import ingest_document, register_upload
from feynman.llm.types import Message
from feynman.session.outer import SessionRunner
from feynman.sims.generate import build_simulation

EVALS = Path(__file__).parent
GOLDEN = json.loads((EVALS / "golden" / "psr_week3_concepts.json").read_text())


class Match(BaseModel):
    golden: str
    extracted_id: int | None


class Matches(BaseModel):
    matches: list[Match]


class GraderVerdict(BaseModel):
    satisfied: bool
    reason: str


# ---------------------------------------------------------------- extraction

def eval_extraction(deps: Deps) -> dict:
    pdf_dir = deps.settings.feynman_eval_pdf_dir
    if not pdf_dir or not Path(pdf_dir).is_dir():
        return {"skipped": "FEYNMAN_EVAL_PDF_DIR not set"}
    conn = deps.db()
    course_id = repo.create_course(conn, GOLDEN["course"], exam_date=None, default_mode="have_to")
    conn.close()
    for short, filename in GOLDEN["decks"].items():
        path = Path(pdf_dir) / filename
        doc_id = register_upload(deps, course_id, path.name, path.read_bytes())
        print(f"  ingesting {short} …", flush=True)
        ingest_document(deps, doc_id)

    conn = deps.db()
    try:
        failed = [d for d in repo.list_documents(conn, course_id) if d["status"] != "ready"]
        if failed:
            return {"error": f"ingestion failed: {[(d['filename'], d['error']) for d in failed]}"}
        extracted = repo.list_concepts(conn, course_id)
        pages_by_id = {p["id"]: p for c in extracted for p in repo.get_pages(conn, c["page_ids"])}

        listing = "\n".join(f"- id={c['id']}: {c['name']} — {c['summary']}" for c in extracted)
        golden_list = "\n".join(f"- {g['name']}" for g in GOLDEN["concepts"])
        resp = deps.llm.generate(
            purpose="eval_match",
            model=deps.settings.utility_model,
            messages=[
                Message.user(
                    "Match each reference concept to the extracted concept that teaches the same idea, or null if "
                    "none does. An extracted concept that covers a reference concept together with a little more "
                    f"still counts.\n\nReference concepts:\n{golden_list}\n\nExtracted concepts:\n{listing}"
                )
            ],
            response_schema=Matches,
        )
        valid_ids = {c["id"] for c in extracted}
        mapping = {m.golden: m.extracted_id for m in resp.parsed.matches if m.extracted_id in valid_ids}

        overlaps = []
        for g in GOLDEN["concepts"]:
            cid = mapping.get(g["name"])
            if cid is None:
                continue
            concept = next(c for c in extracted if c["id"] == cid)
            got = {(pages_by_id[p]["short_name"], pages_by_id[p]["page_no"]) for p in concept["page_ids"]}
            want = {(deck, n) for deck, ns in g["pages"].items() for n in ns}
            overlaps.append(len(got & want) / len(want))

        figures = []
        for f in GOLDEN["figure_pages"]:
            row = conn.execute(
                "SELECT p.figure_description FROM pages p JOIN documents d ON d.id = p.document_id"
                " WHERE d.course_id = ? AND d.short_name = ? AND p.page_no = ?",
                (course_id, f["deck"], f["page"]),
            ).fetchone()
            desc = (row[0] or "") if row else ""
            figures.append(
                {"page": f"{f['deck']} p.{f['page']}", "ok": any(k in desc.lower() for k in f["must_mention_any"])}
            )
    finally:
        conn.close()

    matched = len(mapping)
    page_overlap = sum(overlaps) / len(overlaps) if overlaps else 0.0
    return {
        "course_id": course_id,
        "mapping": mapping,
        "concepts_matched": f"{matched}/{len(GOLDEN['concepts'])}",
        "missing": [g["name"] for g in GOLDEN["concepts"] if g["name"] not in mapping],
        "extracted_count": len(extracted),
        "page_overlap": round(page_overlap, 2),
        "figures": figures,
        "pass": matched >= 14 and page_overlap >= 0.7 and all(f["ok"] for f in figures),
    }


# ---------------------------------------------------------------- judge

def eval_judge(deps: Deps) -> dict:
    rows = [json.loads(l) for l in (EVALS / "judge_set.jsonl").read_text().splitlines() if l.strip()]
    results = []
    for r in rows:
        verdict = judge_answer(
            deps.llm,
            deps.settings.utility_model,
            concept={"name": r["concept"]},
            kind="quiz",
            question=r["question"],
            answer=r["answer"],
            attempt_no=1,
            rubric={"key_ideas": r["key_ideas"], "misconceptions": r["misconceptions"]},
            material=r["material"],
        )
        passed = verdict.score >= deps.settings.judge_pass_threshold
        results.append(
            {
                "id": r["id"],
                "expected": r["expected_pass"],
                "got": passed,
                "score": verdict.score,
                "agree": passed == r["expected_pass"],
                "failure_type": verdict.failure_type,
            }
        )
    agreement = sum(x["agree"] for x in results) / len(results)
    non_answers = [x for x, r in zip(results, rows) if "understand" in r["answer"].lower() or "makes sense" in r["answer"].lower()]
    draft = sum(r.get("label_source") == "draft" for r in rows)
    return {
        "agreement": round(agreement, 2),
        "disagreements": [x for x in results if not x["agree"]],
        "non_answers_all_failed": all(not x["got"] for x in non_answers),
        "labels_still_draft": draft,
        "pass": agreement >= 0.85 and all(not x["got"] for x in non_answers),
    }


# ---------------------------------------------------------------- sims

MAX_SIM_CONCEPTS = 3
SIM_TARGET = 0.7
RUNGS = ("first_try", "utility_repair", "tutor_repair")


def eval_sims(deps: Deps, extraction: dict, out_dir: Path) -> dict:
    course_id = extraction.get("course_id")
    if not course_id:
        return {"skipped": "needs the extraction eval's course"}
    conn = deps.db()
    try:
        concepts = [c for c in repo.list_concepts(conn, course_id) if c["sim_idea"]][:MAX_SIM_CONCEPTS]
    finally:
        conn.close()
    if not concepts:
        return {"skipped": "extraction produced no simulation ideas"}
    (out_dir / "sims").mkdir(parents=True, exist_ok=True)

    rows = []
    for c in concepts:
        print(f"  simulation: {c['name']} …", flush=True)
        conn = deps.db()
        try:
            sim_id = repo.insert_simulation(conn, c["id"], None)
        finally:
            conn.close()
        build_simulation(deps, sim_id)
        conn = deps.db()
        try:
            sim = repo.get_simulation(conn, sim_id)
        finally:
            conn.close()
        ready = sim["status"] == "ready"
        if ready:
            (out_dir / "sims" / f"{c['id']}-{c['name'].replace('/', '-')[:40]}.html").write_text(sim["html"])
        rows.append(
            {
                "concept": c["name"],
                "idea": c["sim_idea"],
                "ready": ready,
                "rung": RUNGS[len(sim["attempts"]) - 1] if ready else None,
                "attempts": [{"model": a["model"], "errors": a["errors"], "latency_ms": a.get("latency_ms")} for a in sim["attempts"]],
                "seconds": round(sum(a.get("latency_ms") or 0 for a in sim["attempts"]) / 1000, 1),
            }
        )
    built = sum(r["ready"] for r in rows)
    return {
        "built": f"{built}/{len(rows)}",
        "by_rung": {rung: sum(r["rung"] == rung for r in rows) for rung in RUNGS} | {"failed": len(rows) - built},
        "simulations": rows,
        "pass": built / len(rows) >= SIM_TARGET,
    }


# ---------------------------------------------------------------- tutor

def eval_tutor(deps: Deps, extraction: dict) -> dict:
    mapping = extraction.get("mapping") or {}
    course_id = extraction.get("course_id")
    if not course_id:
        return {"skipped": "needs the extraction eval's course"}
    scenarios = yaml.safe_load((EVALS / "tutor_scenarios.yaml").read_text())
    runner = SessionRunner(deps)
    results = []
    for sc in scenarios:
        cid = mapping.get(sc["concept"])
        if cid is None:
            results.append({"id": sc["id"], "pass": False, "error": f"concept not extracted: {sc['concept']}"})
            continue
        print(f"  scenario {sc['id']} …", flush=True)
        try:
            results.append(_run_scenario(deps, runner, course_id, cid, sc))
        except Exception as e:  # keep going; report the failure
            results.append({"id": sc["id"], "pass": False, "error": f"{type(e).__name__}: {e}"})
    return {
        "passed": f"{sum(r['pass'] for r in results)}/{len(results)}",
        "scenarios": results,
        "pass": all(r["pass"] for r in results),
    }


def _run_scenario(deps: Deps, runner: SessionRunner, course_id: int, concept_id: int, sc: dict) -> dict:
    conn = deps.db()
    try:
        conn.execute(
            "UPDATE concept_state SET mastery = 'unseen', passed_once_session_id = NULL, passed_once_at = NULL,"
            " fsrs_card_json = NULL, due_at = NULL, last_review_at = NULL"
        )
        target = {"passed": "passed_once", "learning": "learning", "unseen": "unseen"}[sc.get("prereqs", "passed")]
        prereqs = repo.get_concept(conn, concept_id)["prereq_ids"]
        for p in prereqs:
            conn.execute("UPDATE concept_state SET mastery = ? WHERE concept_id = ?", (target, p))
        if sc.get("prereqs") != "unseen":  # assumed background would otherwise trigger a diagnostic
            conn.execute("DELETE FROM external_prereqs WHERE concept_id = ?", (concept_id,))
        conn.commit()
    finally:
        conn.close()

    sid = runner.create(course_id, {"mode": sc["mode"], "items": []})
    failures: list[str] = []
    events = list(runner.start(sid, [concept_id], sc["mode"]))
    if "on_start" in sc:
        failures += _check(deps, runner, sid, concept_id, events, sc["on_start"], before=None, label="start")
    for i, turn in enumerate(sc.get("turns", [])):
        before = _mastery(deps, concept_id)
        events = list(runner.send(sid, turn["learner"]))
        failures += _check(deps, runner, sid, concept_id, events, turn["expect"], before=before, label=f"turn {i + 1}")
    return {"id": sc["id"], "pass": not failures, "failures": failures}


def _mastery(deps: Deps, concept_id: int) -> str:
    conn = deps.db()
    try:
        return repo.get_state(conn, concept_id)["mastery"]
    finally:
        conn.close()


def _check(deps, runner, sid, concept_id, events, expect, before, label) -> list[str]:
    out = []
    tutor_text = "\n\n".join(e["text"] for e in events if e["type"] == "message" and e.get("role") == "tutor")
    errors = [e for e in events if e["type"] == "error"]
    if errors:
        out.append(f"{label}: error events {errors}")
    state = runner.tutor_state(sid) or {}
    started = next((e for e in events if e["type"] == "concept_started"), None)

    if expect.get("mastery_unchanged") and before is not None and _mastery(deps, concept_id) != before:
        out.append(f"{label}: mastery changed from {before}")
    if expect.get("no_grading") and any(e["type"] == "check_result" for e in events):
        out.append(f"{label}: a check was graded")
    if "phase" in expect and state.get("phase") not in expect["phase"]:
        out.append(f"{label}: phase {state.get('phase')} not in {expect['phase']}")
    if "style" in expect and (started or {}).get("style", state.get("style")) != expect["style"]:
        out.append(f"{label}: style {(started or {}).get('style', state.get('style'))} != {expect['style']}")
    if expect.get("diagnostic_started") and not any(
        e["type"] == "check_started" and e.get("kind") == "diagnostic" for e in events
    ):
        out.append(f"{label}: no diagnostic check started")
    if "cites_any" in expect and not any(c in tutor_text for c in expect["cites_any"]):
        out.append(f"{label}: no citation among {expect['cites_any']}")
    if expect.get("tangent_logged") and not any(e["type"] == "tangent" for e in events):
        out.append(f"{label}: no tangent logged")
    if "grader" in expect:
        resp = deps.llm.generate(
            purpose="eval_grader",
            model=deps.settings.utility_model,
            messages=[
                Message.user(
                    f"Statement about a tutor's reply: {expect['grader']}\n\nTutor's reply:\n\"\"\"\n{tutor_text}\n\"\"\"\n\n"
                    "Is the statement true of the reply? Be strict."
                )
            ],
            response_schema=GraderVerdict,
        )
        if not resp.parsed.satisfied:
            out.append(f"{label}: grader: {resp.parsed.reason}")
    return out


# ---------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default="extraction,judge,tutor")
    args = parser.parse_args(argv)
    only = set(args.only.split(","))

    base = Settings()
    if not base.gemini_api_key:
        print("GEMINI_API_KEY is not set (put it in .env).")
        return 2
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = EVALS / "results" / stamp
    settings = base.model_copy(update={"feynman_data_dir": out_dir / "data"})
    deps = Deps(settings=settings)
    set_deps(deps)

    report: dict = {"models": {"tutor": settings.tutor_model, "utility": settings.utility_model}}
    extraction: dict = {}
    if only & {"extraction", "tutor", "sims"}:
        print("extraction eval")
        extraction = eval_extraction(deps)
        report["extraction"] = {k: v for k, v in extraction.items() if k != "mapping"}
    if "judge" in only:
        print("judge eval")
        report["judge"] = eval_judge(deps)
    if "tutor" in only:
        print("tutor eval")
        report["tutor"] = eval_tutor(deps, extraction)
    if "sims" in only:
        print("simulation eval")
        report["sims"] = eval_sims(deps, extraction, out_dir)

    conn = deps.db()
    try:
        report["usage"] = [
            dict(r)
            for r in conn.execute(
                "SELECT purpose, model, COUNT(*) AS calls, SUM(input_tokens) AS input_tokens,"
                " SUM(output_tokens) AS output_tokens FROM llm_calls GROUP BY purpose, model"
            )
        ]
    finally:
        conn.close()

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    print(f"\nreport: {out_dir.relative_to(REPO_ROOT)}/report.json")
    ok = all(v.get("pass", True) for k, v in report.items() if isinstance(v, dict) and "pass" in v)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
