A tutoring system can show an interactive simulation while teaching a concept. For each concept below, say whether one would help and describe it.

Course: $course_name

Return JSON `items`, one per concept, each `{concept_id, sim_idea}`. `sim_idea` is one sentence naming what the learner changes and what they watch happen, for example "Grid where the student places walls and switches heuristic (zero, Manhattan, overestimating) and watches which nodes A* expands and whether the path stays optimal." Use null when nothing can be meaningfully manipulated (definitions, terminology, proofs, pure notation).

Concepts:
$concepts
