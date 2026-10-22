# Feynman frontend

How the web UI is built. The *why* is in [`FEYNMAN_DESIGN.md`](../FEYNMAN_DESIGN.md); the API it talks to is in [`BACKEND.md`](BACKEND.md).

**Stack:** Vite + React 19 + TypeScript, React Router, Motion (`motion/react`) for enter/exit and layout animation, `react-markdown` + `remark-math` + `rehype-katex` (KaTeX) for tutor messages, plain CSS with design tokens (no UI library). Lint: oxlint.

---

## 1. Layout

```
frontend/
  index.html            font (Instrument Sans), favicon
  vite.config.ts        dev server :5173, proxies /api → http://127.0.0.1:8000
  src/
    main.tsx            React root + BrowserRouter
    App.tsx             MotionConfig, top bar, backend/API-key banners, routes (the study route is full height, no top bar)
    api.ts              fetch helpers, SSE reader, labels, date helpers
    types.ts            API types (Course, Concept, Session, StudyEvent, …)
    motion.ts           easing/durations + shared Motion variants (rise, fadeThrough, collapse)
    index.css           tokens, light/dark themes, motion variables, all component styles
    components/
      Markdown.tsx      markdown + math, turns [w03-01 p.10] into citation buttons
      SlideViewer.tsx   SlideContent + the slide modal (used by the syllabus)
      useSlide.ts       loads a page by id or by deck + page number
      SimulationCard.tsx  sandboxed simulation iframe, postMessage bridge, predict-first lock
      OpenSessions.tsx  "Pick up where you left off" card: open sessions with a Resume link
      useOpenSessions.ts  loads a course's started, not-ended sessions
    pages/
      Home.tsx          course list, new course, "explore a topic"
      CoursePage.tsx    course header (exam date, default mode) + tabs
      MaterialsTab.tsx  PDF drop zone, ingestion status, retry
      SyllabusTab.tsx   concept list editor (accept list)
      ProgressTab.tsx   mastery table, overrides, tangents, router stats
      PlanPage.tsx      session proposal, pick concepts, mode, start
      StudyPage.tsx     the lesson: data, streaming, and the three columns below
    study/
      lesson.ts         deriveLesson(events, session) and sideThreads(events): pure, no React
      LoopRail.tsx      left column: session plan, loop steps, side chat history, end session
      Transcript.tsx    concept blocks → phase segments → events
      Cards.tsx         CheckCard, ResultCard, Sources
      Composer.tsx      main input; graded mode while a check is open; /side command
      SideChatStack.tsx active side chat docked above the composer
      Workbench.tsx     right column: tabs for simulations and cited slides
      icons.tsx         small stroke icons
```

---

## 2. Routes and screens

| Route | Screen | Backend calls |
|---|---|---|
| `/` | **Home**: "What are we learning today?" topic box (open-topic mode), course cards with a mastery bar, new-course form | `GET /courses`, `POST /courses`, `POST /topics` |
| `/courses/:id?tab=materials\|syllabus\|progress` | **Course**: editable exam date, have-to/want-to default, **Study** button (**New session** when one is open); open sessions with **Resume**; tabs below. Open topics (no PDFs) hide Materials | `GET/PATCH /courses/:id`, `GET /courses/:id/sessions` |
| ↳ Materials | Drag-and-drop PDFs; table of decks with status/progress; polls every 2 s while anything is processing; Retry on failure | `POST /courses/:id/documents`, `GET …/documents`, `POST /documents/:id/retry` |
| ↳ Syllabus | Ordered concept list: expand to edit name, summary, prerequisites (chips), assumed background, simulation idea; see slides, sources, lecturer's questions; move ↑/↓, add, remove; **Save draft** / **Accept list** | `GET/PUT /courses/:id/concepts` |
| ↳ Progress | Per concept: mastery, next review, last check (with "Mark as passed/failed" override), recent mistakes by failure type; "Saved for later" tangents (add as concept / dismiss); "What fixed which mistake" router stats | `GET …/progress`, `GET …/tangents`, `POST /checks/:id/override`, `PATCH /tangents/:id` |
| `/courses/:id/plan` | **Plan**: open sessions with **Resume** on top; proposal (reviews + new concepts), time budget, mode toggle, add any other concept, **Start session** (asks first when a session is open, since starting closes it) | `POST /courses/:id/sessions`, `GET …/concepts`, `GET /courses/:id/sessions` |
| `/sessions/:id` | **Study** (below) | see §4 |

