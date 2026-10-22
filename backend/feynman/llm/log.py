import json
from datetime import datetime, timezone
from pathlib import Path

from feynman.db.conn import connect, transaction
from feynman.llm import scope
from feynman.llm.pricing import cost_usd
from feynman.llm.types import Usage


def db_call_logger(db_path: Path):
    """Returns a callback that records every LLM call in `llm_calls` (cost tracking), with its exact
    request and response in `llm_payloads`, tagged with the current `llm_scope` (session, concept)."""

    def log(record: dict) -> None:
        now = datetime.now(timezone.utc)
        usage = Usage.model_validate(record)
        # A logged error is a failed API request, which is not billed.
        cost = cost_usd(record["model"], usage, now) if record.get("error") is None else 0.0
        conn = connect(db_path)
        try:
            with transaction(conn):
                cur = conn.execute(
                    "INSERT INTO llm_calls (purpose, model, input_tokens, output_tokens, thinking_tokens, cached_tokens,"
                    " tool_prompt_tokens, search_queries, thinking_level, latency_ms, error, cost_usd, session_id,"
                    " concept_id, created_at)"
                    " VALUES (:purpose, :model, :input_tokens, :output_tokens, :thinking_tokens, :cached_tokens,"
                    " :tool_prompt_tokens, :search_queries, :thinking_level, :latency_ms, :error, :cost_usd, :session_id,"
                    " :concept_id, :created_at)",
                    {
                        **usage.model_dump(),
                        **scope.current(),
                        "purpose": record["purpose"],
                        "model": record["model"],
                        "thinking_level": record.get("thinking_level"),
                        "latency_ms": record.get("latency_ms"),
                        "error": record.get("error"),
                        "cost_usd": cost,
                        "created_at": now.isoformat(),
                    },
                )
                if record.get("request") is not None:
                    response = record.get("response")
                    conn.execute(
                        "INSERT INTO llm_payloads (call_id, request_json, response_json) VALUES (?, ?, ?)",
                        (cur.lastrowid, json.dumps(record["request"]), json.dumps(response) if response else None),
                    )
        finally:
            conn.close()

    return log
