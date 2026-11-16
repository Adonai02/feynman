# Feynman: project brief

A briefing document for a coding agent. It summarizes the objective of the application, the learning research behind its design, and the proposed agentic loop. Read it top to bottom before discussing architecture or writing code.

**Status of this document:** v1 is implemented (2026-10-05). A research review on 2026-11-16 changed parts of the loop, the grading and the product; those changes and their evidence are in **§13**, and the sections they touch point there. This document stays the source of truth for *why*; each section is marked as either **Decided** (stated by the project owner), **Proposed** (suggested during design discussion, open to change), or **Evidence-based** (changed in the 2026-11-16 review, with the source).

**Related documents**
- [`docs/BACKEND.md`](docs/BACKEND.md): how the backend is built: modules, data model, tutor graph and tools, phase rules, API and events, testing.
- [`docs/FRONTEND.md`](docs/FRONTEND.md): how the web UI is built: screens, API/SSE client, study screen, styling.
- [`docs/DATABASE.md`](docs/DATABASE.md): every table and column in the SQLite stores.
- [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md): the v1 build plan and where the implementation deviates from it.
- [`docs/NEXT_STEPS.md`](docs/NEXT_STEPS.md): what is planned next: cost baseline and thinking levels, open-weight models, sessions UI, storage housekeeping.

---

## 1. What Feynman is (Decided)

Feynman is an agentic study harness: the same idea as a coding agent, but built for learning instead of programming.

| Coding agent | Feynman |
|---|---|
| A repo | Course materials (slides, lecture transcripts) |
| Tools to edit and run code | Teaching tools (simulations, source verification, video search, whiteboard) |
| Tests that check the work | Checks of understanding (quizzes, explain-it-back prompts) |
| Project memory | A persistent learner state file |

### Objectives

1. **Real understanding, not outsourced thinking.** The agent leads Socratically. It makes the learner predict, derive, and explain, and corrects like a professor instead of handing over answers.
2. **Personalization that compounds.** It learns the learner's gaps over a whole master's program, not just one chat.
3. **The right tool for each confusion.** It chooses on its own between a simulation, a video segment, a quiz, or a whiteboard correction, based on what the learner is struggling with.
4. **An immediate, practical use.** The first real test is two MSAI courses this term: *Planning, Search & Reasoning* and *Advances in Deep Learning*.

### The gap it fills

Today's study tools either generate static content from uploads, or chat Socratically without tools or memory. Feynman combines the agentic loop, custom teaching tools, and a long-lived model of the learner.

---

## 2. Components (Decided)

| Component | Purpose |
|---|---|
| Course materials | Slides and lecture transcripts; the ground truth the agent teaches from |
| Interactive simulations | Let the learner manipulate a concept and see what happens |
| Source verification | Check claims against the course materials or outside sources |
| Targeted video search | Find the specific segment of a video that addresses a confusion |
| Shared whiteboard | The agent marks up the learner's own work |
| Quizzes | Retrieval checks |
| Explain-it-back prompts | The learner explains the concept in their own words |
| Learner state file | Persistent record of what is mastered, recurring mistakes, and what is still unclear |
| Side chats | Quick questions that don't derail the main study thread |

---

## 3. Two study modes (Decided in principle, details Proposed)

The owner wants Feynman to treat two situations differently, because the learner's attention differs:

- **Have to study:** a topic required for an exam or a course.
- **Want to study:** a topic the learner is curious about.

### Owner's original lesson structure (Decided)

1. An easy explanation
2. Examples that support the easy explanation
3. A complex version (optional)

---

## 4. Research summary

Findings gathered to test the lesson structure and the two modes. Sources are listed in section 12. On 2026-11-16 every row was checked against its primary source; rows whose wording changed are marked *(reworded)*, and the evidence gathered since is in §13.

### 4.1 Have to study

| Finding | Implication for Feynman |
|---|---|
| Heavy short-form video use is associated with poorer attention and inhibitory control (meta-analysis of 71 studies). The evidence is mostly cross-sectional, so it does not establish cause. | Don't assume the learner can sustain long passive sessions. |
| Disconnected short clips produced worse immediate recall than one continuous video, whether or not learners were told to remember (n = 180 and n = 185, college students). More was forgotten by the next day only when they were told to remember. The clips were unrelated travel clips, so this does not condemn all short lessons. *(reworded)* | Keep one concept thread at a time. Segments must be cumulative, not a playlist. |
| In one small quasi-experiment (n = 68, conference abstract only), four 1-minute videos drew higher engagement ratings than one 8-minute video of the same content, with no significant retention difference. The conditions differ in total length, and a null result at this size is weak evidence. *(reworded)* | Short segments of one lesson are probably fine; this is not strong support. |
| A meta-analysis of 105 randomized trials found a small gain when video replaced other teaching (g = 0.28) and a large one when it was added to it (g = 0.80). It compares video with all teaching, not with text alone. Two single trials found text equal to video on immediate comprehension, or better. *(reworded)* | The medium is not the main lever for a text-first tutor; adding a second medium helps more than swapping one. |
| Median watch time of MOOC videos was at most six minutes regardless of video length (6.9 million sessions). This measures watching, not learning. *(reworded)* | Keep explanation segments short. "Under about six minutes" is a design inference, not a learning finding; §13.2 bounds a phase by learner replies instead. |
| A fluent lecturer raises learners' confidence in what they learned without raising their test scores (illusion of learning). The studies are about delivery of recorded lectures. | Never count "that makes sense" as evidence of learning. |
| Practice testing and distributed (spaced) practice are rated high utility. Rereading, highlighting, and summarization are rated low. | Self-testing and spaced review are mandatory steps. |
| Self-determined motivation (acting from interest, curiosity and values) is associated with higher persistence and achievement. Correlational. *(reworded; source corrected)* | When the learner has to study, the format must carry attention: short chunks, built-in questions. |

### 4.2 Want to study

| Finding | Implication for Feynman |
|---|---|
| Curiosity improves memory for the answer the learner was curious about, immediately and a day later. The benefit for unrelated material was shown for faces; for incidental school-type facts a 2024 study found the opposite (worse memory after high-curiosity questions). *(reworded)* | Attention is not the bottleneck for the thing the learner is curious about. Do not rely on curiosity to carry unrelated material: one more reason tangents go to side chats. |
| Interest develops in four phases: triggered situational, maintained situational, emerging individual, well-developed individual. | Short content can trigger interest; later phases need sustained material. (Inference.) |
| Interesting but irrelevant details lower learning outcomes (small effect; 58 studies in the 2020 meta-analysis). The earlier claim that prior knowledge protects against it is not in the cited sources and was removed. *(reworded)* | Tangents are the main risk in this mode. Route them to side chats or log them. |
| Attempting a problem before instruction gives a moderate advantage for conceptual understanding and transfer (g = 0.36, 53 studies), none for procedural skills, and a reversed effect in young pupils. The benefit is for the content the attempt was about (g = 0.54), not for the rest of the lesson (g = 0.04). *(reworded)* | Start with a question the learner attempts first, aimed at the idea the explanation resolves. |
| Generative activities (self-explaining, self-testing, teaching, summarizing and others) each have evidence of improving learning, with boundary conditions; the review does not rank them above other methods. Self-explanation: g = 0.55 (64 studies). Teaching helps only when the learner expected to teach (g = 0.48 vs −0.02). *(reworded)* | End by having the learner produce something, and tell them at the start that they will. |

