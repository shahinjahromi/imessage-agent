from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


@dataclass
class ThreadRow:
    id: int
    chat_guid: str
    chat_identifier: str | None
    display_name: str | None
    chat_style: int | None
    admin_present: bool
    approval_required: bool
    approval_granted: bool
    seeking_sent: bool
    admin_dm_sent: bool


class EngineStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        return conn

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS threads (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_guid TEXT NOT NULL UNIQUE,
                    chat_identifier TEXT,
                    display_name TEXT,
                    chat_style INTEGER,
                    admin_present INTEGER NOT NULL DEFAULT 0,
                    approval_required INTEGER NOT NULL DEFAULT 0,
                    approval_granted INTEGER NOT NULL DEFAULT 0,
                    seeking_sent INTEGER NOT NULL DEFAULT 0,
                    admin_dm_sent INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT
                );
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_rowid INTEGER NOT NULL UNIQUE,
                    chat_guid TEXT NOT NULL,
                    text TEXT,
                    is_from_me INTEGER NOT NULL,
                    handle TEXT,
                    created_at_ns INTEGER
                );
                CREATE INDEX IF NOT EXISTS idx_messages_chat ON messages(chat_guid);
                CREATE TABLE IF NOT EXISTS usage_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    model TEXT NOT NULL,
                    input_tokens INTEGER NOT NULL,
                    output_tokens INTEGER NOT NULL,
                    estimated_usd REAL NOT NULL,
                    chat_guid TEXT,
                    note TEXT
                );
                CREATE TABLE IF NOT EXISTS console_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            conn.execute(
                "INSERT OR IGNORE INTO console_settings (key, value) VALUES ('max_threads', '20')"
            )
            conn.commit()

    def get_meta(self, key: str, default: str | None = None) -> str | None:
        with self.connect() as conn:
            cur = conn.execute("SELECT value FROM meta WHERE key = ?", (key,))
            row = cur.fetchone()
            return row["value"] if row else default

    def set_meta(self, key: str, value: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO meta (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
            conn.commit()

    def get_bridge_last_rowid(self) -> int:
        v = self.get_meta("bridge_last_rowid", "0")
        try:
            return int(v or 0)
        except ValueError:
            return 0

    def set_bridge_last_rowid(self, rowid: int) -> None:
        self.set_meta("bridge_last_rowid", str(rowid))

    def get_thread_by_guid(self, chat_guid: str) -> ThreadRow | None:
        with self.connect() as conn:
            cur = conn.execute("SELECT * FROM threads WHERE chat_guid = ?", (chat_guid,))
            r = cur.fetchone()
            if not r:
                return None
            return self._row_to_thread(r)

    def create_thread(
        self,
        chat_guid: str,
        chat_identifier: str | None,
        display_name: str | None,
        chat_style: int | None,
        admin_present: bool,
    ) -> ThreadRow:
        approval_required = not admin_present
        approval_granted = admin_present
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO threads (
                    chat_guid, chat_identifier, display_name, chat_style,
                    admin_present, approval_required, approval_granted, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    chat_guid,
                    chat_identifier,
                    display_name,
                    chat_style,
                    1 if admin_present else 0,
                    1 if approval_required else 0,
                    1 if approval_granted else 0,
                    _utc_now(),
                ),
            )
            conn.commit()
        t = self.get_thread_by_guid(chat_guid)
        assert t is not None
        return t

    def touch_thread_meta(
        self,
        chat_guid: str,
        chat_identifier: str | None,
        display_name: str | None,
        chat_style: int | None,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE threads SET
                    chat_identifier = COALESCE(?, chat_identifier),
                    display_name = COALESCE(?, display_name),
                    chat_style = COALESCE(?, chat_style),
                    updated_at = ?
                WHERE chat_guid = ?
                """,
                (chat_identifier, display_name, chat_style, _utc_now(), chat_guid),
            )
            conn.commit()

    def update_thread_flags(
        self,
        chat_guid: str,
        *,
        approval_granted: bool | None = None,
        seeking_sent: bool | None = None,
        admin_dm_sent: bool | None = None,
    ) -> None:
        fields: list[str] = []
        vals: list[Any] = []
        if approval_granted is not None:
            fields.append("approval_granted = ?")
            vals.append(1 if approval_granted else 0)
        if seeking_sent is not None:
            fields.append("seeking_sent = ?")
            vals.append(1 if seeking_sent else 0)
        if admin_dm_sent is not None:
            fields.append("admin_dm_sent = ?")
            vals.append(1 if admin_dm_sent else 0)
        if not fields:
            return
        fields.append("updated_at = ?")
        vals.append(_utc_now())
        vals.append(chat_guid)
        with self.connect() as conn:
            conn.execute(
                f"UPDATE threads SET {', '.join(fields)} WHERE chat_guid = ?",
                vals,
            )
            conn.commit()

    def insert_message_if_new(
        self,
        source_rowid: int,
        chat_guid: str,
        text: str | None,
        is_from_me: bool,
        handle: str | None,
        created_at_ns: int | None,
    ) -> bool:
        with self.connect() as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO messages (source_rowid, chat_guid, text, is_from_me, handle, created_at_ns)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (source_rowid, chat_guid, text, 1 if is_from_me else 0, handle, created_at_ns),
                )
                conn.commit()
                return True
            except sqlite3.IntegrityError:
                return False

    def recent_messages(self, chat_guid: str, limit: int = 80) -> list[dict[str, Any]]:
        with self.connect() as conn:
            cur = conn.execute(
                """
                SELECT text, is_from_me, handle, source_rowid
                FROM messages WHERE chat_guid = ?
                ORDER BY source_rowid DESC
                LIMIT ?
                """,
                (chat_guid, limit),
            )
            rows = [dict(r) for r in cur.fetchall()]
        rows.reverse()
        return rows

    def record_usage(
        self,
        model: str,
        input_tokens: int,
        output_tokens: int,
        estimated_usd: float,
        chat_guid: str | None,
        note: str | None = None,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO usage_events (created_at, model, input_tokens, output_tokens, estimated_usd, chat_guid, note)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (_utc_now(), model, input_tokens, output_tokens, estimated_usd, chat_guid, note),
            )
            conn.commit()

    def usage_totals(self) -> tuple[float, int]:
        with self.connect() as conn:
            cur = conn.execute(
                "SELECT COALESCE(SUM(estimated_usd), 0), COALESCE(SUM(input_tokens + output_tokens), 0) FROM usage_events"
            )
            row = cur.fetchone()
            return float(row[0]), int(row[1])

    def list_pending_approval_guids(self) -> list[str]:
        with self.connect() as conn:
            cur = conn.execute(
                """
                SELECT chat_guid FROM threads
                WHERE approval_required = 1 AND approval_granted = 0
                """
            )
            return [r[0] for r in cur.fetchall()]

    def grant_approval(self, chat_guid: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                """
                UPDATE threads SET approval_granted = 1, updated_at = ?
                WHERE chat_guid = ? AND approval_required = 1
                """,
                (_utc_now(), chat_guid),
            )
            conn.commit()
            return cur.rowcount > 0

    def grant_all_pending(self) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                """
                UPDATE threads SET approval_granted = 1, updated_at = ?
                WHERE approval_required = 1 AND approval_granted = 0
                """,
                (_utc_now(),),
            )
            conn.commit()
            return cur.rowcount

    def list_threads(self, limit: int) -> list[ThreadRow]:
        with self.connect() as conn:
            cur = conn.execute(
                "SELECT * FROM threads ORDER BY id DESC LIMIT ?",
                (limit,),
            )
            return [self._row_to_thread(r) for r in cur.fetchall()]

    def get_console_setting(self, key: str, default: str) -> str:
        with self.connect() as conn:
            cur = conn.execute("SELECT value FROM console_settings WHERE key = ?", (key,))
            row = cur.fetchone()
            return row["value"] if row else default

    def set_console_setting(self, key: str, value: str) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO console_settings (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )
            conn.commit()

    def _row_to_thread(self, r: sqlite3.Row) -> ThreadRow:
        return ThreadRow(
            id=r["id"],
            chat_guid=r["chat_guid"],
            chat_identifier=r["chat_identifier"],
            display_name=r["display_name"],
            chat_style=r["chat_style"],
            admin_present=bool(r["admin_present"]),
            approval_required=bool(r["approval_required"]),
            approval_granted=bool(r["approval_granted"]),
            seeking_sent=bool(r["seeking_sent"]),
            admin_dm_sent=bool(r["admin_dm_sent"]),
        )
