# Database

Feynman stores everything locally in two SQLite files under `FEYNMAN_DATA_DIR` (default `data/`):

| File | What it holds | Can it be deleted? |
|---|---|---|
| `feynman.db` | Courses, slides, concepts, the learner model, sessions, transcripts, LLM call log | **No.** This is the durable record |
| `checkpoints.db` | LangGraph state of the tutor, so an open session can resume | Yes, but open sessions lose their place |

The schema is built by the migrations in `backend/feynman/db/migrations/` (`001_init.sql` … `006_spaced_passes_confidence.sql`), applied in order at startup (`db/conn.py:migrate`); `schema_version` records which ones ran. Data access lives in `backend/feynman/db/repo.py`. Times are ISO-8601 UTC strings; booleans are `0`/`1`; columns ending in `_json` hold JSON text.

Open it directly with `sqlite3 data/feynman.db`.

---

## Course materials

### `courses`
A course with slides, or an open topic with no materials.

| Column | Description |
|---|---|
| `id` | Primary key |
| `name` | Course name, e.g. "Planning, Search & Reasoning" |
| `exam_date` | Exam date (`YYYY-MM-DD`); caps review dates in have-to mode. NULL if none |
| `default_mode` | `have_to` (exam-driven) or `want_to` (curiosity-driven); a course with an exam date defaults to `have_to` |
| `has_materials` | 1 for a course with PDFs, 0 for an open topic (FEYNMAN_DESIGN §8.1) |
| `created_at` | When it was created |

### `documents`
One uploaded PDF.

| Column | Description |
|---|---|
| `id` | Primary key |
| `course_id` | Course it belongs to |
| `filename` | Original file name |
| `short_name` | Short label used in citations, e.g. `w03-01` |
| `path` | Where the PDF is stored on disk (`data/pdfs/`) |
| `sha256` | Hash of the file contents (its first 12 characters prefix the stored file name) |
| `page_count` | Number of pages |
| `status` | `pending`, `processing`, `ready` or `failed` |
| `progress` | Human-readable ingest progress, shown while processing |
| `error` | Why ingest failed, if it did |
| `extraction_json` | The concept-extraction result for this deck, before merging into the course |
| `created_at` | Upload time |

### `pages`
One slide/page of a PDF. The unit of retrieval and citation.

| Column | Description |
|---|---|
| `id` | Primary key |
| `document_id` | PDF it comes from |
| `page_no` | Page number (1-based) |
| `text` | Text layer of the page |
| `image_path` | Rendered PNG of the page (`data/pages/`) |
| `is_figure_heavy` | 1 when the meaning is mostly in a figure (little text, images or many drawings) |
| `figure_description` | Vision-model description of the figure, for figure-heavy pages |
| `links_json` | External links found on the page (papers, blogs, videos) |

### `pages_fts`
Full-text search index (SQLite FTS5, BM25) over pages; used by `search_course`.

| Column | Description |
|---|---|
| `page_id` | The page this row indexes (not searchable itself) |
| `text` | Page text |
| `figure_description` | Figure description, so figures are searchable too |

### `harvested_questions`
Questions the lecturer wrote on slides ("Q: Is H1 true?"); reused as probe and check material.

| Column | Description |
|---|---|
| `id` | Primary key |
| `page_id` | Page the question appears on |
| `text` | The question |
| `concept_id` | Concept it was matched to, if any |

---

## Concepts and prerequisites

### `concepts`
One thing to learn. Extracted from slides, drafted for open topics, or added by the learner.

| Column | Description |
|---|---|
| `id` | Primary key |
| `course_id` | Course it belongs to |
| `name` | Concept name |
| `summary` | One- or two-sentence summary |
| `source` | Where it came from: `pdf`, `web`, `llm` (e.g. promoted background) or `learner` |
| `position` | Order in the syllabus |
| `reviewed_by_learner` | 1 once the learner has reviewed the concept list |
| `archived` | 1 when removed from the syllabus (kept so history stays valid) |
| `sim_idea` | What a simulation for it could let the learner manipulate; NULL if nothing fits (§9.1) |

### `concept_pages`
Which slides teach which concept.

| Column | Description |
|---|---|
| `concept_id` | Concept |
| `page_id` | Page that covers it |

### `concept_sources`
Web sources for a concept (open topics, or verification).

| Column | Description |
|---|---|
| `id` | Primary key |
| `concept_id` | Concept |
| `url` | Source URL |
| `title` | Source title |

### `prerequisites`
Prerequisite links between concepts in the same course.

