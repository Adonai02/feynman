# Feynman

An agentic study harness: a tutor that teaches one concept at a time from your course slides, makes you predict, derive and explain, and only counts something as learned when a graded check says so. Design and research: [`FEYNMAN_DESIGN.md`](FEYNMAN_DESIGN.md). How it's built: [`docs/BACKEND.md`](docs/BACKEND.md) and [`docs/FRONTEND.md`](docs/FRONTEND.md). Build plan: [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md).

## Setup

Requirements: Python 3.12+ with [uv](https://docs.astral.sh/uv/), Node 20+.

```bash
cp .env.example .env        # then set GEMINI_API_KEY (AI Studio, paid tier)
make install               # also downloads Chromium (Playwright), used to check generated simulations
make dev                    # backend :8000 + frontend :5173 → open http://localhost:5173
```

`make build` builds the frontend; after that `make backend` alone serves everything at http://localhost:8000.

## Using it

1. **Create a course** (an exam date makes it "have to" mode and caps review dates before the exam).
2. **Materials:** drop lecture PDFs. Each slide is rendered, figure-heavy slides are described by a vision model, the lecturer's own questions are collected, and concepts with prerequisites are extracted.
3. **Syllabus:** review the extracted concepts: rename, reorder, add, remove, set prerequisites, then **Accept list**.
4. **Study:** Feynman proposes a session (due reviews + next new concepts); pick what you want and a mode.
5. In the session the tutor moves through *predict → explain → examples → check → formal*. Citations like `[w03-01 p.10]` open the slide. Use the **side chat** for quick questions that shouldn't derail the lesson.
6. **Progress:** mastery per concept, next review date, recent mistakes, and grade overrides.

No PDFs? Type a topic on the home page ("explain quantum mechanics to me"): Feynman drafts an editable syllabus from the web.

Ingest from the command line instead of the UI:

```bash
cd backend && uv run python -m feynman.cli ingest --course "Planning, Search & Reasoning" --exam 2026-10-12 path/to/*.pdf
```

## Rules the code enforces

- Only graded checks change mastery; "that makes sense" never counts. The learner's answer is graded verbatim from the conversation, never as paraphrased by the tutor.
- `mastered` needs a passed re-test in a later session on a later day.
- Two attempts per check; after the second failure the tutor shows a worked example and the review interval shrinks (FSRS rating *Again*).
- Socratic only when prerequisites have passed; weak prerequisites → worked examples; untested prerequisites → a quick diagnostic question first.
- Phase moves are validated in code (e.g. no FORMAL before a passed check; in have-to mode no DONE before FORMAL).
- Side chats cannot grade or advance the lesson.

## Development

```bash
make test     # backend tests with a scripted FakeLLM (no network) + frontend type-check
make eval     # live evals against Gemini (needs GEMINI_API_KEY and FEYNMAN_EVAL_PDF_DIR)
make usage    # LLM calls and tokens by purpose
```

Layout: `backend/feynman/` (`ingest/`, `learner/`, `checks/`, `tutor/`, `session/`, `sidechat/`, `topics/`, `api/`, `prompts/*.md`), `backend/tests/`, `backend/evals/`, `frontend/src/`. Data (SQLite DBs, PDFs, rendered slides) lives in `data/` and is git-ignored. Course PDFs are never committed.
