from __future__ import annotations

import sqlite3
from pathlib import Path


def list_handles_for_chat(db_path: Path, chat_guid: str) -> list[str]:
    conn = sqlite3.connect(f"file:{db_path.expanduser().resolve()}?mode=ro", uri=True, timeout=5.0)
    try:
        try:
            cur = conn.execute(
                """
                SELECT DISTINCT h.id
                FROM chat AS c
                JOIN chat_handle_join AS chj ON chj.chat_id = c.ROWID
                JOIN handle AS h ON h.ROWID = chj.handle_id
                WHERE c.guid = ?
                """,
                (chat_guid,),
            )
            return [r[0] for r in cur.fetchall() if r[0]]
        except sqlite3.OperationalError:
            return []
    finally:
        conn.close()