| Column | Description |
|---|---|
| `concept_id` | The concept |
| `prereq_id` | A concept that must come before it |

### `external_prereqs`
Assumed background that isn't a concept yet (e.g. "STRIPS" from an earlier week). Promoted into a real concept the first time a dependent concept is studied.

| Column | Description |
|---|---|
| `concept_id` | The concept that needs it |
| `name` | Name of the background topic |

---

## Learner model

### `concept_state`
The learner's mastery and review schedule per concept. Only `learner/mastery.py` writes `mastery`.

| Column | Description |
|---|---|
| `concept_id` | Concept (one row each) |
| `mastery` | `unseen`, `learning`, `passed_once` (1 or 2 spaced passes) or `mastered` (3) |
| `spaced_passes` | Passed checks that counted: each in a different session and on a later day than the one before. A failed check takes one away (migration 006) |
| `passed_once_session_id` | Session of the last result that counted (the last counted pass, or the last fail), so the next pass can be checked for "different session" |
| `passed_once_at` | Time of that result, for "later day" |
| `fsrs_card_json` | FSRS spaced-repetition card (stability, difficulty, reps, lapses, …) |
| `due_at` | Next review time (capped before the exam in have-to mode) |
| `last_review_at` | Last time a check on it was resolved |

### `rubrics`
What a good answer contains, generated per concept from its slides; the judge grades against it.

| Column | Description |
|---|---|
| `id` | Primary key |
| `concept_id` | Concept |
| `key_ideas_json` | Ideas a passing answer must show |
| `misconceptions_json` | Common wrong beliefs to watch for |
| `source_page_ids_json` | Pages the rubric was grounded in |
| `created_at` | When it was generated |

### `checks`
Every graded answer: the only evidence that changes mastery.

| Column | Description |
|---|---|
| `id` | Primary key |
| `concept_id` | Concept being checked |
| `session_id` | Session it happened in |
| `kind` | `quiz`, `explain_back` or `diagnostic` (quick prerequisite check) |
| `prompt` | The question asked |
| `answer` | The learner's answer, verbatim |
| `attempt_no` | 1 or 2 (two attempts per check) |
| `final` | 1 if this attempt resolved the check (passed, or second failure) |
| `score` | Judge score, 0–1 |
| `passed` | 1 if `score` reached the pass threshold (0.7) |
| `rubric_id` | Rubric used |
| `rubric_hits_json` | Key ideas the answer showed |
| `misconceptions_json` | Misconceptions the answer showed |
| `failure_type` | On failure: `wrong_model`, `procedural_slip`, `missed_framing`, `forgot_fact` or `shaky_claim` |
| `feedback` | The judge's note to the tutor |
| `judge_model` | Model that graded it |
| `prior_state_json` | Concept state before this check, so an override can undo it |
| `learner_override` | Learner's own verdict (1 pass / 0 fail) when they disagree with the judge |
| `override_reason` | Why they overrode it; used to measure judge quality |
| `confidence` | `low`, `medium` or `high`: what the learner said about their answer before seeing the grade; null for older rows (migration 006) |
| `reference_answer` | The correct answer written together with the question; the judge grades against it |
| `uncertain` | 1 when the score was within 0.1 of the pass mark, or repeated judge runs disagreed |
| `created_at` | When it was graded |

### `errors`
Mistakes recorded from failed checks (feeds the learner summary).

| Column | Description |
|---|---|
| `id` | Primary key |
| `concept_id` | Concept |
| `check_id` | Failed check it came from |
| `failure_type` | Kind of mistake (same values as `checks.failure_type`) |
| `description` | What went wrong, in words |
| `created_at` | When it was recorded |

### `router_log`
Which repair the tutor used after a failure, and whether it worked (FEYNMAN_DESIGN §5.2).

| Column | Description |
|---|---|
| `id` | Primary key |
| `concept_id` | Concept |
| `failure_type` | The failure being repaired |
| `response` | Repair strategy: `alternative_explanation`, `worked_example_steps`, `cite_course_framing`, `requiz` or `source_verification` |
| `check_id_before` | The failed check |
| `check_id_after` | The next check on the concept |
| `resolved` | 1 if that next check passed, 0 if not, NULL until it happens |
| `simulation_used` | 1 if the repair included a simulation |
| `created_at` | When the repair started |

### `tangents`
Off-topic questions noted during study; candidates for new concepts.

