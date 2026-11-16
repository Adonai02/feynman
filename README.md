# Feynman

An agentic study harness: a tutor that teaches one concept at a time from your course slides, makes you predict, derive and explain, and only counts something as learned when a graded check says so. Design and research: [`FEYNMAN_DESIGN.md`](FEYNMAN_DESIGN.md) (the evidence behind each rule is in its §13). How it's built: [`docs/BACKEND.md`](docs/BACKEND.md) and [`docs/FRONTEND.md`](docs/FRONTEND.md). Build plan: [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md).

## Setup

Requirements: Python 3.12+ with [uv](https://docs.astral.sh/uv/), Node 20+.

```bash
make install               # also downloads Chromium (Playwright), used to check generated simulations
make dev                    # backend :8000 + frontend :5173 → open http://localhost:5173
```

The app asks for a Gemini API key (AI Studio, paid tier) on first run and keeps it in `data/`. To set it in a file instead:

```bash
cp .env.example .env        # then set GEMINI_API_KEY; a key here wins over one entered in the app
```

`make build` builds the frontend; after that `make backend` alone serves everything at http://localhost:8000.

## Using it

1. **Create a course** (an exam date makes it "have to" mode and caps review dates before the exam).
2. **Materials:** drop lecture PDFs. Each slide is rendered, figure-heavy slides are described by a vision model, the lecturer's own questions are collected, and concepts with prerequisites are extracted.
3. **Syllabus:** review the extracted concepts: rename, reorder, add, remove, set prerequisites, then **Accept list**.
4. **Today** (the home page) shows one thing to do per course: resume a session, review what is due, or start the next concept. **Study** proposes a session (due reviews + next new concepts); pick what you want and a mode. With an exam coming, **Practice exam** asks everything you have studied, weakest first.
5. A new concept moves through *predict → explain → examples → check → formal*. A review opens with a question from memory, without naming the concept, and you are re-taught only what you miss. With each graded answer you say how sure you are. Citations like `[w03-01 p.10]` open the slide. Use the **side chat** for quick questions that shouldn't derail the lesson.
6. **Progress:** passes per concept (three on separate days make it mastered), next review date, recent mistakes, grade overrides, and past sessions with their cost.

No PDFs? Type a topic on the home page ("explain quantum mechanics to me"): Feynman drafts an editable syllabus from the web.

Ingest from the command line instead of the UI:

```bash
cd backend && uv run python -m feynman.cli ingest --course "Planning, Search & Reasoning" --exam 2026-10-12 path/to/*.pdf
```

## Rules the code enforces

- Only graded checks change mastery; "that makes sense" never counts. The learner's answer is graded verbatim from the conversation, never as paraphrased by the tutor.
- `mastered` needs three passed checks in different sessions on different days; a failed check takes one pass away.
- A review is a question from memory, and every check asks a question that was not asked before.
- The judge decides each key idea separately against a reference answer; code computes the score, and a grade near the pass mark is labeled as close.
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
