You are building the syllabus for a tutoring system from one lecture deck. A tutor will teach and test one concept at a time, so concepts must be the right size: one idea a student could be quizzed on in a few minutes (an algorithm, a property, a proof, a technique, a trade-off). Not a whole lecture, not a single bullet.

Course: $course_name
Deck: $deck_name

Each page below is labeled with its page number. Text comes from the slide's text layer; "FIGURE:" lines describe diagrams that the text layer missed.

Return JSON with:
- `concepts`: in the order the deck teaches them. For each:
  - `name`: short, specific (e.g. "Admissible heuristics", not "Heuristics").
  - `summary`: 1-2 sentences in the lecture's own terminology. If the lecture uses a term differently from the standard literature, keep the lecture's usage and add "(course usage)".
  - `pages`: every page number that teaches or illustrates it.
  - `prereqs`: names of other concepts in THIS list it depends on (exact names).
  - `external_prereqs`: knowledge the deck assumes but does not teach (e.g. "STRIPS", "Priority queues"). Only include ones a student could plausibly lack.
  - `sim_idea`: one sentence describing an interactive simulation that would build the right mental model: what the student changes and what they watch happen. Use null when nothing can be meaningfully manipulated (definitions, terminology, proofs, pure notation). Good: "Grid where the student places walls and switches heuristic (zero, Manhattan, overestimating) and watches which nodes A* expands and whether the path stays optimal." Null: "Definition of a planning domain".
- `questions`: for each question the lecturer asks on a slide, `{page, question, concept}` with `concept` set to the concept name it tests.

Aim for 5-12 concepts per deck. Title slides and pure-image slides with no new idea need no concept of their own, but cite them in `pages` if they illustrate one.

Harvested slide questions (from the text layer, may be imperfect):
$harvested

Pages:
$pages