| Column | Description |
|---|---|
| `id` | Primary key |
| `session_id` | Session where it came up |
| `course_id` | Course |
| `text` | The tangent |
| `status` | `logged`, `promoted` (became a concept) or `dismissed` |
| `concept_id` | The concept it became, if promoted |
| `created_at` | When it was logged |

---

## Sessions and conversations

### `sessions`
One study session: a proposed plan, the learner's pick, and its progress.

| Column | Description |
|---|---|
| `id` | Primary key |
| `course_id` | Course |
| `mode` | `have_to` or `want_to` |
| `proposed_plan_json` | The plan the agent proposed (items with concept, kind new/review, minutes, mastery, due date) |
| `chosen_plan_json` | The concepts the learner picked, in order; NULL until started |
| `current_index` | Which concept of the chosen plan is in progress |
| `started_at` | When studying began; NULL for a proposal never started |
| `ended_at` | When it ended: by the learner, by finishing the plan, or when a newer session of the course started |
| `created_at` | When the plan was proposed |

### `session_events`
The session transcript: everything shown on the study screen, replayed on reload.

| Column | Description |
|---|---|
| `id` | Primary key; also the order of events |
| `session_id` | Session |
| `channel` | `main` (the lesson) or `side` (side chats) |
| `type` | `message`, `phase`, `concept_started`, `concept_done`, `check_started`, `check_result`, `sources`, `simulation`, `sim_report`, `tangent`, `awaiting_learner`, `error`, `session_done` |
| `payload_json` | The event itself (text, role, phase, scores, `thread` for side events, …) |
| `created_at` | When it happened |

### `sidechat_messages`
Model-format history of each side-chat thread (what the side-chat model sees next turn).

| Column | Description |
|---|---|
| `id` | Primary key |
| `session_id` | Session |
| `thread` | Side-chat thread number within the session |
| `message_json` | One message: role and parts (text, tool calls, tool results) |
| `created_at` | When it was added |

### `simulations`
Generated interactive simulations, stored per concept and reused (§9).

| Column | Description |
|---|---|
| `id` | Primary key |
| `concept_id` | Concept it teaches |
| `session_id` | Session that triggered the build |
| `status` | `building`, `ready` or `failed` |
| `html` | The self-contained page |
| `meta_json` | Title, prediction prompt, what to notice, event names |
| `attempts_json` | Each generation/repair attempt: purpose, model, errors |
| `created_at` / `updated_at` | Created / last changed |

---

## LLM call log

### `llm_calls`
One row per model request: tokens, cost, timing.

| Column | Description |
|---|---|
| `id` | Primary key |
| `purpose` | What the call was for: `tutor`, `judge`, `rubric`, `check_item`, `sidechat`, `search_web`, `extract`, `merge`, `describe`, `topic_draft`, `sim_suggest`, `sim_generate`, `sim_repair` |
| `model` | Model id |
| `input_tokens` | Whole prompt, cached part included |
| `output_tokens` | Visible output |
| `thinking_tokens` | Reasoning tokens (billed as output) |
| `cached_tokens` | Part of the prompt served from cache (cheaper rate) |
| `tool_prompt_tokens` | Search results fed back to the model (billed as input) |
| `search_queries` | Google Search grounding queries (billed per query, 5,000 free/month) |
| `thinking_level` | Thinking level set for this purpose (`THINKING_LEVELS`); NULL = model default |
| `latency_ms` | Request time |
| `error` | API error, if the request failed |
| `cost_usd` | Token cost when logged (`llm/pricing.py`); NULL if unknown (older rows, unpriced model) |
| `session_id` | Study session it belongs to; NULL for ingest, extraction, open-topic drafting |
| `concept_id` | Concept it belongs to, when known |
| `created_at` | When it was made |

### `llm_payloads`
The exact request and response of each call, for debugging and replay. Read with `python -m feynman.cli calls show ID`.

| Column | Description |
|---|---|
| `call_id` | The `llm_calls` row |
| `request_json` | System prompt, messages, tools, response schema, search flag, temperature, thinking level (images as file paths) |
| `response_json` | Returned message, sources, finish reason; NULL when the request failed |

### `schema_version`
| Column | Description |
|---|---|
| `version` | A migration number that has been applied |

---

## `checkpoints.db` (LangGraph)

Managed by `langgraph-checkpoint-sqlite`; don't edit by hand. One thread per session and concept, `thread_id = "<session_id>:<concept_id>"`.

| Table | Description |
|---|---|
| `checkpoints` | Snapshots of the tutor's state after each step: messages (with thought signatures), phase, open check, counters |
| `writes` | Pending writes between snapshots, used to resume an interrupted step |
