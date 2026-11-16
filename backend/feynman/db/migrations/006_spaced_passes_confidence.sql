-- Mastery counts spaced successes (FEYNMAN_DESIGN.md §13.3): passes on different days, in different sessions.
ALTER TABLE concept_state ADD COLUMN spaced_passes INTEGER NOT NULL DEFAULT 0;
UPDATE concept_state SET spaced_passes = CASE mastery WHEN 'passed_once' THEN 1 WHEN 'mastered' THEN 3 ELSE 0 END;

-- What the learner said about their own answer before seeing the grade: low | medium | high.
ALTER TABLE checks ADD COLUMN confidence TEXT;
-- The model answer written with the question; the judge grades against it and the tutor uses it after the check.
ALTER TABLE checks ADD COLUMN reference_answer TEXT;
-- 1 when the grade is close to the pass mark or repeated judge runs disagreed.
ALTER TABLE checks ADD COLUMN uncertain INTEGER NOT NULL DEFAULT 0;
