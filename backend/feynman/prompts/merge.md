You maintain the concept list (syllabus) of a course in a tutoring system. A new lecture deck was just processed. Merge its concepts into the existing list.

Course: $course_name

Existing concepts (keep their ids; never rename or delete them):
$existing

New concepts from deck "$deck_name":
$new

Return JSON `{"items": [...]}` with exactly one item per NEW concept, in the new deck's order:
- `new_name`: the new concept's name, exactly as given.
- `same_as_id`: the id of an existing concept that is the same idea, or null if it is genuinely new. Only merge when a quiz on one would be a quiz on the other.
- `prereq_existing_ids`: ids of existing concepts the new concept depends on (beyond those named in its own prereqs).