### 4.3 Support for the lesson structure

- **Concreteness fading:** start with concrete material and fade gradually to the abstract.
- **Worked examples:** for beginners, studying worked examples beats unaided problem solving.
- **Expertise reversal:** what helps a beginner can hinder an advanced learner, so instruction must adapt as knowledge grows.

### 4.4 Changes to the lesson structure (Proposed)

1. Add a **self-test** step after the examples. It has the strongest evidence and breaks the illusion of learning.
2. Make the **complex version required** in have-to mode, since exams test the formal version.
3. In want-to mode, add a **question first** and a **make something** step at the end.

| | Have to study | Want to study |
|---|---|---|
| 1 | Easy explanation | A question the learner attempts first |
| 2 | Two or three varied examples | Easy explanation |
| 3 | Self-test from memory | Examples |
| 4 | Complex or formal version (required) | Complex version, as deep as curiosity goes |
| 5 | Re-test a day or more later | Make something: explain, write, or build |

---

## 5. The agentic loop (Proposed)

The lesson structure becomes the inner loop per concept. The learner state file decides where to enter it. The checks play the role that tests play in a coding agent: nothing counts as learned until they pass.

```
state   = read(learner_state)
concept = due_for_review(state) or next_in_syllabus(course_materials)
mode    = "have_to" | "want_to"

1. PROBE     learner predicts or attempts first
2. EXPLAIN   easy explanation, grounded in course materials
3. EXAMPLES  concrete -> worked -> faded
4. CHECK     explain-it-back, then quiz
5. DIAGNOSE  classify the failure -> pick a tool -> back to 3 or 4
6. FORMAL    the complex version
7. UPDATE    write mastery, error pattern, next review date
```

### 5.1 Tool per step

| Step | Tool | Research basis |
|---|---|---|
| Probe | Explain-it-back prompt, whiteboard | Problem solving before instruction |
| Explain | Slides and transcripts, video search, source verification | Segments under about six minutes |
| Examples | Simulation first, then whiteboard worked examples | Concreteness fading, worked examples |
| Check | Quiz, explain-it-back | Practice testing |
| Diagnose | Agent's choice (see 5.2) | None; design guess |
| Update | Learner state file | Distributed practice |

### 5.2 Diagnose router

This is where the agent picks a tool on its own. The mapping is a design guess, not a tested result.

| Failure type | Signal | Tool |
|---|---|---|
| Wrong mental model | Bad prediction, can't picture it | Simulation |
| Procedural slip | Error in a derivation step | Whiteboard correction on the learner's own work |
| Missed the lecture's framing | Answer contradicts how the course presents it | The specific video segment |
| Forgot a fact | Knew it before, can't retrieve it | Re-quiz now, shorten the review interval |
| Disputed or shaky claim | Learner or agent is unsure of a statement | Source verification |

**Log which tool resolved which failure type** in the learner state, so the router can be evaluated with data.

### 5.3 Invariants

1. **Only checks update mastery.** A learner saying they understand never counts.
2. **Mastery requires spaced passes.** A concept is marked mastered only after three passed checks, each in a different session and on a later day than the one before (§13.3; originally two).
3. **Entry point depends on prior knowledge.** Weak prerequisites: skip the probe, start with a worked example. Strong prerequisites: skip the easy explanation, go to problems.
4. **One concept thread at a time.** Video segments are cumulative.
5. **Explanation segments stay under about six minutes.**
6. **Tangents go to side chats.**
7. **Side chats pause while a graded check is open.** A side answer could hand over the check's answer, which would break invariant 1. Enforced by the API (409) and shown in the UI.
8. **A review is a retrieval, not a lesson.** A concept studied before opens with a graded question from memory and is re-taught only if that fails (§13.1).
9. **Every check asks a new question, with a reference answer written beforehand.** The judge grades against the rubric and that answer; the tutor never solves live (§13.4).
10. **Every grade comes with an explanation,** for right answers as well as wrong ones, and feedback is about the work, not the person (§13.5, §13.7).

### 5.4 Mode parameters

| | Have to | Want to |
|---|---|---|
| Probe | Quick prediction, 1–2 minutes | Open problem, longer struggle |
| Formal step | Required | Follows the learner's curiosity |
| Check | Exam-style quiz | Teach it back or build something |
| Tangents | Deferred to side chat | Allowed, logged as new concepts |
| Review schedule | Strict, driven by exam date | Loose |

### 5.5 The loop per study type (as implemented)

Both loops start the same way: the learner's prerequisites decide the entry point (§6). They differ in the probe, the check, whether the formal version is required, and how they end. Every arrow between steps is validated in code ([`docs/BACKEND.md`](docs/BACKEND.md) §7).

**Have to study** (exam-driven)

```mermaid
flowchart LR
  S([Concept]) --> Q{Prerequisites?}
  Q -- untested --> B[Background check] --> Q
  Q -- weak --> EX
  Q -- passed --> P[Predict<br/>1–2 min]
  P --> X[Explain] --> EX[Examples<br/>worked → faded] --> C[Exam-style quiz<br/>2 attempts]
  C -- pass --> F[Formal version<br/>required] --> U([Update mastery<br/>review before exam])
  C -- fail twice --> R[Repair<br/>worked example + router] --> EX
```

**Want to study** (curiosity-driven)

```mermaid
flowchart LR
  S([Concept]) --> Q{Prerequisites?}
  Q -- untested --> B[Background check] --> Q
  Q -- weak --> EX
  Q -- passed --> P[Open problem<br/>productive struggle]
  P --> X[Explain] --> EX[Examples] --> C[Explain it back<br/>2 attempts]
  C -- pass --> F[Formal version<br/>optional, as deep as curiosity goes] --> M[Make something]
  C -- pass --> M
  M --> U([Update mastery<br/>loose review])
  C -- fail twice --> R[Repair<br/>worked example + router] --> EX
```

**Review** (any mode; a concept studied before, §13.1)

```mermaid
flowchart LR
  S([Concept due]) --> C[Question from memory<br/>concept not named<br/>2 attempts + confidence]
  C -- pass --> U([Count a spaced pass<br/>explain why it is right<br/>next review])
  C -- fail twice --> R[Repair<br/>worked example + router] --> C2[New question] --> U
```

Each teaching step also has a budget of learner replies (§13.2); past it the tutor is told to wrap up and move on, so a new concept reaches its check.

In both modes, saying "I understand" never moves the loop forward; only a graded check does. Tangents go to the side chat in have-to mode; in want-to mode the tutor may answer briefly, and both log them as candidate concepts.

