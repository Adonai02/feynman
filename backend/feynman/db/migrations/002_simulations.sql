-- Interactive simulations (FEYNMAN_DESIGN.md §9).

ALTER TABLE concepts ADD COLUMN sim_idea TEXT;

CREATE TABLE simulations (
    id INTEGER PRIMARY KEY,
    concept_id INTEGER NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    session_id INTEGER REFERENCES sessions(id) ON DELETE SET NULL,
    status TEXT NOT NULL CHECK (status IN ('building', 'ready', 'failed')),
    html TEXT,
    meta_json TEXT,
    attempts_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX idx_simulations_concept ON simulations(concept_id, id);

-- Did the repair for this failure include a simulation? (Progress tab compares both.)
ALTER TABLE router_log ADD COLUMN simulation_used INTEGER NOT NULL DEFAULT 0;
