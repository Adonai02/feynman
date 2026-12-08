# Feynman

**An LLM tutor that counts a concept as learned only when a graded check says so**

Abel Adonai Hernandez Sanchez · University of Texas at Austin · independent project, October 2026 to present
· [Design document and evidence review](FEYNMAN_DESIGN.md)

Students consistently overestimate what they learned with AI help, and plain chat help lowered unassisted exam scores
by 17% in a field experiment (Bastani et al. 2025, *PNAS*). The best long-run trials of AI tutors find small effects.
Feynman starts from that: it is not meant to teach faster than a good course. It is meant to make the study techniques with
the strongest evidence (retrieval practice, spaced review, explained feedback) the easiest path, and it never counts
"that makes sense" as learning.

This project asks whether **an agentic LLM tutor can be held to learning-science rules by its code, not only by its prompt,
and whether that gets a real learner to graded, spaced retrieval.**
- **Input:** the learner's own course slides (PDF). The system extracts concepts and their prerequisites, a vision model describes the figures, and it keeps the lecturer's own questions.
- **Loop:** each concept goes *predict → explain → examples → check → formal*. The code validates every phase change, and only the grader's result changes mastery.
- **Grading:** every check is a new question, written together with a reference answer before the learner answers. An LLM judge decides each key idea separately, quoting the answer, and the code computes the score.
- **Memory:** a persistent learner model. A concept counts as mastered after three passed checks in separate sessions on later days. FSRS schedules the reviews, and the last review lands at a set point before the exam.

![The study screen: phase rail, lesson, and a generated spacetime simulation](docs/images/study-screen.png)
*A v1 lesson from an open-topic course. The tutor asks for a prediction, then has the learner test it in a simulation it
generated and checked in a headless browser (right). The rail on the left shows the lesson phases. A side question went
to a side chat so it would not derail the lesson.*

```mermaid
flowchart LR
  S([Concept]) --> Q{Prerequisites?}
  Q -- untested --> B[Background check] --> Q
  Q -- weak --> EX
  Q -- passed --> P[Predict]
  P --> X[Explain] --> EX[Examples<br/>worked → faded] --> C[Graded check<br/>2 attempts + confidence]
  C -- pass --> F[Formal version] --> U([Update mastery<br/>schedule review])
  C -- fail twice --> R[Repair<br/>worked example] --> EX
```

## Results so far

| Question | Result |
|---|---|
| Does it extract the right concepts from real lecture slides? | It found **15 of 16** concepts in a hand-labelled set (one week of *Planning, Search & Reasoning*), with 93% page overlap. The one it missed: "Dijkstra time complexity". This is one live run (2026-10-21). |
| Can it generate working interactive simulations? | It built **3 of 3**, and all three passed the check in a headless browser on the first try (about 100 s each, same run). |
| Did lessons reach a graded check in real use? | **Not in v1.** In six weeks of the author's own use, **0 of 3** started lessons reached a check. All three stopped during the examples, and the transcripts showed constant praise and "yes" accepted as an answer. This negative result led to the redesign below. |
| Does the redesign fix that? | **Not measured yet.** The new code passes 76 offline tests that use a scripted fake model. It has not been run against the live model. |
| Does the judge agree with a human grader? | **Not measured yet.** There are 20 labelled answers (the labels are still drafts) with a target of at least 85% agreement, and 8 tutor-behaviour scenarios scored by deterministic state checks plus an LLM grader. |

## The redesign: from a negative result to the evidence (2026-11-16)

After v1 stalled, I checked the design against four literature reviews: retrieval and spacing; AI tutors; motivation and sustained use;
and an audit of the design document's own sources. Each change cites its source. Where the evidence is weak or a number is a design guess,
[`FEYNMAN_DESIGN.md` §13](FEYNMAN_DESIGN.md) says so.

| Change | Main evidence |
|---|---|
| A review opens with a question from memory that does not name the concept. Only a failed review is taught again. | Retrieval practice beats restudy, g = 0.50 (Rowland 2014; Yang et al. 2021). Mixing concepts helps, g = 0.42 (Brunmair & Richter 2019). |
| Each phase has a budget of learner replies, and the tutor asks, then explains. | Tutors that withhold explanations lose their learners (Deffarges et al. 2026; Blasco & Charisi 2024). The budget sizes are a design choice. |
| Mastery takes three passes in separate sessions on later days. | Successive relearning: 68% one-week retention with three spaced sessions vs 26% with three recalls in one session (Rawson & Dunlosky 2022; Vaughn et al. 2016). |
| The judge grades against a reference answer, one key idea at a time, reasoning first. The code computes the score, and grades near the pass mark are labelled as close. | Tutors given the solution helped or did no harm (Bastani et al. 2025). Reasoning before the verdict cut misclassification from 6.9% to 2.6% (Henkel et al. 2024). |
| The learner rates confidence before seeing the grade, and every grade is explained, including right answers. | Feedback roughly doubled later retention of correct answers given with low confidence (Butler, Karpicke & Roediger 2008). Elaborated feedback g = 0.49 vs right/wrong only 0.05 (Van der Kleij et al. 2015). |
| The last review before the exam comes at 15% of the remaining days. | The best gap is about 10–20% of the time until the test (Cepeda et al. 2008). |
| Feedback is about the work, with no praise. | Feedback that draws attention to the self lowered performance (Kluger & DeNisi 1996; Wisniewski et al. 2020). |

Ideas I considered and rejected, with reasons, are in §13.9 (for example, grading a photo of a handwritten derivation directly).
All sources are in §12 and §13.11.

## How success is measured

Engagement, time on task and satisfaction diverged from learning in several of these studies, so they are not the measure.
The measures, fixed before the next round of use (§13.10), are:
1. the share of started lessons that reach a graded check (v1: 0 of 3);
2. the pass rate on delayed reviews, which the learner answers without help by design;
3. how often a grade labelled as close is overridden compared with a confident one, as a check on the judge;
4. whether the author still uses it after week 3.

## Limitations

- **One learner and no comparison group.** The field measures can show whether the loop works for one person. They cannot show that it teaches better than another method.
- **The judge is unproven at this level.** LLM–human grading agreement in the literature is moderate and varies by item, and it has not been tested on master's-level derivations. The learner can override any grade, and the app logs every override to measure the judge.
- **Small evaluation sets** (one week of slides, 20 judge items) with draft labels.
- **One model provider** (Gemini). The app logs the exact request, response, tokens and cost of every model call, so real sessions can be replayed against other models. Open-weight models are planned ([`docs/NEXT_STEPS.md`](docs/NEXT_STEPS.md) §2).

## How it is built

Python 3.12 with FastAPI. The tutor is a LangGraph agent with teaching tools. SQLite holds the learner model and
the full-text search over slides, FSRS does the scheduling, and Playwright checks the generated simulations. The web
app is React (Vite) and streams over SSE. Details: [`docs/BACKEND.md`](docs/BACKEND.md),
[`docs/FRONTEND.md`](docs/FRONTEND.md), [`docs/DATABASE.md`](docs/DATABASE.md). The v1 build plan is in
[`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md).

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
