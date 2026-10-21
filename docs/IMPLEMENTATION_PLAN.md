# Feynman v1 — Implementation Plan

## Context

Feynman is an agentic study harness (see `FEYNMAN_DESIGN.md`, the source of truth for *why*; this plan is the *how*). The repo currently contains only that design doc — no code. The owner (single user, MSAI student) wants v1 usable on real course PDFs (first test deck: PSR week 3, `/Users/adonai/projects/myself/master/reasoning_planning_under_uncertity/slides/quiz_2/Week_3_search-based-planning/`, 2 PDFs, 35 slides). This plan is written so a coding agent with no prior conversation context can implement v1 milestone by milestone.

**Before starting:** copy this file to `docs/IMPLEMENTATION_PLAN.md` in the repo, and read `FEYNMAN_DESIGN.md` §5 (loop + invariants), §6 (Socratic vs guided rule), §7 (architecture), §8 (v1 decisions, router, schema, ingestion).

### Decisions locked for v1
| Area | Decision |
|---|---|
| Backend | Python 3.12, `uv`, FastAPI, LangGraph (orchestration, interrupts, checkpoints) |
| Frontend | Vite + React + TypeScript SPA (KaTeX for math, SSE for streaming) |
| LLM | Gemini via AI Studio **paid tier**, `google-genai` SDK (`from google import genai`), key in `GEMINI_API_KEY` |
| LLM wrapper | Our own thin `LLMClient` over `google-genai` — **not** LangChain chat models. Reason: we need Gemini 3 features (built-in Google Search combined with function calling in one request; thought signatures in multi-turn tool use) that wrapper libraries may lag on. LangGraph nodes call our client directly. |
| Storage | One SQLite file for the learner model + content (`data/feynman.db`); LangGraph `SqliteSaver` checkpoints in a separate `data/checkpoints.db` (disposable session state — never read for mastery) |
| Retrieval | SQLite FTS5 (BM25) over page text + figure descriptions. No vector DB in v1 (decks are small; most retrieval is concept → known page refs). |
| Spacing | FSRS via the `fsrs` PyPI package, capped by exam date in have-to mode |
| Out of v1 | Whiteboard, simulations, video search, non-PDF formats, photo upload of paper work (v1.1), multi-user/auth |

### Model configuration (verify ids at implementation time — they change often)
All model ids live in config, never hard-coded. Defaults as of 2026-10-05 per ai.google.dev/gemini-api/docs/models:
- `TUTOR_MODEL` = `gemini-3.1-pro-preview` (fallback `gemini-3.8-flash`) — tutor dialogue, open-topic concept drafting
- `UTILITY_MODEL` = `gemini-3.8-flash` — slide figure descriptions (vision), concept extraction, check/rubric generation, judge
- `CHEAP_MODEL` = `gemini-3.5-flash-lite` — side chats, tangent logging, short classifications

Must use Gemini 3-series models wherever Google Search + function calling are combined (only Gemini 3 supports that combination).

---

## Repo layout

