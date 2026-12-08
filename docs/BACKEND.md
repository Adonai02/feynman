# Feynman backend

How the backend is built. The *why* is in [`FEYNMAN_DESIGN.md`](../FEYNMAN_DESIGN.md); the original build plan and its deviations are in [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md). The UI is described in [`FRONTEND.md`](FRONTEND.md); every table and column is in [`DATABASE.md`](DATABASE.md).

**Stack:** Python 3.12, [uv](https://docs.astral.sh/uv/), FastAPI, LangGraph (tutor graph, interrupts, checkpoints), `google-genai` (Gemini), SQLite (+ FTS5), PyMuPDF, `fsrs`.

---

## Commands

Run `make` targets from the repo root. Run `feynman.cli` and eval commands from `backend/` (`cd backend` first); they use the data dir from `.env`.

### Run and build

| Command | What it does |
|---|---|
| `make install` | Installs backend dependencies (`uv sync`), Chromium for the simulation checker, and frontend packages |
| `make dev` | Starts the backend on :8000 and the frontend on :5173; open http://localhost:5173 |
| `make backend` | Backend only (auto-reload). After `make build` it also serves the UI at http://localhost:8000 |
| `make frontend` | Frontend dev server only |
| `make build` | Builds the frontend for `make backend` to serve |

### Course materials

| Command | What it does |
|---|---|
| `uv run python -m feynman.cli ingest --course "NAME" [--exam YYYY-MM-DD] slides/*.pdf` | Ingests PDFs into a course (created if missing), then prints the extracted concepts with their pages. Same as uploading in the UI |
| `uv run python -m feynman.cli sims suggest --course ID` | Proposes a simulation idea for each concept that has none; never overwrites existing ones |
| `uv run python -m feynman.cli sims build --concept ID [--out sim.html]` | Builds one concept's simulation now, prints which attempt (model, repair) produced it, and optionally writes the HTML to open in a browser |

### Costs and LLM logs

| Command | What it does |
|---|---|
| `make usage` | Calls, input / output / thinking / cached tokens, searches and cost per purpose and model, a total row, and this month's search queries against the 5,000 free |
| `uv run python -m feynman.cli usage --session N` | The same for one study session: what that session cost |
| `uv run python -m feynman.cli calls list [--session N] [--purpose P] [--limit 20]` | Most recent LLM calls: time, purpose, model, tokens, cost, session, error |
| `uv run python -m feynman.cli calls show ID` | One call in readable form: system prompt, every message (text, tool calls and results, image paths) and the response |
| `uv run python -m feynman.cli calls show ID --json` | The raw stored request and response, for scripts or replaying a call |

### Tests and evals

| Command | What it does |
|---|---|
| `make test` | Backend tests with the scripted `FakeLLM` (no network, no cost) plus the frontend type-check |
| `uv run pytest -q tests/test_tutor.py -k NAME` | One test file or test |
| `make eval` | Live evals against Gemini (extraction, judge, tutor). Costs tokens; needs `GEMINI_API_KEY` and `FEYNMAN_EVAL_PDF_DIR`. Report in `backend/evals/results/<stamp>/report.json` |
| `uv run python -m evals.run_evals --only judge` | Only some evals: `extraction`, `judge`, `tutor`, `sims` (comma-separated). `sims` is opt-in and builds up to 3 real simulations |

### Looking at the data

| Command | What it does |
|---|---|
| `sqlite3 data/feynman.db` | Open the database (tables in [`DATABASE.md`](DATABASE.md)) |
| `sqlite3 data/feynman.db "select id, mode, started_at, ended_at from sessions"` | Example: list sessions |
| `curl localhost:8000/api/health` | Check the server is up and which models it uses |

---

## 1. Layout

```
backend/
  pyproject.toml, uv.lock
  feynman/
    config.py          Settings from .env (model ids, data dir, thresholds)
    deps.py            Deps: settings + DB connection factory + LLM client; get_deps()/set_deps()
    cli.py             `python -m feynman.cli ingest|usage|calls list|calls show|sims suggest|sims build`
    db/                conn.py (connect, migrate), repo.py (data access), migrations/*.sql
    llm/               types.py (provider-neutral messages), client.py (GeminiClient), fake.py (FakeLLM), log.py, pricing.py
    prompts/           *.md prompt templates ($placeholders) + load_prompt()
    ingest/            pdf.py, describe.py, harvest.py, extract.py, index.py, pipeline.py
    retrieval/         search.py (FTS5 search over slides)
    web/               search.py (grounded Google Search via Gemini)
    learner/           mastery.py, scheduler.py, policy.py, summary.py
    checks/            generate.py (rubric + question), judge.py (LLM judge), grading.py
    tutor/             phases.py, state.py, prompt.py, tools.py, router.py, graph.py
    session/           planner.py (proposes a plan), outer.py (SessionRunner)
    sims/              contract.py, generate.py (model ladder), verify.py (headless check), jobs.py, suggest.py
    sidechat/          chat.py
    topics/            open_topic.py (no-PDF topics)
    api/               main.py, sse.py, routes/courses.py, routes/study.py, routes/sims.py
  tests/               pytest, FakeLLM only (no network)
  evals/               live Gemini evals: golden concepts, judge set, tutor scenarios
```

Runtime data lives in `data/` at the repo root (git-ignored): `feynman.db` (learner model + content), `checkpoints.db` (LangGraph session state), `pdfs/<course>/`, `pages/<document>/<n>.png`.

---

## 2. Request flow

```
Browser ──HTTP/SSE──▶ api/routes ──▶ SessionRunner (outer loop) ──▶ tutor graph (LangGraph)
                         │                    │                         │ tools
                         │                    ▼                         ▼
                         │             learner/ (mastery, FSRS)   checks/ (rubric, judge, grading)
                         ▼                    ▲                   retrieval/ · web/
                   ingest/pipeline ───────────┴──── SQLite: feynman.db (learner model + content)
                   (background task)                SQLite: checkpoints.db (session state only)
```

Two stores, on purpose:
- `feynman.db` is the **durable learner model** and course content. It outlives sessions and graph refactors.
- `checkpoints.db` holds **disposable session state** (LangGraph checkpoints). Nothing reads mastery from it.

Every unit of work (request, background task, tool call) opens its own SQLite connection via `deps.db()` (WAL mode).

---

## 3. LLM layer (`llm/`)

- `types.py`: provider-neutral `Message` / `Part` / `FunctionCall` / `ToolSpec` / `LLMResponse`. They round-trip through JSON, so they can be stored in checkpoints and SQLite.
- `client.py`: `LLMClient` protocol + `GeminiClient`.
  - `generate(purpose, model, messages, system, tools, response_schema, google_search, temperature)`.
  - Structured output: pass a pydantic model as `response_schema`; the parsed object is in `resp.parsed`.
  - **Thought signatures:** Gemini 3 returns opaque signatures on parts; they are stored (base64) on `Part.thought_signature` and replayed unchanged. Always append the model's full returned message to history.
  - Retries 429/5xx with backoff. Every call is logged to `llm_calls` for cost tracking (`make usage`): purpose, model, input / output / thinking / cached / tool-prompt tokens, search queries, thinking level, latency, error and `cost_usd`. Thinking tokens are billed as output but are not in `candidates_token_count`, so they are logged separately. `db_call_logger` computes `cost_usd` when the call is logged, from the price table in `pricing.py` (update it when prices change; past rows keep their cost). A model missing from the table gets `NULL`, never a guess, and so do rows logged before migration 004. Grounding searches are billed per query (5,000 free per month), so they are counted rather than priced per call.
  - **Raw payloads:** the exact request (system prompt, messages with thought signatures, tool specs, response schema, search flag, temperature, thinking level; images as file paths, not bytes) and response (message, sources, finish reason; `NULL` when the request failed) of every call go to `llm_payloads`, written in the same transaction as the `llm_calls` row. The response is logged before structured output is parsed, so a parse failure keeps the text that caused it. Read them with `python -m feynman.cli calls list [--session N] [--purpose P]` and `calls show ID [--json]`.
- `scope.py`: `llm_scope(session_id, concept_id)` tags calls with the study session and concept (`llm_calls.session_id/concept_id`), read by `db_call_logger`. It is a context variable, so it is set only around synchronous code with no `yield` inside: the tutor graph's `tutor` and `tools` nodes, each side-chat model call and tool call, and a simulation build. Ingest, extraction and open-topic drafting stay unscoped.
- `fake.py`: `FakeLLM` for tests: `queue(purpose, text=…, calls=[(name, args)], parsed=…)` or `handle(purpose, fn)`. Raises if a purpose has no scripted reply.

Model roles (`config.py`, overridable in `.env`):

| Setting | Default | Used for |
|---|---|---|
| `TUTOR_MODEL` | `gemini-3.1-pro-preview` | Tutor dialogue, open-topic research |
| `UTILITY_MODEL` | `gemini-3.8-flash` | Figure descriptions, extraction, merge, rubrics, check questions, judge, web search |
| `CHEAP_MODEL` | `gemini-3.5-flash-lite` | Side chats |
| `JUDGE_MODEL` | empty = `UTILITY_MODEL` | Grading only. Separate so the one writer of mastery does not change when the utility model does |
| `JUDGE_SAMPLES` | `1` | Judge runs per answer. Above 1 the middle verdict is kept and disagreement marks the grade uncertain; costs that many judge calls |
| `THINKING_LEVELS` | `{}` | JSON map from LLM purpose to thinking level, e.g. `{"sidechat":"low"}`. Purposes not listed use the model's default (high, dynamic, on Gemini 3). Not every model accepts every level; an unsupported one fails as an API error |

Model ids change often; verify against https://ai.google.dev/gemini-api/docs/models.

**Web search** (`web/search.py`) is a normal function tool whose implementation makes a *separate* grounded request with only `google_search`; sources come from grounding metadata. (Gemini 3 can combine built-in search with function calling in one request via `ToolConfig.include_server_side_tool_invocations`; we chose the separate call for portability and testability.)

**Prompts** live in `feynman/prompts/*.md` and use `string.Template` placeholders (`$name`; write `$$` for a literal `$`). Load with `load_prompt("judge", name=…, …)`.

---

## 4. Ingestion (`ingest/`)

`pipeline.ingest_document(deps, document_id)` runs as a FastAPI background task (or from the CLI):

1. **Render** (`pdf.py`): PyMuPDF per page → text layer, PNG at `RENDER_DPI` (150), links (deduped, wrapped URLs dropped). A page is **figure-heavy** if text < 150 chars, it has embedded images, or > 10 vector drawings (calibrated on PSR week 3).
2. **Describe** (`describe.py`): figure-heavy pages go to the vision model (image + text) in parallel (`DESCRIBE_WORKERS`). Returns a factual description or `NO_FIGURE`.
3. **Index + harvest**: pages are stored and indexed in FTS5 (`pages_fts`, porter tokenizer, text + figure description). `harvest.py` collects the lecturer's own questions (sentences ending in `?`, re-joining wrapped lines, keeping "Hint:" follow-ups).
4. **Extract** (`extract.py`): one structured-output call per deck over all pages → concepts (name, summary, pages, prereqs, external prereqs) and question→concept links.
5. **Merge**: if the course already has concepts, a merge call decides for each new concept "same as existing id" (link pages) or new (append). Serialized with a lock so parallel uploads can't duplicate concepts. Learner-reviewed concepts are never renamed or removed.

Status and progress text are written to `documents.status/progress/error`; failures are shown in the UI and can be retried (`POST /api/documents/{id}/retry`).

Citations are `[<short_name> p.<n>]`, where `short_name` is the leading token of the filename (`w03-01 Search….pdf` → `w03-01`).

---

## 5. Learner model (`learner/`, `db/migrations/001_init.sql`)

Every table and column is described in [`DATABASE.md`](DATABASE.md). Main tables: `courses`, `documents`, `pages` (+ `pages_fts`), `harvested_questions`, `concepts`, `concept_pages`, `concept_sources`, `prerequisites`, `external_prereqs`, `concept_state`, `rubrics`, `checks`, `errors`, `router_log`, `sessions`, `session_events`, `sidechat_messages`, `tangents`, `llm_calls`, `simulations` (migration `002_simulations.sql`, which also adds `concepts.sim_idea` and `router_log.simulation_used`). Migration `003_sidechat_threads.sql` adds `sidechat_messages.thread`. Migration `004_llm_cost.sql` adds the token, thinking-level and cost columns to `llm_calls`; `005_llm_payloads.sql` adds `llm_payloads` and `llm_calls.session_id/concept_id`.

### Mastery (`mastery.py`) — the only writer of `concept_state.mastery`

```
pass:  spaced_passes 0 ──▶ 1                       (passed_once)
       spaced_passes n ──▶ n + 1   only if: different session AND later calendar day than the last counted result
       spaced_passes ≥ 3 (MASTERY_PASSES) ──▶ mastered, otherwise passed_once
fail:  any ──▶ learning, spaced_passes − 1 (not below 0)
```

Why three: FEYNMAN_DESIGN §13.3. A pass on the same day as a fail lifts the concept out of `learning` but does not add a spaced pass.

- `apply_check_result(conn, check_id)` refuses non-final checks.
- It stores the pre-check state on the check (`prior_state_json`) so `apply_override()` can restore it and re-apply with the learner's verdict. Only the latest final check of a concept can be overridden.

### Scheduling (`scheduler.py`)

FSRS (`fsrs` package; card stored as JSON). Rating per resolved check: fail → Again; pass on attempt 2, or a pass the learner marked as a guess → Hard; pass on attempt 1 → Good, or Easy if score ≥ 0.9. In have-to mode with an exam date, `due_at` is capped at 09:00 on the day that lies 15% of the remaining days before the exam, and at the latest the day before (`EXAM_GAP_FRACTION`, FEYNMAN_DESIGN §13.6).

### Teaching style (`policy.py`, FEYNMAN_DESIGN §6)

| Direct prerequisites | Style | Entry phase |
|---|---|---|
| any `unseen` (incl. promoted background) | `diagnose_prereqs_first` | `PREREQ_CHECK` |
| any `learning` | `worked_example` | `EXAMPLES` |
| all ≥ `passed_once` | `socratic` | `PROBE` |

`promote_external_prereqs()` turns assumed background ("STRIPS") into a real concept (`source='llm'`) the first time a dependent concept is studied, so its diagnostic result is remembered.

`summary.py` builds a short text summary (counts, frequent failure types, recent mistakes, weak prereqs) injected into prompts.

---

## 6. Checks (`checks/`)

- `generate.py`: rubric per concept (key ideas + misconceptions), cached in `rubrics`, grounded in the concept's pages (or a web search for open topics); one question per check item (quiz / explain_back / diagnostic), preferring the lecturer's harvested questions. `make_check_question` returns the question **and a reference answer**, and is given the questions already asked on the concept so it writes a different one.
- `judge.py`: `JudgeVerdict{reasoning, ideas[{idea, evidence, demonstrated}], misconceptions, failure_type, error_description, feedback_for_tutor}` at temperature 0. The judge reasons first and decides each numbered key idea separately; `score_verdict()` computes the score in code: share of key ideas demonstrated minus 0.25 per misconception. (A verdict with no `ideas` falls back to its own `score`/`rubric_hits`; tests use that.) "I understand"-type answers demonstrate nothing.
- `grading.grade_attempt()`: runs the judge (`JUDGE_SAMPLES` times, keeping the middle verdict), marks the grade `uncertain` when the score is within 0.1 of the pass mark or the runs disagree, stores the learner's `confidence` and the `reference_answer`, persists the attempt, closes open `router_log` rows for the concept (`resolved` = this attempt passed), logs `errors` + a new `router_log` row on failure, and calls `apply_check_result` when the item is **final**: passed, diagnostic (one attempt), or second attempt (`MAX_ATTEMPTS = 2`). Pass threshold: `JUDGE_PASS_THRESHOLD` (0.7).

---

## 7. Tutor (`tutor/`)

### Graph (`graph.py`)

```
START → tutor ─┬─ function calls ───▶ tools ──▶ tutor
               ├─ text, phase DONE ─▶ END
               ├─ empty reply ──────▶ nudge ──▶ tutor
               └─ text ─────────────▶ await_learner (interrupt) ──▶ tutor
```

- `tutor` builds the system prompt every turn (`prompt.py` + `prompts/tutor.md`: concept, pages, harvested questions, learner summary, mode rules, style rules, phase goal, open check, router guidance) and calls `TUTOR_MODEL` with the tutor tools.
- `tools` runs each call, merges state updates, emits UI events; tool exceptions are returned to the model as errors. Max `MAX_TOOL_ROUNDS_PER_TURN` (8) per learner turn.
- `await_learner` calls LangGraph `interrupt()`; the API resumes it with `Command(resume=text)`.
- UI events are emitted with `get_stream_writer()` (`stream_mode="custom"`).
- Checkpointer: one `SqliteSaver` on `checkpoints.db`; `thread_id = "<session_id>:<concept_id>"`.

Messages in state are dicts with a `source` tag: `learner`, `system` (notes the learner didn't write), `sim` (what the learner did in a simulation), `tool`, `model`. Only `learner` messages are ever graded.

### Tools (`tools.py`)

| Tool | Tutor | Side chat | Notes |
|---|---|---|---|
| `search_course(query)` | ✓ | ✓ | FTS5; returns `cite_as` labels |
| `get_pages(page_ids)` | ✓ | ✓ | Restricted to the session's course |
| `search_web(query)` | ✓ | ✓ | Grounded search, returns sources |
| `log_tangent(text)` | ✓ | ✓ | Saved to `tangents` |
| `read_learner_summary()` | | ✓ | |
| `start_check(kind, prereq_id?)` | ✓ | | `diagnostic` only in PREREQ_CHECK; `quiz`/`explain_back` only in CHECK |
| `submit_answer_for_grading()` | ✓ | | **No arguments:** grades the learner's own messages since the question, verbatim, with the confidence they sent. The result tells the tutor to explain a pass the learner was unsure of, and to spell out the contrast after a confident error; once the check is resolved it also carries the reference answer |
| `show_simulation(idea?)` | ✓ | | Only in EXAMPLES, or DIAGNOSE after a `wrong_model` failure; once per lesson; see §8a |
| `advance_phase(to, reason)` | ✓ | | Validated by `phases.py` |

Grading results come back to the model with an `instruction` (hint after attempt 1, worked example + router guidance after attempt 2, advance to FORMAL on pass, next diagnostic or entry phase after diagnostics). After a final failure the code itself moves the phase to `DIAGNOSE`.

### Phases (`phases.py`)

```
PREREQ_CHECK → PROBE | EXPLAIN | EXAMPLES
PROBE        → EXPLAIN | EXAMPLES | CHECK
EXPLAIN      → EXAMPLES
EXAMPLES     → CHECK | EXPLAIN
CHECK        → FORMAL | MAKE_SOMETHING | DONE   (after a pass)
             → DIAGNOSE                         (after a final fail)
DIAGNOSE     → EXAMPLES | EXPLAIN | CHECK | DONE
FORMAL       → CHECK | MAKE_SOMETHING | DONE
MAKE_SOMETHING → DONE
```

Guards: no leaving a phase with an open check; PREREQ_CHECK can't be left with pending diagnostics; FORMAL needs a passed check in this run; MAKE_SOMETHING is want-to only; DONE needs a graded check, and in have-to mode a pass also needs FORMAL (not in a review).

**Reviews.** `session/outer.py:is_review` is true for a concept that is `passed_once` or `mastered`, or `learning` with a resolved non-diagnostic check (taught before). A review enters at `CHECK` with `state.review = True` and no prerequisite diagnostics; a pass goes straight to `DONE`. The tutor is told not to name or recap the concept before the answer (FEYNMAN_DESIGN §13.1).

**Pacing.** `phases.TURN_BUDGET` gives each teaching phase a number of learner replies per mode. `await_learner` counts them in `state.phase_turns` (reset on every phase change); past the budget `prompt.pacing_line` adds a "Pacing:" instruction telling the tutor to answer briefly and advance. It never blocks the learner (§13.2).

### Router (`router.py`, FEYNMAN_DESIGN §8.2)

`failure_type` (from the judge) → `(response_name, guidance)`. The guidance goes into the next system prompt; `router_log.resolved` records whether the next check on that concept passed. Stats appear on the Progress tab.

---

## 8. Sessions (`session/`)

- `planner.propose_plan()`: due reviews first (most overdue first), then unseen concepts in syllabus order whose prereqs are not `learning` (promoted background concepts are excluded), sized to the time budget (8 min/review, 15 min/new). Mode = course default. With `practice=True` it proposes a practice exam instead: every studied concept, weakest first, due or not (§13.6).
- `outer.SessionRunner`: `create` → `start(concept_ids, mode)` → `send(text)` / `retry()` / `end()`. On each concept: promote external prereqs, compute style and entry phase, seed state, run the graph until it interrupts or ends; on DONE emit `concept_done`, advance `current_index`, start the next concept or finish the session. A per-session lock rejects concurrent turns. Every event is persisted in `session_events` so the Study screen can reload. Starting a session closes the course's other open sessions (`repo.close_open_sessions`): `ended_at` becomes their last event's time and they get a `session_done` event with reason `superseded by session N`, so sessions the learner never ended don't stay open.
- `sidechat/chat.py`: a plain tool loop on `CHEAP_MODEL` with read-only tools; history in `sidechat_messages`; events persisted on the `side` channel. A session can have several **threads**: each has its own history, and every side event carries `thread` (events from before threads existed count as thread 1). The route refuses side chat with **409** while a graded check is open, because a side answer could hand over the check's answer (FEYNMAN_DESIGN §5.3).

---

## 8a. Simulations (`sims/`, FEYNMAN_DESIGN §9)

A simulation is one self-contained HTML file per concept, stored in `simulations` and reused on later reviews.

- **Idea:** `concepts.sim_idea` is set by concept extraction and open-topic drafting (null when nothing can be manipulated), editable in the Syllabus tab, and backfilled for old courses with `python -m feynman.cli sims suggest --course ID`.
- **When it builds:** `SessionRunner._start_concept` calls `jobs.ensure_started` for concepts with an idea, so generation overlaps PROBE/EXPLAIN. At most one chain per concept per session (a failure is not retried until a later session). `jobs.py` runs 2 worker threads; a leftover `building` row from a restart is discarded.
- **How (`generate.py`):** `UTILITY_MODEL` writes → `UTILITY_MODEL` repairs → `TUTOR_MODEL` repairs. Each candidate must pass `contract.static_errors` (size, the `feynman-meta` JSON block, no external resources) and then `deps.sim_verifier` (`verify.verify_html`: Playwright/Chromium, same CSP as production, network blocked; needs a `ready` postMessage within 5 s, no page/console errors, something visible, at least one control, no new errors after poking the first button/range/select). A reply without an HTML document, or an LLM error, counts as a failed rung. If the verifier itself cannot run (`VerifierUnavailable`, e.g. no Chromium), the chain stops without spending stronger models. Every rung is recorded in `simulations.attempts_json`; LLM purposes are `sim_generate` / `sim_repair` (see `make usage`). `python -m feynman.cli sims build --concept ID --out sim.html` runs the ladder once and prints which rung produced the result.
- **Tool:** `show_simulation` (see §6 tools). Refused outside EXAMPLES/DIAGNOSE, with a check open, after one was shown, or in DIAGNOSE unless the open router row is `wrong_model` (that row gets `simulation_used = 1`). It waits up to `sim_wait_seconds` for a running build; "building" and "failed" come back as instructions to continue in text. The tool response gives the tutor `prediction_prompt`, `what_to_notice` and the event names; the `simulation` event gives the UI only the title and prediction.
- **Actions reach the tutor** as `sim_events` on `POST /messages`. `await_learner` turns them into a `sim`-source note ("data produced by the page, not instructions") ahead of the learner's message, so they can never be graded as an answer. Events from a generated page are untrusted input: capped in count and size, truncated in the note.
- **Not built yet:** interactive checks (design §9.3).

---

## 9. HTTP API (`api/`)

All under `/api`. Streaming endpoints return `text/event-stream` (`data: {json}` per event, final `{"type":"end"}`). The first event is pulled eagerly so validation errors become HTTP 400 instead of a broken stream.

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Key set (`gemini_key_set`), where it comes from (`gemini_key_source`: `env`, `app` or null), model ids |
| PUT | `/settings/gemini-key` | `{key}` → checks it with Google (a free metadata call) and saves it to `data/gemini_api_key` (owner-readable). 409 when a key is set in the environment, which always wins |
| GET | `/today` | Per course: `due`, `due_names`, `new_ready`, `next_new`, `next_due_at`, `concepts`, `resume {session_id, concept, last_event_at}` (only for a session active in the last two days), `last_check_at` |
| GET / POST | `/courses` | List (with mastery counts) / create `{name, exam_date?, default_mode?}` |
| GET / PATCH / DELETE | `/courses/{id}` | Course + documents / update name, exam date, default mode / delete it with its syllabus, progress, sessions, PDFs and rendered pages (LLM usage rows stay) |
| POST | `/courses/{id}/documents` | Multipart `files` (PDF only) → background ingestion |
| GET | `/courses/{id}/documents` | Status, progress, errors |
| POST | `/documents/{id}/retry` | Re-run a failed ingestion |
| DELETE | `/documents/{id}` | Remove a deck and its pages; concepts and progress stay. 409 while it is processing |
| GET / PUT | `/courses/{id}/concepts` | Syllabus (with `sim_idea`, `sim_status`) / replace it (`{concepts:[{key, name, summary, prereq_keys, external_prereqs, page_ids?, sim_idea?}], accept}`; an omitted `sim_idea` keeps the stored one, a changed one discards the built simulation; list order = syllabus order; omitted concepts are archived; cycles rejected) |
| GET | `/pages/{id}`, `/pages/{id}/image` | Slide text, figure description, PNG |
| GET | `/courses/{id}/pages/lookup?short_name=&page_no=` | Resolve a citation |
| POST | `/topics` | `{request}` → open-topic course with drafted concepts |
| POST | `/courses/{id}/sessions` | `{minutes?, practice?}` → `{session_id, proposal}`; `practice` plans a practice exam |
| POST | `/sessions/{id}/start` | SSE · `{concept_ids, mode}` |
| POST | `/sessions/{id}/messages` | SSE · `{text?, sim_events?, confidence?}` (text or events required; ≤ 50 events, ≤ 20 KB; `confidence` is `low`, `medium` or `high` and is stored with the graded answer) |
| POST | `/sessions/{id}/retry` | SSE · resume a failed turn |
| POST | `/sessions/{id}/end` | End early |
| POST | `/sessions/{id}/sidechat` | SSE · `{text, thread?}`; no `thread` starts a new one. 409 while a check is open |
| GET | `/sessions/{id}` | Session, persisted events, tutor state (`phase`, `awaiting_learner`, `can_retry`, `open_check {kind, concept, attempts}` or null) |
| GET | `/courses/{id}/sessions` | Up to 50 started sessions, newest first: `concepts` (names in plan order), `current_index`, `ended_at`, `last_event_at`, `cost_usd`, `checks`, `checks_passed`. Open ones (`ended_at` null) can be resumed |
| POST | `/checks/{id}/override` | `{passed, reason}` |
| GET | `/courses/{id}/progress` | Per-concept state, last check, recent errors, router stats |
| GET / PATCH | `/courses/{id}/tangents`, `/tangents/{id}` | List / promote or dismiss |
| GET | `/simulations/{id}/html` | The generated page, with a strict CSP; loaded by a sandboxed iframe |
| GET | `/concepts/{id}/simulation` | Status, idea, meta, rungs used |
| GET | `/usage` | LLM calls, tokens and cost by purpose and model (`repo.usage_summary`) |
| GET | `/sessions/{id}/usage` | The same for one study session |

**Event types** (main channel unless noted): `concept_started {concept_id, name, index, total, style, phase, review}`, `message {role: tutor|learner|assistant, text}`, `phase {phase, reason}`, `check_started {kind, question, concept}`, `check_result {check_id, concept, kind, passed, final, score, attempt_no, mastery, spaced_passes, passes_needed, counted, due_at, failure_type, confidence, uncertain, key_ideas}` (`key_ideas` is `[{idea, shown}]` once the check is resolved and null before, so a first failed attempt does not reveal the answer), `sources {sources}`, `tangent {text}`, `simulation {sim_id, concept, title, prediction_prompt}`, `sim_report {count}`, `concept_done {concept_id, mastery, due_at}`, `session_done`, `error {message, retryable?}`; stream-only: `awaiting_learner`, `end`. The side chat uses `message`, `sources`, `tangent`, `error`, each with `thread`.

When `frontend/dist` exists, `main.py` also serves the built SPA (unknown `/api/*` paths still 404).

---

## 10. Configuration

`.env` at the repo root (see `.env.example`): `GEMINI_API_KEY`, `FEYNMAN_DATA_DIR` (relative paths resolve from the repo root), `TUTOR_MODEL`, `UTILITY_MODEL`, `CHEAP_MODEL`, `JUDGE_MODEL`, `JUDGE_SAMPLES`, `THINKING_LEVELS`, `FEYNMAN_EVAL_PDF_DIR`. Other knobs in `config.py`: `render_dpi`, `judge_pass_threshold`, `default_session_minutes`, `minutes_per_review`, `minutes_per_new_concept`, `max_tool_rounds_per_turn`, `describe_workers`, `sims_enabled`, `sim_wait_seconds`.

---

## 11. Testing and evals

- `make test` → `pytest` with `FakeLLM` (no network). `tests/conftest.py` provides `deps` (temp data dir), `conn`, and helpers (`make_course`, `make_concept` with a slide page, `make_session`, `insert_final_check`).
  - `test_learner.py`: mastery transitions, three spaced passes, the one-pass penalty, overrides, FSRS mapping (including confidence), exam cap and its spacing, policy, planner, practice exam.
  - `test_tutor.py`: a full scripted lesson through the graph (diagnostic, refused phase jumps, "makes sense", two failures → DIAGNOSE, router resolution, FORMAL before DONE), verbatim grading, retry after LLM failure, retrieval-first reviews, pacing, per-idea scoring with confidence and a reference answer, varied questions.
  - `test_sims.py`: contract checks, the generation ladder (which model on which rung, repair prompts, outage handling), one chain per concept per session, the tool's slots, an end-to-end session with simulation actions, backfill.
  - `test_verify.py`: the real headless check on good and broken pages (skipped without Chromium).
  - `test_api.py`: upload → ingestion → concept editing → session over SSE → side chat isolation and threads → side chat 409 while a check is open → override; `/today`, deleting a deck and a course, saving a key from the app; deck merging; failed ingestion + retry; open topics; validation.
- `make eval` → `evals/run_evals.py` against live Gemini, each run in a fresh `evals/results/<stamp>/`:
  - extraction vs `evals/golden/psr_week3_concepts.json` (target ≥ 14/16 concepts, ≥ 70% page overlap, figure descriptions present);
  - judge vs `evals/judge_set.jsonl` (target ≥ 85% agreement; labels are drafts until the owner reviews them);
  - tutor scenarios in `evals/tutor_scenarios.yaml` (deterministic state checks + an LLM grader).

---

## 12. Extending

- **New tutor tool:** add a `ToolSpec` and an implementation returning `ToolResult(response, updates, events)` in `tutor/tools.py`, register it in `TUTOR_IMPL`/`TUTOR_TOOLS` (and `SIDECHAT_*` only if it is read-only), mention it in `prompts/tutor.md`, and add a FakeLLM test. Never let a tool write `concept_state` directly; go through `checks.grading` / `learner.mastery`.
- **New phase or transition:** edit `ALLOWED` and the guards in `tutor/phases.py`, the phase goal in `tutor/prompt.py`, and `PHASE_LABEL` / `PHASE_ORDER` in the frontend.
- **Schema change:** add `db/migrations/00N_*.sql`; `migrate()` applies new files in order on startup.
- **Another LLM provider:** implement `LLMClient.generate` with the same neutral types; nothing else imports `google.genai`.
