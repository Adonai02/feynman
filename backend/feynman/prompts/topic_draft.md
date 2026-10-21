A learner wants to study a topic that has no course materials. Draft a short syllabus for a tutoring system that teaches one concept at a time.

Learner's request: "$request"

Research notes with sources (from a web search):
$notes

Return JSON:
- `title`: a short name for this topic (e.g. "Quantum mechanics basics").
- `concepts`: 5-10 concepts in teaching order, each:
  - `name`: short and specific
  - `summary`: 1-2 sentences
  - `prereqs`: names of earlier concepts in this list it depends on
  - `source_urls`: URLs from the research notes that support it (may be empty)
  - `sim_idea`: one sentence describing an interactive simulation (what the learner changes, what they watch happen), or null when nothing can be meaningfully manipulated

Start from what a motivated beginner needs first. Each concept must be quizzable in a few minutes.