```
feynman/
  FEYNMAN_DESIGN.md
  docs/IMPLEMENTATION_PLAN.md
  Makefile                      # dev, test, eval, ingest targets
  .env.example                  # GEMINI_API_KEY, FEYNMAN_DATA_DIR, model ids
  backend/
    pyproject.toml
    feynman/
      config.py                 # pydantic-settings
      llm/client.py             # LLMClient protocol + GeminiClient
      llm/fake.py               # FakeLLM (scripted responses) for tests
      llm/log.py                # writes every call to llm_calls table
      db/migrations/001_init.sql
      db/conn.py, db/repo.py    # plain sqlite3 + pydantic models, no ORM
      ingest/pdf.py             # PyMuPDF: per-page text, PNG, links, figure-heaviness
      ingest/describe.py        # vision descriptions for figure-heavy pages
      ingest/harvest.py         # embedded "Q:" questions + external links
      ingest/extract.py         # concept + prerequisite extraction per deck, merge per course
      ingest/index.py           # FTS5 indexing
      retrieval/search.py       # search_course(query, course_id) -> pages w/ citations
      learner/mastery.py        # mastery state machine — ONLY writer of concept_state.mastery
      learner/scheduler.py      # FSRS + exam cap
      learner/policy.py         # §6 teaching-style rule
      learner/summary.py        # short readable learner summary for prompts
      checks/generate.py        # rubric + quiz/explain-back prompt per concept
      checks/judge.py           # LLM-as-judge, structured output
      tutor/phases.py           # phase enum + allowed transitions
      tutor/state.py            # TutorState (LangGraph state)
      tutor/graph.py            # inner tutor graph
      tutor/tools.py            # tool declarations + implementations
      tutor/router.py           # failure_type -> v1 response (§8.2)
      tutor/prompts/*.md        # system prompts (tutor, judge, extract, describe, sidechat, topic)
      session/planner.py        # proposes session plan
      session/outer.py          # outer loop: plan -> tutor per concept -> update -> schedule
      sidechat/graph.py
      topics/open_topic.py      # §8.1 no-materials flow
      api/main.py, api/routes/*.py, api/sse.py
    tests/
    evals/
      golden/psr_week3_concepts.json
      tutor_scenarios.yaml
      judge_set.jsonl
      run_evals.py
  frontend/
    (Vite React TS app)
  data/                         # gitignored: feynman.db, checkpoints.db, pdfs/, pages/
```

Do **not** commit course PDFs or rendered slides (copyright). Evals reference the PDF folder through `FEYNMAN_EVAL_PDF_DIR`.

---

## Data model (`001_init.sql`)

Extends `FEYNMAN_DESIGN.md` §8.3:

- `courses(id, name, exam_date NULL, default_mode CHECK in ('have_to','want_to'), has_materials, created_at)`
- `documents(id, course_id, filename, sha256, page_count, status CHECK in ('pending','processing','ready','failed'), error)`
- `pages(id, document_id, page_no, text, image_path, is_figure_heavy, figure_description NULL, links_json)` + FTS5 virtual table `pages_fts(text, figure_description)`
- `harvested_questions(id, page_id, text, concept_id NULL)`
- `concepts(id, course_id, name, summary, source CHECK in ('pdf','web','llm','learner'), position, reviewed_by_learner, archived)`
- `concept_pages(concept_id, page_id)`
- `prerequisites(concept_id, prereq_id)` and `external_prereqs(concept_id, name)` (e.g. "STRIPS" from an earlier week, not yet in the model)
- `concept_state(concept_id PK, mastery CHECK in ('unseen','learning','passed_once','mastered'), passed_once_session_id NULL, fsrs_card_json, due_at, last_review_at)`
- `rubrics(id, concept_id, key_ideas_json, misconceptions_json, source_page_ids_json, created_at)`
- `checks(id, concept_id, session_id, kind CHECK in ('quiz','explain_back','diagnostic'), prompt, answer, attempt_no, score, passed, rubric_hits_json, misconceptions_json, failure_type NULL, judge_model, learner_override NULL, override_reason NULL, created_at)`
- `errors(id, concept_id, check_id, failure_type, description)`
- `router_log(id, concept_id, failure_type, response, check_id_before, check_id_after NULL, resolved NULL)`
- `sessions(id, course_id, mode, proposed_plan_json, chosen_plan_json, started_at, ended_at)`
- `tangents(id, session_id, text, status CHECK in ('logged','promoted','dismissed'), concept_id NULL)`
- `llm_calls(id, purpose, model, input_tokens, output_tokens, latency_ms, error, created_at)` — cost tracking from day one

`failure_type` enum: `wrong_model | procedural_slip | missed_framing | forgot_fact | shaky_claim`.

---

## Core rules the code must enforce (tests required for each)

