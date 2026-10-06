import sqlite3


def index_page(conn: sqlite3.Connection, page_id: int, text: str, figure_description: str | None) -> None:
    conn.execute("DELETE FROM pages_fts WHERE page_id = ?", (page_id,))
    conn.execute(
        "INSERT INTO pages_fts (page_id, text, figure_description) VALUES (?, ?, ?)",
        (page_id, text, figure_description or ""),
    )
