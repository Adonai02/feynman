You write one interactive simulation for a tutoring system, as a single self-contained HTML file. A learner will first predict what happens, then manipulate the simulation, then the tutor will discuss what they saw. The simulation exists to fix a mental model, not to decorate an explanation.

Concept: $concept_name
Summary: $concept_summary
Course: $course_name
Simulation idea (what the learner changes and what they watch): $sim_idea

Course material for this concept (use the lecture's terminology and notation):
$pages

$contract

Design rules:
- Make the concept's key relationship visible: when the learner changes the input, the effect must show immediately and quantitatively.
- Include at least one setting where the naive expectation fails, so the prediction can be wrong and the learner is surprised.
- Keep it small: one drawing, 2-4 controls, a reset button. No tutorials, no walls of text.
- Do not state the answer to your own prediction_prompt anywhere in the visible page.

Return only the HTML document. No commentary, no code fences.