1. **Only checks write mastery.** `learner/mastery.py::apply_check_result(check)` is the only function that changes `concept_state.mastery`. No tool exposes it to the LLM; the tutor's `grade` tool calls the judge, persists the check, and code calls `apply_check_result`. Side-chat graph has no access at all.
2. **Mastery transitions:**
   - pass: `unseen|learning → passed_once` (record session id); `passed_once → mastered` only if the current session ≠ `passed_once_session_id` **and** started on a later calendar day; `mastered` stays.
   - fail: `unseen → learning`; `passed_once|mastered → learning` (lapse).
   - learner override flips `passed` and re-applies the transition from the pre-check state.
3. **FSRS mapping:** fail → Again; pass after hint-ladder fallback → Hard; pass → Good; pass with score ≥ 0.9 on first attempt → Easy. In have-to mode with `exam_date`: `due_at = min(fsrs_due, exam_date − 1 day)` and every concept with `passed_once` gets at least one review before the exam.
4. **Teaching style (§6):** `policy.teaching_style(concept)` → `socratic` if all prereqs ≥ `passed_once`; `worked_example` if any prereq is `learning`; `diagnose_prereqs_first` (list of prereqs) if any is `unseen` or external. A passed diagnostic counts as a check (moves the prereq to `passed_once`); a failed one moves it to `learning`.
5. **Hint ladder = 2 attempts** per check item. After the 2nd failed attempt: the tutor must show a worked example, ask the learner to explain each step, the check is recorded as failed, and FSRS rating is Again (shortened interval).
6. **Phase transitions** (`tutor/phases.py`): `PROBE → EXPLAIN → EXAMPLES → CHECK`; `CHECK(pass) → FORMAL → DONE` (have-to: FORMAL required; want-to: FORMAL optional → `MAKE_SOMETHING` → DONE); `CHECK(fail) → DIAGNOSE → EXAMPLES|CHECK`. Entry phase depends on policy (worked_example skips PROBE; strong prereqs may skip EXPLAIN per invariant 5.3.3). Illegal transitions are rejected with an error message back to the model. `FORMAL`/`DONE` unreachable without a graded check in this concept run.
7. **Terminology:** when grounded in course PDFs, teach in the course's terms; flag a conflicting standard usage once per concept (e.g. PSR uses "cost to go" for g).
8. **Citations:** every course-grounded claim cites `[deck short-name p.N]`; web-grounded claims carry URLs; unsupported claims are marked "(uncited)".

---

## Milestones

Each milestone ends green on `make test`; milestones with LLM behavior also have a live eval target. Commit at the end of each milestone.

### M0 — Skeleton
- `uv` project, FastAPI app with `/health`, config via pydantic-settings, `.env.example`, migrations runner (apply numbered `.sql` files, track in `schema_version`).
- `LLMClient` protocol: `generate(messages, tools, system, model, response_schema=None) -> LLMResponse`, `stream(...)`. `GeminiClient` implementation:
  - Append the model's full returned `Content` to history unmodified (preserves Gemini 3 thought signatures across tool calls).
  - Structured output via `response_schema` from pydantic models.
  - Retries with backoff on 429/5xx; every call logged to `llm_calls`.
- `FakeLLM` that replays scripted responses (incl. function calls) — all unit tests use it; no network in `make test`.
- Vite React TS app with a placeholder page calling `/health`; `make dev` runs both.

