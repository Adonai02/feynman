# Feynman: project brief

A briefing document for a coding agent. It summarizes the objective of the application, the learning research behind its design, and the proposed agentic loop. Read it top to bottom before discussing architecture or writing code.

**Status of this document:** v1 is implemented (2026-10-05). This document stays the source of truth for *why*; each section is marked as either **Decided** (stated by the project owner) or **Proposed** (suggested during design discussion, open to change).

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

Findings gathered to test the lesson structure and the two modes. Sources are listed in section 12.

### 4.1 Have to study

| Finding | Implication for Feynman |
|---|---|
| Heavy short-form video use is associated with poorer attention and inhibitory control (meta-analysis of 71 studies). The evidence is mostly cross-sectional, so it does not establish cause. | Don't assume the learner can sustain long passive sessions. |
| Disconnected short clips produced worse recall than one continuous video, even when learners tried deliberately, and more was forgotten overnight. The study used unrelated travel clips, so it does not condemn all short lessons. | Keep one concept thread at a time. Segments must be cumulative, not a playlist. |
| Structured short segments of the same lesson (four 1-minute videos vs one 8-minute video) gave higher engagement and no significant retention difference. | Short is fine when the segments belong to one lesson. |
| Video vs text is close to a tie. A meta-analysis found a small advantage for video; individual trials found equivalence or an advantage for text. | The medium is not the main lever. |
| Median engagement with course videos was about six minutes regardless of video length. | Keep explanation segments under about six minutes. |
| Fluent, polished explanations raise learners' confidence without raising test scores (illusion of learning). | Never count "that makes sense" as evidence of learning. |
| Practice testing and distributed (spaced) practice are rated high utility. Rereading, highlighting, and summarization are rated low. | Self-testing and spaced review are mandatory steps. |
| Motivation driven by interest is associated with better persistence and achievement. | When the learner has to study, the format must carry attention: short chunks, built-in questions. |

### 4.2 Want to study

| Finding | Implication for Feynman |
|---|---|
| Curiosity improves memory for the target information and for unrelated material encountered while curious, immediately and a day later. | Attention is not the bottleneck; longer and deeper formats are acceptable. (Inference, not directly tested.) |
| Interest develops in four phases: triggered situational, maintained situational, emerging individual, well-developed individual. | Short content can trigger interest; later phases need sustained material. (Inference.) |
| Interesting but irrelevant details lower learning outcomes (small but significant effect). Prior knowledge protects against it. | Tangents are the main risk in this mode. Route them to side chats or log them. |
| Attempting a problem before instruction improves learning of new concepts. It needs some prior knowledge, and gives no advantage for procedural skills. | Start with a question the learner attempts first. |
| The largest gains come from what learners generate: summarizing, self-explaining, teaching. | End by having the learner produce something. |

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
2. **Mastery requires a delayed pass.** A concept is marked mastered only after a passed re-test in a later session.
3. **Entry point depends on prior knowledge.** Weak prerequisites: skip the probe, start with a worked example. Strong prerequisites: skip the easy explanation, go to problems.
4. **One concept thread at a time.** Video segments are cumulative.
5. **Explanation segments stay under about six minutes.**
6. **Tangents go to side chats.**
7. **Side chats pause while a graded check is open.** A side answer could hand over the check's answer, which would break invariant 1. Enforced by the API (409) and shown in the UI.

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
| Grading | LLM-as-judge against a per-concept rubric (key ideas + common misconceptions). Learner can override a grade; overrides are logged to measure judge quality |
| Hint ladder | **2 attempts.** After the second failed attempt, the agent shows a worked example, asks the learner to explain each step, and shortens the review interval |
| Session start | Agent proposes a plan (e.g. "3 reviews + 1 new concept, ~40 min"); learner picks any subset or overrides |
| Spacing | FSRS, with intervals capped by the exam date in have-to mode |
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

