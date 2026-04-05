from __future__ import annotations

import sqlite3
from pathlib import Path

from imessage_agent.shared.schemas import BridgeMessageRow


def _connect_readonly(db_path: Path) -> sqlite3.Connection:
    path = db_path.expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"chat.db not found: {path}")
    uri = f"file:{path}?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=5.0)


def fetch_messages_after(db_path: Path, after_rowid: int, limit: int = 200) -> list[BridgeMessageRow]:
    """Read new messages joined to chat and handle. Tolerates minor schema variance."""
    conn = _connect_readonly(db_path)
    conn.row_factory = sqlite3.Row
    try:
        # chat.style: 43 is often direct message; groups differ by macOS version
        sql = """
            SELECT
                m.ROWID AS rowid,
                m.text AS text,
                m.date AS date_ns,
                m.is_from_me AS is_from_me,
                h.id AS handle_id,
                c.guid AS chat_guid,
                c.chat_identifier AS chat_identifier,
                c.display_name AS display_name,
                c.style AS chat_style
            FROM message AS m
            JOIN chat_message_join AS cmj ON cmj.message_id = m.ROWID
            JOIN chat AS c ON c.ROWID = cmj.chat_id
            LEFT JOIN handle AS h ON h.ROWID = m.handle_id
            WHERE m.ROWID > ?
            ORDER BY m.ROWID ASC
            LIMIT ?
        """
        cur = conn.execute(sql, (after_rowid, limit))
        rows: list[BridgeMessageRow] = []
        for r in cur.fetchall():
            rows.append(
                BridgeMessageRow(
                    rowid=r["rowid"],
                    text=r["text"],
                    date_ns=r["date_ns"],
                    is_from_me=bool(r["is_from_me"]),
                    handle=r["handle_id"],
                    chat_guid=r["chat_guid"] or "",
                    chat_identifier=r["chat_identifier"],
                    display_name=r["display_name"],
                    chat_style=r["chat_style"],
                )
            )
        return rows
    finally:
        conn.close()
