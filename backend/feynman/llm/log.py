from pathlib import Path

from feynman.db.conn import connect, now_iso


def db_call_logger(db_path: Path):
    """Returns a callback that records every LLM call in `llm_calls` (cost tracking)."""

    def log(record: dict) -> None:
        conn = connect(db_path)
        try:
            conn.execute(
                "INSERT INTO llm_calls (purpose, model, input_tokens, output_tokens, latency_ms, error, created_at)"
                " VALUES (:purpose, :model, :input_tokens, :output_tokens, :latency_ms, :error, :created_at)",
                {**record, "created_at": now_iso()},
            )
            conn.commit()
        finally:
            conn.close()

    return log
