#!/usr/bin/env python3
"""
List recent iMessage chats from the local Messages database (read-only).

Run on the Mac where Messages is signed in (Agent Mac or your personal Mac for inspection).
Helps you find chat.guid values for ADMIN_DM_CHAT_GUID (your 1:1 with the agent).

Usage:
  python3 scripts/list_imessage_chats.py
  python3 scripts/list_imessage_chats.py /path/to/chat.db
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path


def main() -> None:
    db = Path.home() / "Library" / "Messages" / "chat.db"
    if len(sys.argv) > 1:
        db = Path(sys.argv[1]).expanduser()
    if not db.exists():
        print(f"Not found: {db}", file=sys.stderr)
        sys.exit(1)
    uri = f"file:{db.resolve()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5.0)
    try:
        rows = conn.execute(
            """
            SELECT ROWID, guid, chat_identifier, display_name, style
            FROM chat
            ORDER BY ROWID DESC
            LIMIT 40
            """
        ).fetchall()
    except sqlite3.Error as e:
        print(f"SQLite error: {e}", file=sys.stderr)
        sys.exit(1)
    finally:
        conn.close()

    print("ROWID | style | display_name | chat_identifier")
    print("-" * 72)
    for rowid, guid, ident, dname, style in rows:
        ident = ident or ""
        dname = dname or ""
        print(f"{rowid:5} | {style!s:5} | {dname[:28]!r} | {ident[:36]}")
        print(f"      guid: {guid}")
        print()


if __name__ == "__main__":
    main()
