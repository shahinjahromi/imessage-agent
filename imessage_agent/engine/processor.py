from __future__ import annotations

import asyncio
import logging
import sqlite3

import httpx
from imessage_agent.engine.bridge_client import BridgeClient
from imessage_agent.engine.identity import any_admin_in_handles, handle_is_admin
from imessage_agent.engine.llm import generate_reply
from imessage_agent.engine.settings import EngineSettings
from imessage_agent.engine.store import EngineStore, ThreadRow
from imessage_agent.shared.schemas import BridgeMessageRow

log = logging.getLogger(__name__)


def _is_group_chat(row: BridgeMessageRow, settings: EngineSettings) -> bool:
    if row.chat_style is None:
        return True
    return row.chat_style != settings.chat_style_direct


def _is_trigger(row: BridgeMessageRow, settings: EngineSettings) -> bool:
    if row.is_from_me:
        return False
    text = (row.text or "").lower()
    if not text.strip():
        return False
    if _is_group_chat(row, settings):
        return any(tok in text for tok in settings.mention_tokens())
    return True


class InboundProcessor:
    def __init__(self, settings: EngineSettings, store: EngineStore, bridge: BridgeClient) -> None:
        self.settings = settings
        self.store = store
        self.bridge = bridge
        self._lock = asyncio.Lock()

    async def poll_loop(self, stop_event: asyncio.Event) -> None:
        interval = self.settings.bridge_poll_interval_sec
        while True:
            if stop_event.is_set():
                break
            try:
                async with self._lock:
                    await self.poll_once()
            except httpx.HTTPError as e:
                log.warning("bridge unreachable or HTTP error: %s", e)
            except Exception:
                log.exception("poll_once failed")
            try:
                await asyncio.sleep(interval)
            except asyncio.CancelledError:
                break

    async def poll_once(self) -> None:
        last = self.store.get_bridge_last_rowid()
        rows = await self.bridge.fetch_messages(last)
        max_row = last
        for row in rows:
            max_row = max(max_row, row.rowid)
            await self._handle_row(row)
        if max_row > last:
            self.store.set_bridge_last_rowid(max_row)

    async def _handle_row(self, row: BridgeMessageRow) -> None:
        new = self.store.insert_message_if_new(
            row.rowid,
            row.chat_guid,
            row.text,
            row.is_from_me,
            row.handle,
            row.date_ns,
        )
        if not new:
            return

        if not row.is_from_me:
            await self._try_parse_admin_approval(row)

        thread = self.store.get_thread_by_guid(row.chat_guid)
        if thread is None:
            thread = await self._bootstrap_thread(row)
            if thread is None:
                return
        else:
            self.store.touch_thread_meta(
                row.chat_guid,
                row.chat_identifier,
                row.display_name,
                row.chat_style,
            )

        if thread.approval_required and not thread.approval_granted:
            await self._ensure_approval_handshake(thread)

        if not row.is_from_me:
            await self._maybe_reply(row, thread)

    async def _bootstrap_thread(self, row: BridgeMessageRow) -> ThreadRow | None:
        try:
            handles = await self.bridge.chat_handles(row.chat_guid)
        except Exception:
            log.exception("chat_handles failed for %s", row.chat_guid)
            handles = []
        admin_ok = any_admin_in_handles(handles, self.settings)
        try:
            self.store.create_thread(
                row.chat_guid,
                row.chat_identifier,
                row.display_name,
                row.chat_style,
                admin_ok,
            )
        except sqlite3.IntegrityError:
            return self.store.get_thread_by_guid(row.chat_guid)
        except Exception:
            log.exception("create_thread failed")
            return None
        t2 = self.store.get_thread_by_guid(row.chat_guid)
        log.info(
            "new thread %s admin_present=%s approval_required=%s",
            row.chat_guid[:48],
            admin_ok,
            t2.approval_required if t2 else "?",
        )
        return t2

    async def _ensure_approval_handshake(self, thread: ThreadRow) -> None:
        if thread.seeking_sent:
            return
        try:
            r = await self.bridge.send(thread.chat_guid, self.settings.seeking_approval_template)
            if not r.ok:
                log.warning("seeking approval send failed: %s", r.detail)
        except Exception:
            log.exception("seeking approval send exception")
        self.store.update_thread_flags(thread.chat_guid, seeking_sent=True)

        if self.settings.admin_dm_chat_guid and not thread.admin_dm_sent:
            handles = []
            try:
                handles = await self.bridge.chat_handles(thread.chat_guid)
            except Exception:
                log.exception("handles for admin dm")
            body = (
                f"Agent added to a chat that needs your approval.\n"
                f"Participants: {', '.join(handles) or '(unknown)'}\n"
                f"chat_guid:\n{thread.chat_guid}\n\n"
                f"Reply here with: approve {thread.chat_guid}\n"
                f"Or: approve all"
            )
            try:
                r2 = await self.bridge.send(self.settings.admin_dm_chat_guid, body)
                if not r2.ok:
                    log.warning("admin DM failed: %s", r2.detail)
            except Exception:
                log.exception("admin DM exception")
            self.store.update_thread_flags(thread.chat_guid, admin_dm_sent=True)

    async def _try_parse_admin_approval(self, row: BridgeMessageRow) -> None:
        if not row.handle or not handle_is_admin(row.handle, self.settings):
            return
        if self.settings.admin_dm_chat_guid and row.chat_guid != self.settings.admin_dm_chat_guid:
            return
        text = (row.text or "").strip().lower()
        if "approve all" in text:
            n = self.store.grant_all_pending()
            log.info("admin approved all pending (%s threads)", n)
            return
        if "approve" not in text:
            return
        if self.settings.admin_dm_chat_guid is None:
            for g in self.store.list_pending_approval_guids():
                if g and g in (row.text or ""):
                    self.store.grant_approval(g)
                    log.info("admin approved %s", g[:48])
            return
        for g in self.store.list_pending_approval_guids():
            if g in (row.text or ""):
                self.store.grant_approval(g)
                log.info("admin approved %s", g[:48])

    async def _maybe_reply(self, row: BridgeMessageRow, thread: ThreadRow) -> None:
        if not _is_trigger(row, self.settings):
            return
        if thread.approval_required and not thread.approval_granted:
            return

        msgs = self.store.recent_messages(row.chat_guid, limit=80)
        lines = []
        for m in msgs:
            who = "me" if m["is_from_me"] else (m["handle"] or "them")
            t = m["text"] or ""
            lines.append(f"{who}: {t}")

        prompt = (row.text or "").strip()
        try:
            reply, inp, out, usd = await generate_reply(
                settings=self.settings,
                user_prompt=prompt,
                transcript_lines=lines,
            )
        except Exception:
            log.exception("LLM failed")
            return

        self.store.record_usage(
            self.settings.claude_model,
            inp,
            out,
            usd,
            row.chat_guid,
            note="reply",
        )
        try:
            sr = await self.bridge.send(row.chat_guid, reply)
            if not sr.ok:
                log.warning("reply send failed: %s", sr.detail)
        except Exception:
            log.exception("reply send exception")