---

## 6. Socratic vs. guided instruction (Decided 2026-10-05)

Objective 1 says the agent leads Socratically. The worked-example research says low-knowledge learners benefit more from guided instruction than from reduced guidance.

**Resolution:** Socratic is the default only once the learner state shows the prerequisites are in place. Otherwise, show a worked example and ask the learner to explain each step.

Operational rule (Proposed):

| Prerequisite state | Teaching style |
|---|---|
| All prerequisites `passed_once` or `mastered` | Socratic |
| Any prerequisite `learning` (attempted, not yet passed) | Worked example, learner explains each step |
| Any prerequisite `unseen`, or not in the learner model at all (e.g. from an earlier week or another course) | One quick diagnostic question on it first, then apply the rows above |

The quick diagnostic avoids a cold-start problem: on day one every concept is `unseen`, so without it the agent would walk the learner through worked examples on things they already know. A passed diagnostic counts as a check (it moves the prerequisite to `passed_once`); a failed one moves it to `learning`.

---

## 7. Architecture (Decided 2026-10-05)

Two layers. The loop's invariants are enforced by code; the conversation inside a step is free. Implementation details: [`docs/BACKEND.md`](docs/BACKEND.md) (server, tutor, data) and [`docs/FRONTEND.md`](docs/FRONTEND.md) (web UI).

- **Outer loop (plain code / small LangGraph graph):** plan session → learner picks → for each concept: run tutor → update learner model → schedule next review.
- **Inner tutor (tool-calling agent):** runs the multi-turn dialogue within a concept. The current phase (PROBE, EXPLAIN, EXAMPLES, CHECK, DIAGNOSE, FORMAL) lives in its state; phase transitions are validated by code (e.g. FORMAL and UPDATE are unreachable until a CHECK has been graded).
- **Learner model is separate from graph state.** Graph checkpoints hold session state only and are disposable. The learner model is its own durable store (SQLite) that outlives sessions and graph refactors. A short human-readable summary of it is injected into the tutor's prompt.
- **Side chats** are separate threads that can read the learner model but cannot write mastery or advance the main loop. Tangents they surface are logged as candidate concepts.

```
Web UI ── loop rail · conversation · workbench (sims, slides) · side-chat stack · session-plan picker · PDF upload
   │
API
   │
Outer loop ── plan_session → (learner picks) → run_tutor → update → schedule
   │
Tutor agent ── tools: search_course(query)   → PDF chunks with page citations
                      search_web(query)      → cited web results
                      make_check(concept)    → quiz / explain-it-back prompt + rubric
                      grade(answer, rubric)  → LLM judge, the only writer of check results
   │
Stores ── learner model (SQLite) · session checkpoints · PDF chunk index · PDFs on disk
```

---

## 8. Decisions for v1 (Decided 2026-10-05)

| Topic | Decision |
|---|---|
| User | Single user (the owner), run locally |
| Interface | Web UI. Whiteboard is **out** of v1 |
| Course materials | **PDF only** in v1 |
| Grounding | Course materials when present, plus web search. Chat must also work with no materials at all ("explain quantum mechanics to me") |
| Grading | LLM-as-judge against a per-concept rubric (key ideas + common misconceptions) and a reference answer; it decides each key idea separately and code computes the score (§13.4). Learner can override a grade; overrides are logged to measure judge quality |
| Hint ladder | **2 attempts.** After the second failed attempt, the agent shows a worked example, asks the learner to explain each step, and shortens the review interval |
| Session start | Agent proposes a plan (e.g. "3 reviews + 1 new concept, ~40 min"); learner picks any subset or overrides |
| Spacing | FSRS (desired retention 0.90), with intervals capped before the exam in have-to mode: the latest review sits 15% of the remaining days before the exam (§13.6) |
| v1 tools | Cited course retrieval, web search, quiz, explain-it-back, learner model, spaced review |
| Deferred | Whiteboard, video search, non-PDF formats. Simulations are post-v1 (§9, implemented 2026-10-20) |
| Derivations | Owner works on paper. v1: learner types the key step or result. Photo upload (vision) is a v1.1 candidate |

### 8.1 Open-topic mode (no course materials)

When the learner asks about a topic with no uploaded materials:

1. Create an ad-hoc topic (a course with no PDFs), mode defaults to want-to.
2. The agent drafts a small concept graph (5–10 concepts with prerequisites) from its own knowledge plus web search. The learner can freely edit it (add, remove, rename, reorder, change prerequisites) before studying starts and at any time after.
3. Explanations and checks cite web sources. Claims with no source are flagged as uncited.

### 8.2 Diagnose router in v1

With simulations, video and whiteboard deferred, the router maps failures onto the tools that exist:

| Failure type | v1 response |
|---|---|
| Wrong mental model | Alternative explanation + a new concrete example |
| Procedural slip | Step-by-step worked example in text; learner explains each step |
| Missed the lecture's framing | Quote and cite the relevant slide/page |
| Forgot a fact | Re-quiz now, shorten the review interval |
| Disputed or shaky claim | Source verification (course PDF, then web) |

Every resolution is still written to the router log so the mapping can be evaluated later.

### 8.3 Learner model schema (Proposed, first draft)

| Table | Key fields |
|---|---|
| `courses` | name, exam_date, default_mode, has_materials |
| `concepts` | course_id, name, summary, source (pdf / web / llm), reviewed_by_learner |
| `prerequisites` | concept_id, prereq_id |
| `concept_state` | concept_id, mastery (unseen / learning / passed_once / mastered), FSRS fields (stability, difficulty, due, last_review, reps, lapses) |
| `checks` | concept_id, session_id, type (quiz / explain_back), prompt, answer, score, rubric_hits, misconceptions, judge_model, learner_override |
| `errors` | concept_id, check_id, failure_type, description |
| `router_log` | concept_id, failure_type, response, resolved, next_check_id |
| `sessions` | mode, proposed_plan, chosen_plan, started_at, ended_at |
| `tangents` | text, source_session, status (logged / promoted to concept / dismissed) |

`mastered` is only reachable through spaced passes (invariant 5.3.2). Since 2026-11-16: `concept_state.spaced_passes`, and `checks.confidence`, `checks.reference_answer`, `checks.uncertain` ([`docs/DATABASE.md`](docs/DATABASE.md)).

### 8.4 PDF ingestion (Proposed)

Findings from the first real deck (PSR week 3, 35 slides): the text layer extracts cleanly for bullets and pseudocode, but several slides carry their meaning only in a figure (the reachability graph is an image with no text; jump-point-search slides are grid diagrams whose labels "1…7, P, C" are meaningless as text). Text-only ingestion would lose them.