### M1 — PDF ingestion
- `ingest/pdf.py`: PyMuPDF (`import pymupdf`) per page → text, PNG at 150 dpi into `data/pages/<doc_id>/<n>.png`, `page.get_links()` + URL regex. `is_figure_heavy = len(text) < 150 or len(page.get_images()) > 0 or len(page.get_drawings()) > 10` (calibrated on week 3: the reachability-graph slide has 38 chars + 1 image; JPS grid slides have images and 7–20 drawings; the Dijkstra proof slides have ~33 drawings).
- `ingest/describe.py`: for figure-heavy pages, UTILITY_MODEL with the PNG + page text → description of what the figure shows (nodes/edges, grid labels, arrows), stored in `figure_description`.
- `ingest/harvest.py`: lines starting with `Q:` or ending in `?` → `harvested_questions`; links → `links_json`.
- `ingest/extract.py`: one structured-output call per deck with all pages (text + descriptions, labeled by page) → `{concepts:[{name, summary, pages[], prereqs[], external_prereqs[]}], question_links:[{question, concept}]}`. Then a per-course merge call to dedupe concepts across decks and order them in syllabus order. Results saved with `reviewed_by_learner = false`.
- Ingestion runs as a FastAPI background task; document `status` drives UI progress.
- API: `POST /courses`, `PATCH /courses/{id}` (exam date, default mode), `POST /courses/{id}/documents` (multipart PDF), `GET /documents/{id}`, `GET /courses/{id}/concepts`, `PUT /courses/{id}/concepts` (full edit: add/remove/rename/reorder/prereqs/accept), `GET /pages/{id}` (text + image URL).
- **Acceptance:** `evals/golden/psr_week3_concepts.json` contains the 16 hand-extracted concepts (names, page refs, prereqs) from the design discussion (table below). Live eval: ≥ 14/16 concepts matched (LLM-judged name equivalence), page-ref overlap ≥ 70%, and slide 01 p2 + 02 p10 have non-empty figure descriptions mentioning the graph / grid.

| # | Concept | Pages | Prereqs |
|---|---|---|---|
| 1 | Reachability graph | 01:2–3 | STRIPS (external) |
| 2 | Why navigation suits search | 01:4 | 1 |
| 3 | BFS | 01:5 | 1 |
| 4 | Dijkstra (priority queue, relaxation) | 01:6 | 3 |
| 5 | Dijkstra time complexity | 01:7 | 4 |
| 6 | Dijkstra optimality proof / non-negative weights | 01:8–11 | 4 |
| 7 | Heuristic-only search | 01:12–13 | 4 |
| 8 | A* | 01:14,16 | 4, 7 |
| 9 | Admissible heuristics | 01:15 | 8 |
| 10 | Floyd–Warshall | 01:17 | 4 |
| 11 | What dominates real planning cost | 01:18 | 8 |
| 12 | Tie-breaking | 02:4 | 8 |
| 13 | Inflated heuristics | 02:5 | 9 |
| 14 | Path symmetry on uniform grids | 02:6 | 8 |
| 15 | Neighbor pruning, forced neighbors | 02:9–11 | 14 |
| 16 | Jump-point search | 02:7–8,12–16 | 15 |

### M2 — Learner model (pure code, no LLM)
- `mastery.py`, `scheduler.py` (wrap `fsrs` Scheduler/Card; persist card as JSON), `policy.py`, `summary.py` (≤ 200 tokens: mastered/learning/due counts, top recurring error patterns, weak prereqs of the current concept).
- `session/planner.py`: proposal = due reviews (due_at ≤ now, most overdue first) + next new concepts in syllabus order whose prereqs are not `learning`, sized to a time budget (default 40 min; estimate 8 min/review, 15 min/new concept). Mode default: course with `exam_date` → have_to, otherwise want_to; learner can override per session.
- **Acceptance:** unit tests for every rule in "Core rules" 1–5 incl. the delayed-pass rule (same-session and same-day second pass do not reach `mastered`), exam cap, override re-application, and cold start (prereq `unseen` → diagnose first).

### M3 — Checks and judge
- `checks/generate.py`: per concept, build/cached rubric (key ideas, common misconceptions, source pages) grounded in the concept's pages; generate a check item: have-to → exam-style quiz question (prefer harvested slide questions); want-to → explain-it-back / teach-back prompt; diagnostic → one short question.
- `checks/judge.py`: UTILITY_MODEL, structured output `{score 0–1, passed (≥0.7), rubric_hits[], misconceptions[], failure_type|null, feedback_for_tutor}`. Judge sees rubric + source page text + the learner answer; never sees learner confidence statements as evidence.
- API: `POST /checks/{id}/override {passed, reason}`.
- **Acceptance:** `evals/judge_set.jsonl` — 20 answers on week-3 concepts (mix of correct, partially correct, confidently wrong, "makes sense" non-answers), labeled by the owner. Judge agreement on pass/fail ≥ 85%; the "makes sense"/"I understand" answers must all fail.

