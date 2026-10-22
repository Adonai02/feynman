-- Everything a call is billed for. Rows logged before this migration keep NULLs:
-- their thinking tokens were never recorded, so their cost is unknown, not zero.
ALTER TABLE llm_calls ADD COLUMN thinking_tokens INTEGER;
ALTER TABLE llm_calls ADD COLUMN cached_tokens INTEGER;
ALTER TABLE llm_calls ADD COLUMN tool_prompt_tokens INTEGER;
ALTER TABLE llm_calls ADD COLUMN search_queries INTEGER;
ALTER TABLE llm_calls ADD COLUMN thinking_level TEXT;
ALTER TABLE llm_calls ADD COLUMN cost_usd REAL;