- **Unit = one page/slide.** Citations are `file + page`. Slides are small enough that no further chunking is needed.
- **Per page store:** text layer, rendered image, and a vision-model description for pages that are figure-heavy (little text, or embedded images / many vector drawings).
- **Harvest embedded questions.** Slides contain the lecturer's own prompts ("Q: Is H1 true? How can we prove it?"). These become PROBE and CHECK material.
- **Harvest external links** (papers, blog explainers, YouTube talks) as candidate sources for verification and, later, video search.
- **Concept extraction** runs over the whole deck and outputs concepts with page refs, prerequisites, and harvested questions. The learner reviews and edits the list, same as 8.1.

---

## 9. Simulations and interactive checks (Decided 2026-10-20, post-v1)

### 9.1 When a simulation appears

Code decides **where** a simulation is allowed; the tutor decides **whether** to use one there.

1. **Simulability is decided at ingestion.** Concept extraction adds a `sim_idea` per concept (e.g. "grid where you place walls and pick a heuristic; watch A* expand nodes") or null. The learner can edit it in the concept list, same as 8.1.
2. **Allowed slots:**
   - **EXAMPLES:** the first concrete example, when `sim_idea` is set (concreteness fading, 5.1).
   - **REPAIR:** when `failure_type == wrong_model` (router row in 5.2).
3. **Within a slot the tutor decides,** and the learner can always ask for one.
4. **Never in EXPLAIN.** A simulation the learner only watches is a fluent explanation (illusion of learning, 4.1). Every simulation comes with a prediction prompt: predict first, then manipulate.
5. **Budget:** at most one new generation per concept per session. Simulations are stored per concept and reused on later reviews, so the library grows from on-demand generation.
6. **The simulation reports back.** It posts structured events (e.g. `{set: {h: "manhattan"}, expanded: 34}`) to the tutor, so the tutor can respond to what the learner did.

### 9.2 How a simulation is generated

Cheapest first; escalate only on failure.

```
tutor calls make_simulation(spec)       spec = goal, what to manipulate, what to predict, event schema
  → UTILITY_MODEL writes one self-contained HTML file
  → headless Playwright check (plain Python, no LLM): loads, no console errors, not blank, sends "ready"
  → fail: same model, one repair with the errors fed back
  → fail: TUTOR_MODEL, one repair
  → fail: text example instead, logged in router_log
  → pass: stored per concept, rendered in a sandboxed iframe (allow-scripts, no same-origin)
```

- **Generation starts at concept start** when `sim_idea` is set, so it is ready by EXAMPLES.
- **Stays on Gemini.** An agent harness (e.g. Claude Agent SDK) or a separate planner/executor split is considered only if an eval of ~10 real PSR/ADL concepts shows the single-call path fails too often. Playwright MCP is not needed: no model drives the browser.
- **Templates later.** If several concepts share a shape (grid search, slider-driven plots, algorithm traces), the best generated simulations become templates and the model only outputs a JSON config.

### 9.3 Interactive checks (after simulations work)

A simulation in challenge mode ("place walls so BFS and A* expand the same nodes"). The final state is graded by a rule in code instead of the LLM judge, and the result still goes through `grade_attempt`, so only checks update mastery (5.3.1).

### 9.4 Next steps for simulations (2026-10-21)

First live eval (`--only sims`, 3 PSR Week 3 concepts): 3/3 passed on the first try, no repairs and no `TUTOR_MODEL` calls, 60–100 s per build, about 23k output tokens in total. Too small a sample to settle the agent-harness question.

- **Kept as is for now:** a concept's build starts when that concept starts. The first concept of a session can still reach EXAMPLES before its simulation is ready (builds take 60–100 s; the tool waits 20 s, then the tutor gives a text example).
- **Cut the wait (decide after the end-to-end test):** (1) at session start, queue builds for every concept in the plan, in order; costs about one cheap call per concept the learner never reaches. (2) Build at ingestion for every concept with a `sim_idea`; no wait at all, but pays for concepts never studied. Skip running two candidates at once: double cost for a smaller gain.
- **Speed up the eval:** `eval_sims` builds one concept after another; run them in parallel (same tokens, about 100 s instead of 4 min).
- **Bigger measurement:** raise `MAX_SIM_CONCEPTS` back to ~10 across PSR and ADL before deciding on an agent harness (§9.2).
- **Judge quality, not just "it runs":** the checker only proves the page loads and responds. Open the saved HTML in `evals/results/<stamp>/sims/` and note which ones teach badly; that points at the `sim_generate` prompt, not the retry ladder.
- **Does it help?** Compare repair pass rates with and without a simulation (`router_log.simulation_used`, Progress tab) after real study sessions.
- **Interactive checks (§9.3):** a graded challenge mode, after simulations have proven useful.
- **Smaller items:** make the sandboxed page follow the app's light/dark toggle (it follows the OS today); templates for recurring shapes (§9.2).

---

## 10. Open questions to discuss

Resolved during implementation (2026-10-05):
- **LLM provider:** Gemini via AI Studio (paid tier). Model ids live in config (`TUTOR_MODEL`, `UTILITY_MODEL`, `CHEAP_MODEL`). Cost per study session is still to be measured (`make usage`). Since 2026-10-21 every call records its thinking tokens and its cost; earlier rows left thinking out, which hid about 90% of Pro's output on a short answer. Thinking levels can be set per purpose (`THINKING_LEVELS`); all stay at the model default until evals show a lower level keeps quality.
- **Web search provider:** Gemini's built-in Google Search grounding, called as a separate request behind a `search_web` tool.
- **Frontend and retrieval stack:** Vite + React SPA; SQLite FTS5 (BM25) over slide text + figure descriptions, no vector DB in v1.
- **Mode selection:** inferred default (a course with an exam date is have-to, otherwise want-to), overridable per session.
- **Concept extraction:** one structured-output call per deck over page text + figure descriptions, then a merge call per course; the learner edits the list.
- **Simulations (2026-10-20):** generated on demand, stored per concept and reused, so a library grows over time (§9).

Changed by the 2026-11-16 review (§13): reviews recall first; phases have reply budgets; mastery takes three spaced passes; the judge decides per key idea against a reference answer; confidence is collected with graded answers; the exam cap is spacing-aware; practice exams.

Still open:
0. **Does the loop now reach the check?** In the first six weeks no started lesson did (§13.0). The measures are in §13.10; look at them after the next two weeks of real use before changing anything else.
1. **Failure classification quality.** v1 uses the judge's `failure_type`. Check it against the owner's own reading of failed answers.
2. **Evaluating the router and the product.** Router stats are logged and shown on the Progress tab (next-check pass rate per repair strategy). Also track delayed re-test pass rate, and whether the owner still uses Feynman after week 3.
3. **Course vs. standard terminology.** v1 rule (in the tutor prompt): teach in the course's terms and flag the standard usage once. Verify with the `course_terminology` eval scenario.
4. **Photo upload of paper derivations (v1.1).** When built: transcribe, the learner confirms the transcription, then the text is graded (§13.9).
5. **Reply budgets (§13.2) and the one-pass penalty for a failed check (§13.3) are design choices.** Tune them from real sessions.
6. **`JUDGE_SAMPLES`.** Try 3 on the judge eval set and compare agreement and cost before making it the default.