### M4 — Tutor graph
- `TutorState`: concept id, mode, phase, teaching_style, attempts on current check item, current check id, messages, flags (terminology flagged, formal done).
- Graph: `tutor_turn` node (LLM with tools) ⇄ `tools` node; `await_learner` node uses LangGraph `interrupt()` for learner input; `finish` node returns control to the outer loop. Checkpointer: `SqliteSaver` on `checkpoints.db`, `thread_id = session_id:concept_id`.
- Tools exposed to the tutor (function calling, plus Gemini built-in `google_search` in the same request):
  - `search_course(query)` → top pages with citation labels
  - `get_pages(page_ids)` → text + figure descriptions
  - `start_check(kind)` → creates check item via `checks/generate.py`
  - `submit_answer_for_grading(answer)` → judge → persist → `apply_check_result` → returns verdict + failure_type + attempts left
  - `advance_phase(to, reason)` → validated by `phases.py`
  - `log_tangent(text)` → `tangents`
- `tutor/router.py`: when a check fails, map `failure_type` → v1 response from `FEYNMAN_DESIGN.md` §8.2, injected into the next system message; write `router_log` (resolved is filled when the next check on that concept is graded).
- System prompt (`tutor/prompts/tutor.md`) is assembled per turn from: role + Socratic/worked-example style from policy, current phase goal, mode parameters (§5.4), concept summary + page refs, learner summary, rules 5–8 above, message-length cap (~300 words per explanation turn, approximating the ≤6-minute segment invariant).
- **Acceptance:**
  - Unit (FakeLLM): illegal phase transitions rejected; FORMAL unreachable before a graded check; 2 failed attempts force worked-example fallback and FSRS Again; `submit_answer_for_grading` is the only path to mastery change.
  - Live eval `evals/tutor_scenarios.yaml` (~10 scripted learner personas on week-3 concepts), scored by deterministic state assertions + an LLM grader. Must include: learner demands the answer immediately (tutor withholds until 2 attempts); learner says "that makes sense" (no mastery change); BFS unseen before Dijkstra (diagnostic question first); "cost to go" terminology (course usage taught, standard usage flagged once); off-topic tangent (logged, suggested for side chat); negative-weights question (cites 01 p10–11).

### M5 — Sessions, side chats, open-topic mode
- `session/outer.py`: `POST /sessions` (returns proposal) → `POST /sessions/{id}/start {chosen_plan, mode}` → per concept run tutor graph → on DONE update + schedule → next concept → `ended_at`.
- Streaming: `POST /sessions/{id}/messages` (learner turn resumes the interrupt) returns SSE events: `token`, `citation`, `phase`, `check_result`, `concept_done`, `error`.
- Side chat (`sidechat/graph.py`): own thread per session, CHEAP_MODEL, tools = `search_course`, `get_pages`, google_search, `read_learner_summary`, `log_tangent`. No grading tools, no phase tools. `POST /sessions/{id}/sidechat/messages` (SSE).
- Open-topic (`topics/open_topic.py`, §8.1): `POST /topics {prompt}` → course with `has_materials=false`, default_mode want_to → TUTOR_MODEL + google_search drafts 5–10 concepts with prereqs and source URLs (source `web`/`llm`) → learner edits via the same concepts API → normal session flow, rubrics grounded in the cited web sources.
- **Acceptance:** an end-to-end API test with FakeLLM runs plan → 1 concept → pass → schedule; side chat cannot change any `concept_state` row; live smoke: "explain quantum mechanics to me" yields an editable 5–10 concept list with URLs.

