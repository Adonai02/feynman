-- The exact request and response of every LLM call, for debugging and replay.
-- Kept apart from llm_calls so usage totals stay fast.
CREATE TABLE llm_payloads (
    call_id INTEGER PRIMARY KEY REFERENCES llm_calls(id) ON DELETE CASCADE,
    request_json TEXT NOT NULL,
    response_json TEXT
);

-- Which study session and concept a call belongs to (NULL for ingest, extraction, open-topic drafting).
ALTER TABLE llm_calls ADD COLUMN session_id INTEGER;
ALTER TABLE llm_calls ADD COLUMN concept_id INTEGER;
CREATE INDEX idx_llm_calls_session ON llm_calls(session_id);
