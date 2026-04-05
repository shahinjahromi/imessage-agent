from __future__ import annotations

from fastapi import Depends, FastAPI, Query
from fastapi.security import HTTPAuthorizationCredentials

from imessage_agent.bridge.chat_db import fetch_messages_after
from imessage_agent.bridge.participants import list_handles_for_chat
from imessage_agent.bridge.send import send_via_applescript
from imessage_agent.bridge.settings import BridgeSettings
from imessage_agent.shared.auth import security, verify_bearer
from imessage_agent.shared.schemas import BridgeMessageRow, BridgeSendRequest, BridgeSendResponse


def create_bridge_app(settings: BridgeSettings) -> FastAPI:
    app = FastAPI(title="iMessage Bridge", version="0.1.0")

    async def require_token(
        credentials: HTTPAuthorizationCredentials | None = Depends(security),
    ) -> None:
        verify_bearer(settings.bridge_token, credentials)

    @app.get("/health")
    def health() -> dict:
        return {"ok": True, "service": "imessage-bridge"}

    @app.get("/v1/messages", dependencies=[Depends(require_token)])
    def list_messages(
        after_rowid: int = Query(0, ge=0),
        limit: int = Query(200, ge=1, le=500),
    ) -> list[BridgeMessageRow]:
        return fetch_messages_after(settings.resolved_db_path(), after_rowid, limit)

    @app.post("/v1/send", dependencies=[Depends(require_token)])
    def send_message(body: BridgeSendRequest) -> BridgeSendResponse:
        ok, detail = send_via_applescript(body.chat_guid, body.text)
        return BridgeSendResponse(ok=ok, detail=detail or None)

    @app.get("/v1/chat_handles", dependencies=[Depends(require_token)])
    def chat_handles(chat_guid: str = Query(..., min_length=1)) -> list[str]:
        """Participant handles (phones/emails) for admin-presence checks (FR-005)."""
        return list_handles_for_chat(settings.resolved_db_path(), chat_guid)

    return app
