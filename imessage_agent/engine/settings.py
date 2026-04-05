from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class EngineSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    engine_bind: str = Field(default="127.0.0.1", validation_alias="ENGINE_BIND")
    engine_port: int = Field(default=8080, validation_alias="ENGINE_PORT")
    database_path: Path = Field(default=Path("data/engine.db"), validation_alias="DATABASE_PATH")

    bridge_base_url: str = Field(default="http://127.0.0.1:8765", validation_alias="BRIDGE_BASE_URL")
    bridge_token: str = Field(default="", validation_alias="BRIDGE_TOKEN")
    bridge_poll_interval_sec: float = Field(default=2.0, validation_alias="BRIDGE_POLL_INTERVAL_SEC")

    anthropic_api_key: str = Field(default="", validation_alias="ANTHROPIC_API_KEY")
    claude_model: str = Field(default="claude-sonnet-4-20250514", validation_alias="CLAUDE_MODEL")

    admin_icloud_emails: str = Field(default="", validation_alias="ADMIN_ICLOUD_EMAILS")
    admin_phone_numbers: str = Field(default="", validation_alias="ADMIN_PHONE_NUMBERS")

    agent_mention_names: str = Field(
        default="@agent,agent",
        validation_alias="AGENT_MENTION_NAMES",
        description="Comma-separated triggers for group chats",
    )

    console_password: str = Field(default="", validation_alias="CONSOLE_PASSWORD")

    dry_run_llm: bool = Field(default=False, validation_alias="DRY_RUN_LLM")

    # Optional: chat.db guid for the iMessage thread used to DM the admin (1:1 with admin).
    admin_dm_chat_guid: str | None = Field(default=None, validation_alias="ADMIN_DM_CHAT_GUID")

    seeking_approval_template: str = Field(
        default="This assistant is waiting for the owner to approve participation in this chat before it can respond.",
        validation_alias="SEEKING_APPROVAL_MESSAGE",
    )

    # chat.style in Apple DB is often 43 for direct messages (heuristic; tune if needed).
    chat_style_direct: int = Field(default=43, validation_alias="CHAT_STYLE_DIRECT")

    def admin_emails_list(self) -> list[str]:
        return [x.strip().lower() for x in self.admin_icloud_emails.split(",") if x.strip()]

    def admin_phones_normalized(self) -> list[str]:
        out = []
        for x in self.admin_phone_numbers.split(","):
            d = "".join(c for c in x if c.isdigit())
            if d:
                out.append(d)
        return out

    def mention_tokens(self) -> list[str]:
        return [x.strip().lower() for x in self.agent_mention_names.split(",") if x.strip()]