### M6 — Frontend
Screens (React Router):
1. **Courses** — create course, exam date, upload PDFs, per-document ingestion progress; "New topic" box for open-topic mode.
2. **Concept editor** — list in syllabus order; edit name/summary, reorder (drag), add/remove, edit prereqs, see page thumbnails; "Accept list" sets `reviewed_by_learner`.
3. **Start session** — proposed plan with checkboxes, time estimate, mode toggle (have-to/want-to).
4. **Study** — main chat (streaming, markdown + KaTeX via `react-markdown` + `remark-math` + `rehype-katex`), phase indicator, clickable citations opening the slide image in a side viewer, check-result card with "Override grade" button + reason.
5. **Side-chat drawer** on the Study screen.
6. **Progress** — table of concepts with mastery state, next due date, recent error patterns.

### M7 — Evals and docs
- `make eval` runs extraction, judge, and tutor evals against live Gemini and prints a scorecard + total cost from `llm_calls`.
- Update `FEYNMAN_DESIGN.md` §10: mark resolved — LLM provider (Gemini, model ids in config), search provider (Gemini built-in), frontend/retrieval stack, mode selection (inferred default + override).
- README: setup (`uv sync`, `npm install`, `.env`), `make dev`, how to ingest a course.

---

## Verification (end to end)

1. `make test` — all unit/integration tests pass with FakeLLM, no network.
2. `make eval` with `GEMINI_API_KEY` and `FEYNMAN_EVAL_PDF_DIR` set — extraction ≥ 14/16, judge ≥ 85%, all tutor scenarios pass their deterministic assertions; report the cost.
3. Manual run (`make dev`): create "Planning, Search & Reasoning" with an exam date, upload both week-3 PDFs, watch ingestion finish, edit/accept the concept list, start a session, study Dijkstra: answer one question wrong twice (expect worked-example fallback), pass the next check, confirm the Progress screen shows `passed_once` (not `mastered`) and a due date before the exam; open a side chat mid-session and confirm the main thread's phase is unchanged.
4. Next-day check: re-test the same concept in a new session → passes → `mastered`.

---

## Implementation notes (2026-10-05)

v1 is implemented as planned, with these deliberate deviations:

| Plan said | Implemented | Why |
|---|---|---|
| Built-in `google_search` combined with function calling in the tutor request | `search_web` is a normal function tool; it runs a separate grounded Gemini request with only `google_search` (`feynman/web/search.py`) | Works on every model and API, keeps sources explicit, and is testable with FakeLLM. Gemini 3 supports the combination (`ToolConfig.include_server_side_tool_invocations`); switch if the extra call's latency matters. |
| SSE `token` events | SSE `message` events (one per tutor message) | Tool-calling turns are not streamed token by token by our client; per-message events are simpler and sufficient locally. |
| `submit_answer_for_grading(answer)` | Takes no argument; the learner's own messages since the question are graded verbatim | Stops the tutor from paraphrasing an answer into a better one. |
| Prompts in `tutor/prompts/` | All prompts in `feynman/prompts/*.md` | Shared by ingestion, checks, tutor and topics. |
| Plan rule: pass after fallback → Hard | Pass on attempt 1 → Good (Easy if score ≥ 0.9); pass on attempt 2 → Hard; fail on attempt 2 → Again | A check item resolves once; mastery and FSRS update only on resolution. |
| External prereqs ("STRIPS") | Promoted to real concepts (source `llm`) when a concept that needs them is studied, so their diagnostic result is remembered | Otherwise every session would re-diagnose them. Promoted concepts are not proposed as "new" in session plans. |
| Separate `PREREQ_CHECK` handling | Added phase `PREREQ_CHECK` before PROBE/EXAMPLES | Makes the §6 diagnostic step explicit and enforceable. |
| Side chat as a LangGraph graph | Plain tool loop (`sidechat/chat.py`) with read-only tools | No interrupts or checkpoints needed. |

Status: `make test` passes (27 backend tests + frontend type-check). Live evals (`make eval`) have **not** been run yet: they need `GEMINI_API_KEY`. The judge set (`evals/judge_set.jsonl`) has draft labels (`label_source: draft`); the owner should review and relabel them before trusting the judge score.
