from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class BridgeSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    bridge_bind: str = Field(default="127.0.0.1", validation_alias="BRIDGE_BIND")
    bridge_port: int = Field(default=8765, validation_alias="BRIDGE_PORT")
    bridge_token: str = Field(default="", validation_alias="BRIDGE_TOKEN")
    chat_db_path: Path = Field(
        default=Path.home() / "Library" / "Messages" / "chat.db",
        validation_alias="CHAT_DB_PATH",
    )

    def resolved_db_path(self) -> Path:
        return self.chat_db_path.expanduser().resolve()