---

## 11. Glossary

- **Explain-it-back:** the learner explains a concept in their own words, and the agent evaluates it.
- **Concreteness fading:** teaching sequence that moves from concrete to abstract representations.
- **Expertise reversal:** techniques that help novices can hurt advanced learners.
- **Productive failure:** attempting a problem before being taught the method.
- **Seductive details:** interesting but irrelevant content that harms learning.
- **Illusion of learning:** feeling you learned from a smooth explanation without measurable gain.

---

## 12. Sources

Primary sources for section 4, replaced on 2026-11-16 (the earlier list linked to news coverage, press pages and Wikipedia; three of those links were dead). Sources for the 2026-11-16 changes are in §13.11.

**Short-form video and attention**
- Nguyen, L., et al. (2025). Feeds, feelings, and focus: A systematic review and meta-analysis examining the cognitive and mental health correlates of short-form video use. *Psychological Bulletin*, 151(9), 1125–1146. https://doi.org/10.1037/bul0000498
- Wei, M., et al. (2026). Learning via short videos impairs memory accuracy and reduces brain synchrony. *Communications Psychology*, 4. https://doi.org/10.1038/s44271-026-00476-x
- McKeown, J. (2026). Designing for attention: Comparing short-form and long-form educational videos in digital learning environments. *INTED2026 Proceedings* (abstract). https://doi.org/10.21125/inted.2026.0659

**Video, text, and length**
- Noetel, M., et al. (2021). Video improves learning in higher education: A systematic review. *Review of Educational Research*, 91(2), 204–236. https://doi.org/10.3102/0034654321990713
- Tarchi, C., Zaccoletti, S., & Mason, L. (2021). Learning from text, video, or subtitles: A comparative analysis. *Computers & Education*, 160, 104034. https://doi.org/10.1016/j.compedu.2020.104034
- Bakmaz, E., & Pavlin-Bernardić, N. (2026). Learning from text or video? The role of cognitive load and interest in knowledge acquisition. *Društvene i humanističke studije*, 11(1(29)), 907. https://doi.org/10.51558/2490-3647.2026.11.1.907
- Guo, P. J., Kim, J., & Rubin, R. (2014). How video production affects student engagement: An empirical study of MOOC videos. *Proc. Learning @ Scale*, 41–50. https://doi.org/10.1145/2556325.2566239

**Study techniques and metacognition**
- Dunlosky, J., Rawson, K. A., Marsh, E. J., Nathan, M. J., & Willingham, D. T. (2013). Improving students' learning with effective learning techniques. *Psychological Science in the Public Interest*, 14(1), 4–58. https://doi.org/10.1177/1529100612453266
- Toftness, A. R., et al. (2018). Instructor fluency leads to higher confidence in learning, but not better learning. *Metacognition and Learning*, 13(1), 1–14. https://doi.org/10.1007/s11409-017-9175-0
- Carpenter, S. K., Wilford, M. M., Kornell, N., & Mullaney, K. M. (2013). Appearances can be deceiving: Instructor fluency increases perceptions of learning without increasing actual learning. *Psychonomic Bulletin & Review*, 20(6), 1350–1356. https://doi.org/10.3758/s13423-013-0442-z
- Fiorella, L., & Mayer, R. E. (2016). Eight ways to promote generative learning. *Educational Psychology Review*, 28(4), 717–741. https://doi.org/10.1007/s10648-015-9348-9

**Sequencing instruction**
- Fyfe, E. R., McNeil, N. M., Son, J. Y., & Goldstone, R. L. (2014). Concreteness fading in mathematics and science instruction: A systematic review. *Educational Psychology Review*, 26(1), 9–25. https://doi.org/10.1007/s10648-014-9249-3
- Sweller, J., & Cooper, G. A. (1985). The use of worked examples as a substitute for problem solving in learning algebra. *Cognition and Instruction*, 2(1), 59–89. https://doi.org/10.1207/s1532690xci0201_3
- Kalyuga, S., Ayres, P., Chandler, P., & Sweller, J. (2003). The expertise reversal effect. *Educational Psychologist*, 38(1), 23–31. https://doi.org/10.1207/S15326985EP3801_4
- Sinha, T., & Kapur, M. (2021). When problem solving followed by instruction works: Evidence for productive failure. *Review of Educational Research*, 91(5), 761–798. https://doi.org/10.3102/00346543211019105

**Motivation, curiosity, and interest**
- Howard, J. L., Bureau, J., Guay, F., Chong, J. X. Y., & Ryan, R. M. (2021). Student motivation and associated outcomes: A meta-analysis from self-determination theory. *Perspectives on Psychological Science*, 16(6), 1300–1323. https://doi.org/10.1177/1745691620966789
- Gruber, M. J., Gelman, B. D., & Ranganath, C. (2014). States of curiosity modulate hippocampus-dependent learning via the dopaminergic circuit. *Neuron*, 84(2), 486–496. https://doi.org/10.1016/j.neuron.2014.08.060
- Keller, N. E., Salvi, C., Leiker, E. K., Gruber, M. J., & Dunsmoor, J. E. (2024). States of epistemic curiosity interfere with memory for incidental scholastic facts. *npj Science of Learning*, 9. https://doi.org/10.1038/s41539-024-00234-w
- Hidi, S., & Renninger, K. A. (2006). The four-phase model of interest development. *Educational Psychologist*, 41(2), 111–127. https://doi.org/10.1207/s15326985ep4102_4 (a theoretical model, not a finding)
- Sundararajan, N., & Adesope, O. (2020). Keep it coherent: A meta-analysis of the seductive details effect. *Educational Psychology Review*, 32(3), 707–734. https://doi.org/10.1007/s10648-020-09522-4

---

## 13. Evidence review of 2026-11-16: what changed and why (Evidence-based)

### 13.0 What prompted it

Six weeks after v1 the database held 8 sessions, 3 of them started, and **no graded check at all**. Every started lesson was abandoned in the examples step after several turns of probing and explaining. With no check there is no mastery, nothing comes due, and there is no reason to return: the invariant "only checks update mastery" was sound, and the loop never got that far. The transcripts also showed a tutor that praised constantly ("You nailed it!") and accepted "yes" as an answer.