---

## 3. Talking to the API (`api.ts`)

- `api<T>(path, {method, json, body})`: JSON fetch under `/api`; throws `ApiError` (with `status`) carrying the server's `detail` message.
- `stream(path, body, onEvent)`: POSTs and reads the `text/event-stream` body with a `ReadableStream`, splitting on blank lines and parsing each `data:` line. (`EventSource` can't POST.) The server ends every stream with `{"type":"end"}`.
- Helpers: `formatDate`, `relativeDue` ("due now", "in 3 days"), `MASTERY_LABEL`, `PHASE_LABEL`.

In dev, Vite proxies `/api` to the backend, so there is no CORS setup. In production (`make build`), FastAPI serves `frontend/dist` itself.

---

## 4. Study screen

Three columns: **rail | conversation | workbench**.

```
┌ LoopRail ─────────┐┌ conversation ──────────────────────┐┌ Workbench ─────────┐
│ ← Course          ││ Examples                           ││ [Gas in a box][p.3]│
│ Today · 18 of 40  ││ Macroscopic Entropy                ││                    │
│ ▬▬▬ ▬▬▬ ▬▬▬       ││ ┌ Predict  You: "No, it spreads…" ┐││  simulation iframe │
│ ● Predict         ││ ┌ Explain  Entropy counts…       ┐││  or slide + figure │
│ ● Explain         ││ tutor text, learner bubbles, …     ││                    │
│ ◉ Examples        ││                                    ││                    │
│ ○ Check           ││ [side chat stack]                  ││                    │
│ ○ Formal version  ││ [composer · graded during a check] ││                    │
│ Side chats …      │└────────────────────────────────────┘└────────────────────┘
└───────────────────┘
```

**Starting:** `PlanPage` navigates to `/sessions/:id` with `location.state.start = {concept_ids, mode}`. `StudyPage` loads the session; if it hasn't started and a start request is present, it calls `POST /sessions/:id/start` once (a ref guards against React StrictMode's double effect). Reloading the page replays the persisted events, so everything below is rebuilt from the log. Leaving the page loses nothing either: every event is stored as it happens, and the course and plan pages list open sessions to resume. If the page was left mid-reply, the turn stops half done (`tutor.can_retry`) and the **Retry last turn** button finishes it.

**Data (`StudyPage`):** `main` / `side` arrays of `StudyEvent`, seeded from `GET /sessions/:id` and appended live from SSE. `deriveLesson(main, session)` (`study/lesson.ts`) turns the log into:
- `blocks`: one per `concept_started`, each split into **phase segments** at `phase` events. A segment is shown in full while it is the current one, or until the learner replies after it (so a check result or the last examples are read before they fold away). After that it collapses into a one-line summary row (check result, the learner's prediction, or the tutor's first sentence) that reopens on click.
- `steps`: the loop for the session's mode (have to: Predict, Explain, Examples, Check, Formal; want to: Open problem, Explain, Examples, Explain it back, Formal (optional), Make something), with Background check in front when it ran and Repair inserted while in `DIAGNOSE`. Each step is `done`, `skipped` (passed without visiting, e.g. worked-example entry), `current` or `todo`.
- `openCheck`: open from `check_started` until a `check_result` with `final`, with the current attempt (1 or 2). Falls back to `session.tutor.open_check` if no events are loaded.
- `sims`: `simulation` events, newest last.

`sideThreads(side)` groups side events by `thread`; the title is the thread's first question.

**Rendering events** (`Transcript` → `EventView`):

