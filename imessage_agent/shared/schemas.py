"""JSON-serializable payloads between bridge and engine."""

from __future__ import annotations

from pydantic import BaseModel, Field


class BridgeMessageRow(BaseModel):
    """One row from the Messages DB (joined with chat + handle)."""

    rowid: int
    text: str | None = None
    date_ns: int | None = Field(None, description="Apple NSDate-style nanoseconds since 2001-01-01")
    is_from_me: bool
    handle: str | None = Field(None, description="Sender phone/email when not from me")
    chat_guid: str
    chat_identifier: str | None = None
    display_name: str | None = None
    chat_style: int | None = Field(None, description="43=direct, other=group (typical)")


class BridgeSendRequest(BaseModel):
    chat_guid: str
    text: str


class BridgeSendResponse(BaseModel):
    ok: bool
    detail: str | None = None