`mastered` is only reachable from `passed_once` via a passed check in a later session (invariant 5.3.2).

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

Still open:
1. **Failure classification quality.** v1 uses the judge's `failure_type`. Check it against the owner's own reading of failed answers.
2. **Evaluating the router and the product.** Router stats are logged and shown on the Progress tab (next-check pass rate per repair strategy). Also track delayed re-test pass rate, and whether the owner still uses Feynman after week 3.
3. **Course vs. standard terminology.** v1 rule (in the tutor prompt): teach in the course's terms and flag the standard usage once. Verify with the `course_terminology` eval scenario.
4. **Photo upload of paper derivations (v1.1).**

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

**Short-form video and attention**
- [Feeds, feelings, and focus (Psychological Bulletin, 2025)](https://ifp.nyu.edu/2025/journal-article-abstracts/bul0000498/)
- [The illusion of learning from short videos (PsyPost, 2026)](https://www.psypost.org/the-illusion-of-learning-from-short-videos/)
- [Limits of the short-video memory study (ScienceBlog)](https://scienceblog.com/t-short-form-videos-may-make-newly-learned-information-harder-to-remember-but-the-experiment-tested-fragmented-travel-clips-rather-than-every-brief-lesson-or-every-persons-scrolling-habit/)
- [Designing for attention: short-form vs long-form educational videos](https://library.iated.org/view/MCKEOWN2026DES)

**Video, text, and length**
- [Should video lectures be the new normal in higher ed? (Behavioral Scientist)](https://behavioralscientist.org/should-video-lectures-be-the-new-normal-in-higher-ed/)
- [Learning from text, video, or subtitles](https://www.research.unipd.it/handle/11577/3394296)
- [Learning from text or video? Cognitive load and interest](https://dhs.ff.untz.ba/index.php/home/article/view/17384)
- [Lecture capture and the six-minute guideline (Guo et al.)](https://educationdesignsinc.com/lecture-capture/)

**Study techniques and metacognition**
- [Improving students' learning with effective learning techniques (Dunlosky et al.)](https://www.citedrive.com/en/discovery/improving-students-learning-with-effective-learning-techniques)
- [Instructor fluency leads to higher confidence, not better learning](https://collaborate.princeton.edu/en/publications/instructor-fluency-leads-to-higher-confidence-in-learning-but-not/)
- [Eight ways to promote generative learning](https://www.umpi.edu/ctl/?p=5173)

**Sequencing instruction**
- [Concreteness fading: a systematic review](https://pc.cogs.indiana.edu/?p=885)
- [Worked-example effect](https://en.wikipedia.org/wiki/Worked-example_effect)
- [Expertise reversal effect](https://en.wikipedia.org/wiki/Expertise_reversal_effect)
- [ETH Zurich researchers pin down top learning strategy (productive failure)](https://expatica.com/ch/sci-tech/sw-eth-zurich-researchers-pin-down-top-learning-strategy-219386)
- [Study: productive failure a success in education](https://techlearning.com/news/study-productive-failure-a-success-in-education)

**Motivation, curiosity, and interest**
- [Pathways to student motivation meta-analysis](https://research-repository.uwa.edu.au/en/publications/pathways-to-student-motivation-a-meta-analysis-of-antecedents-of-/)
- [States of curiosity modulate hippocampus-dependent learning (Gruber et al., 2014)](https://orca.cardiff.ac.uk/id/eprint/96033)
- [Interest development and learning (Renninger & Hidi)](https://works.swarthmore.edu/fac-education/150)
- [The four-phase model of interest development](https://works.swarthmore.edu/fac-education/12)
- [Seductive details inhibit learning (WSU)](https://news.wsu.edu/press-release/2020/03/19/seductive-details-inhibit-learning)
- [Seductive details, cognitive load, and academic achievement (2026 meta-analysis)](https://convention2.allacademic.com/one/aera/aera26/online_program_direct_link/view_paper/2273554/)