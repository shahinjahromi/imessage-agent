from __future__ import annotations

import httpx

from imessage_agent.shared.schemas import BridgeMessageRow, BridgeSendRequest, BridgeSendResponse


class BridgeClient:
    def __init__(self, base_url: str, token: str) -> None:
        self._base = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {token}"}

    async def fetch_messages(self, after_rowid: int) -> list[BridgeMessageRow]:
        async with httpx.AsyncClient(timeout=30.0) as client:
            r = await client.get(
                f"{self._base}/v1/messages",
                params={"after_rowid": after_rowid, "limit": 500},
                headers=self._headers,
            )
            r.raise_for_status()
            return [BridgeMessageRow.model_validate(x) for x in r.json()]

    async def send(self, chat_guid: str, text: str) -> BridgeSendResponse:
        async with httpx.AsyncClient(timeout=60.0) as client:
            r = await client.post(
                f"{self._base}/v1/send",
                json=BridgeSendRequest(chat_guid=chat_guid, text=text).model_dump(),
                headers=self._headers,
            )
            r.raise_for_status()
            return BridgeSendResponse.model_validate(r.json())

    async def chat_handles(self, chat_guid: str) -> list[str]:
        async with httpx.AsyncClient(timeout=30.0) as client:
            r = await client.get(
                f"{self._base}/v1/chat_handles",
                params={"chat_guid": chat_guid},
                headers=self._headers,
            )
            r.raise_for_status()
            return list(r.json())