| Event | UI |
|---|---|
| `concept_started` | Starts a concept block (the current concept's name is the page title; earlier ones get a heading) and a note for the worked-example / background-check styles |
| `phase` | Starts a new segment; the header's phase label crossfades; the rail's step advances |
| `message` | Tutor: plain 18 px text through `Markdown` (math + citations). Learner: right-aligned soft bubble |
| `check_started` | `CheckCard`: "Check · from memory", "Explain it back" or "Background check · X", with attempt dots |
| `check_result` | `ResultCard`: passed / one more try / not yet, score, failure type; when final: new mastery, next review, "Disagree? Count as …" override |
| `simulation` | A chip "Simulation · title · open on the right"; the simulation itself lives in the workbench |
| `sim_report` | "Shared N simulation actions" chip |
| `sources` / `tangent` | Source links / "Saved for later: …" |
| `concept_done` | "Finished · mastery · next review" chip under the block |
| `error` | Error text; if it's the last event, a **Retry last turn** button (`POST /sessions/:id/retry`) |

**Graded checks:** while `openCheck` is set:
- the composer gets an accent ring and the label "Graded answer · attempt n of 2 · this counts toward mastery";
- the side chat stack collapses into "Side chat is paused until you answer the check", and the rail's side chat list dims with a "Paused" badge (the API also returns 409);
- the workbench slides closed so the answer comes from memory, and citation clicks show "Slides open again after the check".

Everything returns when the final result arrives.

**Composer:** Enter sends, Shift+Enter adds a line. `/side <question>` sends the question to a new side chat thread instead (refused during a check). Pending simulation actions show as a chip ("Share now", clear). Hidden once the session ends (replaced by a link to Progress).

**Side chats:** many threads per session. The rail lists them (plus "New side chat · /side"); the active one is docked above the composer with its own input, streaming from `POST /sessions/:id/sidechat` with `{text, thread}` (no `thread` starts a new one). Collapses to a chip. Side chats never change the lesson.

**Workbench:** pill tabs, one per simulation and per opened slide; the active-tab pill slides between tabs. All items stay mounted so a simulation keeps its state across tab switches. A new `simulation` event opens it on that tab; a citation click opens the slide (`useSlide` + `SlideContent`). The simulation is `SimulationCard`: sandboxed iframe (`allow-scripts`, no same-origin), only the newest simulation reports actions, and it stays locked until the learner has replied after it (predict first, §9.1).

**Scrolling:** the conversation keeps the newest event in view while the learner is near the bottom (a `ResizeObserver` keeps it pinned while segments collapse and messages rise in); scrolling up releases it.

**Responsive:** under 1100 px the workbench becomes a right-hand overlay that only opens on request (or for a new simulation), with a scrim. Under 860 px the rail becomes a drawer behind a menu button and the workbench a bottom sheet.

---

## 5. Styling and motion

- **Look ("Quiet focus"):** white surfaces, Instrument Sans, violet accent (`--accent #5B3FD6`), large tutor text, rounded floating panels (`--r-*` radii, `--shadow-float`). Tokens are CSS variables on `:root`; the dark theme applies via `prefers-color-scheme: dark` (unless `data-theme="light"`) and `:root[data-theme="dark"]`.
- **Mastery colors** are consistent everywhere: unseen (grey), learning (amber), passed once (soft violet), mastered (solid violet).
- **Motion (Material 3):** `--ease-standard` `cubic-bezier(.2,0,0,1)`, `--ease-decel` `(.05,.7,.1,1)` for things entering, `--ease-accel` `(.3,0,.8,.15)` for things leaving; `--dur-short/medium/long` = 200/400/550 ms. CSS transitions handle state changes (rail dots and lines, composer ring, workbench width, tabs, buttons' press scale). `src/motion.ts` holds the same values for Motion:
  - `rise`: new events and cards, staggered 110 ms when several arrive together.
  - `collapse`: finished segments, the side chat stack, the graded label.
  - `fadeThrough`: the header phase label, badges.
  - `layoutSpring`: the workbench tab pill.

  Events present when the page loads don't animate.
- **Reduced motion:** `<MotionConfig reducedMotion="user">` plus a `prefers-reduced-motion` block that cuts all CSS transitions and animations to 1 ms.

---

## 6. Development

```bash
make dev          # backend :8000 + Vite :5173 (open http://localhost:5173)
make frontend     # Vite only (backend must be running)
make build        # type-check + production build into frontend/dist
make test         # includes `tsc -b`
cd frontend && npm run lint
```

Conventions:
- One file per screen in `pages/`, the study screen's pieces in `study/`, shared pieces in `components/`.
- All API types in `types.ts`. No global state library: screens fetch what they need.
- User-facing labels for internal enums live in `api.ts` (`MASTERY_LABEL`, `PHASE_LABEL`) and `ProgressTab.tsx` (`FAILURE_LABEL`).
- When the backend adds a phase or event type, update `types.ts`, `PHASE_LABEL`, `deriveLesson`'s step order, and `EventView`.
- New animation goes through the tokens in `index.css` / `motion.ts`, never ad-hoc curves.