Four literature reviews were run against the design (retrieval and spacing; AI tutors; motivation and sustained use; an audit of this document's own sources). Each change below names its source. Where the evidence is weak or the choice is a design guess, it says so. Sources marked † were confirmed from the abstract or a secondary summary, not the full text; check the number before quoting it elsewhere.

One caution frames all of it: the best long-run trials of AI tutors find small effects (0.06–0.08 SD per year for Khanmigo; no effect on a standardized test in the 2026 LearnLM trial, despite better delayed re-test scores), and students reliably overestimate what they learned with AI help (Bastani et al. 2025). The realistic goal is a tool that makes proven study techniques (retrieval, spacing, feedback) the path of least resistance, not a tutor that teaches faster than a good course.

### 13.1 Reviews recall first

**Before:** a due review restarted the whole lesson at the probe. **Now:** a concept that was passed before, or taught and failed, opens with a graded question from memory. A pass ends the review; only a failed review is re-taught. A concept that merely failed a background diagnostic was never taught, so it still gets the lesson.

- Retrieval practice beats restudy (g = 0.50, Rowland 2014†; g = 0.50 across 222 classroom studies, Yang et al. 2021†), more so with feedback.
- Mixing reviews across concepts helps when the learner has to work out which idea applies (g = 0.42, Brunmair & Richter 2019; d = 0.83 in a preregistered classroom trial, Rohrer et al. 2020). So a review does not name its concept until the answer is graded, in the tutor's words and on screen. New concepts are still taught one at a time: interleaving does not help while reading or explaining new material.

### 13.2 Each phase has a budget of replies

**Now:** probe, explain, examples, repair and formal each allow a set number of learner replies (have-to / want-to: probe 1 / 3, explain 2 / 3, examples 4 / 5, repair 4, formal 3 / 4). Past it, the tutor's instructions tell it to answer briefly and advance. It is advice to the tutor, not a cut-off: the learner is never stopped mid-thought.

- The numbers are a design choice; nothing in the literature gives them. The direction is supported: tutors that withhold explanations lose their learners (Deffarges et al. 2026: unrestricted chat beat Socratic hints on an immediate test and Socratic users progressively disengaged; Blasco & Charisi 2024: more engagement, no learning gain, rated less helpful), and low uptake is the binding constraint in the largest field trial (Oreopoulos & Low 2026: students messaged the tutor in 17% of the sessions where they made an error).
- **Ask, then tell.** At most two questions in a row on one point; a learner who says they don't know, or asks to be told, gets a direct explanation and is then asked to restate it. The benefit of dialogue comes from the learner generating something, not from the tutor asking (ICAP, Chi & Wylie 2014†); human and step-based tutoring gain nothing from finer-grained questioning (VanLehn 2011†). §6 stands: Socratic by default when prerequisites are in place, and never to the point of stonewalling. The answer to an open check stays hidden.

### 13.3 Mastery takes three spaced passes

**Before:** two passes on different days. **Now:** three passed checks, each in a different session and on a later day than the last. A failed check moves the concept to `learning` and takes one pass away (the size of that penalty is a design choice). A pass on the same day as a fail shows the repair worked and does not count as a new spaced pass.

- Successive relearning: one correct recall per session, repeated over 3–4 spaced sessions (Rawson & Dunlosky 2022†). One correct recall in each of three spaced sessions gave 68% retention a week later; three correct recalls in one session gave 26%. A higher criterion within the first session stops mattering after about three relearning sessions (Vaughn, Dunlosky & Rawson 2016†), so the first lesson still needs only one clean pass.
- Most of this evidence is from definitions and key terms; for maths procedures the advantage is smaller (d = 0.28†).

### 13.4 Grading: reference answer, per-idea decisions, new question each time

- **Reference answer.** The question is generated together with a correct answer, which the judge grades against and the tutor receives only after the check resolves. Tutors that were given the solution and known mistakes helped or did no harm; plain chat lowered unassisted exam scores by 17% (Bastani et al. 2025†; Kestin et al. 2025; LearnLM 2026). Ungrounded hints failed quality checks 32% of the time (Pardos & Bhandari 2024†).
- **Per-idea decisions, reasoning first, score computed in code.** The judge writes its reasoning, then decides each key idea separately with a quote from the answer; code computes the score (share of ideas shown, minus 0.25 per misconception). Reasoning before the verdict cut misclassification from 6.9% to 2.6% (Henkel et al. 2024†); analytic rubrics improve short-answer grading (Wu et al. 2024†). Agreement between LLM graders and humans is moderate and varies by item, and it is untested on MSc-level derivations, so the learner's override stays.
- **Uncertain grades are labeled.** A score within 0.1 of the pass mark is flagged, and the UI says the grade was close. `JUDGE_SAMPLES` > 1 runs the judge several times and also flags disagreement; it defaults to 1 because the supporting studies are preprints and it multiplies cost.
- **A different question every time** (the earlier questions are given to the generator). Answering different application questions on a concept transferred better than repeating one (Butler et al. 2017†); transfer of retrieval practice is real but near (d ≈ 0.40, Pan & Rickard 2018†). It also means the worked example shown after a failed check cannot serve as the answer to the next one.
- `JUDGE_MODEL` is its own setting: the only writer of mastery should not change when the utility model does.

### 13.5 Confidence before the grade, explanation after it

- With every graded answer the learner says how sure they are (guessing / fairly sure / certain) before seeing the grade.
- **Right but unsure:** the tutor explains why the answer is right, and the concept comes back sooner (FSRS rating *Hard*; the rating mapping is a design choice). Feedback roughly doubled later retention of low-confidence correct answers (Butler, Karpicke & Roediger 2008†).
- **Sure and wrong:** the tutor states the contrast explicitly. Confident errors are corrected more readily after feedback (Butterfield & Metcalfe 2001†) and are also the ones most likely to return (Butler, Fazio & Marsh 2011†), which the failed-check schedule already covers.
- **Every grade is explained**, including correct ones, and the result card lists which key ideas the answer showed once the check is resolved (never after a first failed attempt, where it would give the answer away). Elaborated feedback 0.49, correct answer 0.32, right/wrong only 0.05 (Van der Kleij et al. 2015†).
- Not claimed: that rating confidence improves learning by itself (it does not; Double et al. 2018†). It is collected to route feedback.

### 13.6 Spacing toward the exam

- The latest allowed review is 15% of the remaining days before the exam (at least one day), instead of the day before. The best gap between a review and the test is roughly 10–20% of the time left at one to three months, and too long a gap costs much less than too short (Cepeda et al. 2008). That study used one review of trivia facts, so this is a guide, not an optimum.
- FSRS stays at its default desired retention of 0.90. The published support for FSRS is predictive accuracy from its developers' own benchmark, not a learning-outcome comparison with other schedulers.
- **Practice exam.** The plan page can propose everything studied so far, recalled from memory, weakest first, whether or not it is due. Practice tests raise exam performance (above) and lower test anxiety (g = −0.52, Yang et al. 2023†).

### 13.7 Tone

- Feedback is about the work: what is right, what is wrong and why, what to do next. No praise words, no remarks about effort or talent, no reassurance after an error. More than a third of feedback interventions lowered performance, most when they drew attention to the self (Kluger & DeNisi 1996†); praise is among the weakest forms of feedback (Wisniewski et al. 2020). Growth-mindset messaging has near-zero or contested effects (Sisk et al. 2018†; Macnamara & Burgoyne 2023†).
- A one-word agreement outside a check is not built on; the learner is asked for the reasoning.
- Lesson details: the probe targets the idea the explanation resolves (§4.2); a strong probe shortens the examples (expertise reversal: Tetzlaff et al. 2025†); examples are correct ones only (Barbieri et al. 2023†); in want-to mode the learner is told at the start that they will teach it back (Kobayashi 2024†).

### 13.8 Product decisions

The owner asked for the product decisions to be taken; these are the ones with evidence behind them.

| Decision | Basis |
|---|---|
| Home opens on **Today**: one action per course (resume, review, or next new concept) with a time estimate | Lack of time is the most reported reason for dropping self-paced learning; the first action should be obvious and bounded |
| Progress is shown toward a **finite goal** every time the app opens: mastered of total, and "to go" with days to the exam in have-to courses | Monitoring progress improves goal attainment (d = 0.40, Harkin et al. 2016†); "remaining" framing motivates when commitment is certain (Koo & Fishbach 2008†) |
| **No streaks, points or badges** | Streaks raise usage in children and consumer apps, a broken streak lowers engagement (Silverman & Barasch 2023†), gamification effects fade around week 4 (Rodrigues et al. 2022†), and expected rewards undermine intrinsic motivation (Deci, Koestner & Ryan 1999†), which is the whole basis of want-to mode |
| **No backlog counter.** Today shows what fits one session; a gap in studying is re-planned silently | Reasoned from the lapse literature; not directly tested |
| The **system schedules**; the learner chooses course, mode, session length and what to drop from a plan | Learners misjudge effective study and drop items too early (Kornell & Bjork 2008†); a few meaningful choices help motivation (Patall et al. 2008†) |
| **No calibration chart or analytics dashboard**; the Progress tab stays a table plus session history | Dashboards show negligible achievement effects (Kaliisa et al. 2024†); calibration feedback has mixed effects and can backfire |
| **No reminders or notifications** yet | Reminders raise studying on reminder days and lower it on others, with no test-score gain (Nobbe et al. 2024†); one opt-in reminder at a time the learner picked is the only defensible form |
| The session ends with a **summary and the next review date** | Planning prompts give a short-lived bump at best (Kizilcec et al. 2020†); showing the next date costs nothing |
| The Gemini key is entered **in the app**; courses and decks can be deleted; past sessions and their cost are listed | Product hygiene; no research claim |

### 13.9 Considered and not adopted

| Idea | Why not |
|---|---|
| Hints only on request | One small study favours on-demand hints (d = 0.35, N = 61; Razzaq & Heffernan 2010). With verbatim grading, a "give me a hint" reply could be submitted as the answer and use up the second attempt. Revisit with a dedicated hint button. |
| More hint levels | Intermediate levels are clicked through (68% viewed for under a second; Aleven et al. 2016†) |
| A contested grade triggers a re-check instead of an override | Support is weak (small studies, no learning outcomes), and the owner decided on the override to measure judge quality |
| Several correct recalls in the first session | Later sessions override it (§13.3) |
| Deliberately delayed feedback | The timing evidence is split |
| Requiring handwritten answers | No retrieval-practice evidence; the note-taking effect did not replicate (Urry et al. 2021†) |
| Grading a photo of a derivation directly (§10.4) | Vision models find handwritten errors far better than they locate or correct them (best 77% correction, FERMAT 2025†). When this is built: transcribe, let the learner confirm the transcription, then grade the text |
| Feeding the tutor more learner history | At most a small gain over question-plus-misconception context (LearnLM 2026) |

### 13.10 How to tell whether it worked

Engagement, time on task and satisfaction diverged from learning in several of the studies above, so they are not the measure. The measures are: (1) share of started lessons that reach a graded check (was 0 of 3); (2) pass rate on delayed reviews, which are unassisted by construction; (3) how often an uncertain grade is overridden versus a confident one, as a check on the judge; (4) whether the owner is still using it after week 3.

### 13.11 Sources for this section

A title in [square brackets] describes the work; the exact title was not confirmed. Find those by the identifier given.

**Retrieval, spacing, mastery**
- Rawson, K. A., & Dunlosky, J. (2022). [Review of successive relearning]. *Current Directions in Psychological Science*. https://doi.org/10.1177/09637214221100484
- Rawson, K. A., & Dunlosky, J. (2011). [Schedules of retrieval practice for durable and efficient learning]. *JEP: General*. https://doi.org/10.1037/a0023956
- Vaughn, K. E., Dunlosky, J., & Rawson, K. A. (2016). [Does relearning override the effect of the initial learning criterion?]. *Memory & Cognition*.
- Rowland, C. A. (2014). The effect of testing versus restudy on retention. *Psychological Bulletin*, 140(6), 1432–1463. https://doi.org/10.1037/a0037559
- Yang, C., Luo, L., Vadillo, M. A., Yu, R., & Shanks, D. R. (2021). [Meta-analysis of quizzing in the classroom]. *Psychological Bulletin*, 147(4), 399–435.
- Yang, C., Li, J., Zhao, W., Luo, L., & Shanks, D. R. (2023). [Meta-analysis of practice tests and test anxiety]. *Educational Psychology Review*, 35, 87. https://doi.org/10.1007/s10648-023-09801-w
- Cepeda, N. J., Vul, E., Rohrer, D., Wixted, J. T., & Pashler, H. (2008). Spacing effects in learning: A temporal ridgeline of optimal retention. *Psychological Science*, 19(11), 1095–1102. https://doi.org/10.1111/j.1467-9280.2008.02209.x
- Brunmair, M., & Richter, T. (2019). Similarity matters: A meta-analysis of interleaved learning. *Psychological Bulletin*, 145(11). https://doi.org/10.1037/bul0000209
- Rohrer, D., Dedrick, R. F., Hartwig, M. K., & Cheung, C.-N. (2020). A randomized controlled trial of interleaved mathematics practice. *Journal of Educational Psychology*, 112(1), 40–52. https://doi.org/10.1037/edu0000367
- Butler, A. C., Black-Maier, A. C., Raley, N. D., & Marsh, E. J. (2017). Retrieving and applying knowledge to different examples promotes transfer of learning. *JEP: Applied*, 23(4), 433–446. https://doi.org/10.1037/xap0000142
- Pan, S. C., & Rickard, T. C. (2018). Transfer of test-enhanced learning. *Psychological Bulletin*, 144(7), 710–756. https://doi.org/10.1037/bul0000151
- St. Hilaire, K. J., Chan, J. C. K., & Ahn, D. (2024). [Preregistered meta-analysis of the prequestion effect]. *Psychonomic Bulletin & Review*, 31, 411–441.

**Feedback and confidence**
- Van der Kleij, F. M., Feskens, R. C. W., & Eggen, T. J. H. M. (2015). Effects of feedback in a computer-based learning environment on students' learning outcomes. *Review of Educational Research*, 85(4). https://doi.org/10.3102/0034654314564881
- Wisniewski, B., Zierer, K., & Hattie, J. (2020). The power of feedback revisited. *Frontiers in Psychology*, 10, 3087. https://doi.org/10.3389/fpsyg.2019.03087
- Kluger, A. N., & DeNisi, A. (1996). The effects of feedback interventions on performance. *Psychological Bulletin*, 119(2), 254–284.
- Butterfield, B., & Metcalfe, J. (2001). Errors committed with high confidence are hypercorrected. *JEP: Learning, Memory, and Cognition*, 27(6).
- Butler, A. C., Karpicke, J. D., & Roediger, H. L. (2008). Correcting a metacognitive error: Feedback increases retention of low-confidence correct responses. *JEP: LMC*, 34(4), 918–928.
- Butler, A. C., Fazio, L. K., & Marsh, E. J. (2011). The hypercorrection effect persists over a week, but high-confidence errors return. *Psychonomic Bulletin & Review*, 18, 1238–1244.
- Double, K. S., Birney, D. P., & Walker, S. A. (2018). [Meta-analysis of reactivity to judgements of learning]. *Memory*.
- Sisk, V. F., et al. (2018). To what extent and under which circumstances are growth mind-sets important to academic achievement? *Psychological Science*, 29(4), 549–571. https://doi.org/10.1177/0956797617739704
- Macnamara, B. N., & Burgoyne, A. P. (2023). Do growth mindset interventions impact students' academic achievement? *Psychological Bulletin*, 149(3–4), 133–173.

**Explaining, examples, prior knowledge**
- Bisra, K., Liu, Q., Nesbit, J. C., Salimi, F., & Winne, P. H. (2018). Inducing self-explanation: A meta-analysis. *Educational Psychology Review*, 30, 703–725. https://doi.org/10.1007/s10648-018-9434-x
- Kobayashi, K. (2024). [Meta-analysis of learning by teaching with and without teaching expectancy]. *Educational Psychology Review*. https://doi.org/10.1007/s10648-024-09871-4
- Barbieri, C. A., et al. (2023). [Meta-analysis of the worked examples effect on mathematics performance]. *Educational Psychology Review*. https://doi.org/10.1007/s10648-023-09745-1
- Tetzlaff, L., Simonsmeier, B., Peters, T., & Brod, G. (2025). [Meta-analysis of the expertise reversal effect]. *Learning and Instruction*, 98, 102142. https://doi.org/10.1016/j.learninstruc.2025.102142

**AI tutors, Socratic dialogue, hints, grading**
- Bastani, H., et al. (2025). [Generative AI without guardrails can harm learning: field experiment in high-school maths]. *PNAS*, 122(26), e2422633122.
- Kestin, G., et al. (2025). [AI tutoring versus in-class active learning in introductory physics, crossover trial]. *Scientific Reports*. https://doi.org/10.1038/s41598-025-97652-6
- LearnLM team & Eedi (2026). [Expanded randomized trial of AI tutoring in UK schools] (Google technical report, 2026-10-29, not peer reviewed). https://services.google.com/fh/files/misc/learnlm_oct26.pdf
- Oreopoulos, P., & Low, C. (2026). [Two-year cluster-randomized trial of Khanmigo in Tennessee middle schools]. NBER Working Paper 35620.
- Pardos, Z. A., & Bhandari, S. (2024). [ChatGPT-generated hints versus human-authored hints in mathematics]. *PLOS ONE*, 19(5), e0304013.
- Deffarges, Kosmyna, & Maes (2026). [Socratic hints versus unrestricted chat, N = 50]. arXiv:2609.00584.
- Blasco, A., & Charisi, V. (2024). [Socratic versus non-Socratic AI chatbot with high-school students, N = 122]. SSRN 5040921.
- VanLehn, K. (2011). The relative effectiveness of human tutoring, intelligent tutoring systems, and other tutoring systems. *Educational Psychologist*, 46(4), 197–221.
- Chi, M. T. H., & Wylie, R. (2014). The ICAP framework. *Educational Psychologist*, 49, 219–243.
- Koedinger, K. R., & Aleven, V. (2007). Exploring the assistance dilemma in experiments with cognitive tutors. *Educational Psychology Review*, 19, 239–264.
- Aleven, V., Roll, I., McLaren, B. M., & Koedinger, K. R. (2016). Help helps, but only so much. *IJAIED*, 26, 205–223. https://doi.org/10.1007/s40593-015-0089-1
- Razzaq, L., & Heffernan, N. T. (2010). Hints: Is it better to give or wait to be asked? *Intelligent Tutoring Systems 2010*.
- Henkel, O., et al. (2024). [LLM grading of open-response maths answers on the AMMORE dataset]. arXiv:2409.17904.
- Wu, Zhai, et al. (2024). [Analytic rubrics for LLM scoring of science short answers]. arXiv:2407.18328.
- Nath, Bathina, Khan, & Khapra (2025). [FERMAT: vision-language models evaluating handwritten maths]. *ACL 2025* (aclanthology 2025.acl-long.720).

**Motivation and sustained use**
- Harkin, B., et al. (2016). Does monitoring goal progress promote goal attainment? *Psychological Bulletin*, 142(2), 198–229. https://doi.org/10.1037/bul0000025
- Koo, M., & Fishbach, A. (2008). Dynamics of self-regulation: How (un)accomplished goal actions affect motivation. *JPSP*, 94(2), 183–195.
- Deci, E. L., Koestner, R., & Ryan, R. M. (1999). A meta-analytic review of experiments examining the effects of extrinsic rewards on intrinsic motivation. *Psychological Bulletin*, 125(6), 627–668.
- Silverman, J., & Barasch, A. (2023). On or off track: How (broken) streaks affect consumer decisions. *Journal of Consumer Research*, 49(6), 1095–1117. https://doi.org/10.1093/jcr/ucac029
- Rodrigues, L., et al. (2022). [Novelty and familiarization effects of gamification over 14 weeks]. *Int. J. Educ. Technol. High. Educ.*, 19, 13. https://doi.org/10.1186/s41239-021-00314-6
- Kornell, N., & Bjork, R. A. (2008). Optimising self-regulated study: The benefits—and costs—of dropping flashcards. *Memory*, 16(2), 125–136.
- Patall, E. A., Cooper, H., & Robinson, J. C. (2008). The effects of choice on intrinsic motivation and related outcomes. *Psychological Bulletin*, 134(2), 270–300. https://doi.org/10.1037/0033-2909.134.2.270
- Kaliisa, R., et al. (2024). [Systematic review of learning analytics dashboards and achievement]. *LAK '24*. arXiv:2312.15042.
- Nobbe, L., Breitwieser, J., Biedermann, D., & Brod, G. (2024). [Study reminders raise studying on reminder days and lower it on others]. *npj Science of Learning*. https://doi.org/10.1038/s41539-024-00253-7
- Kizilcec, R. F., et al. (2020). Scaling up behavioral science interventions in online education. *PNAS*, 117(26). https://doi.org/10.1073/pnas.1921417117
- Urry, H. L., et al. (2021). [Replication of the longhand versus laptop note-taking effect]. *Psychological Science*, 32(3). https://doi.org/10.1177/0956797620965541
