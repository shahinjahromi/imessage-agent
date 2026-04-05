from __future__ import annotations

import logging
import sys

import uvicorn

from imessage_agent.engine.app import create_engine_app
from imessage_agent.engine.settings import EngineSettings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
    stream=sys.stdout,
)


def run() -> None:
    settings = EngineSettings()
    if not settings.bridge_token:
        raise SystemExit("BRIDGE_TOKEN must be set")
    if not settings.console_password:
        raise SystemExit("CONSOLE_PASSWORD must be set (see .env.example)")
    if not settings.anthropic_api_key and not settings.dry_run_llm:
        logging.warning(
            "ANTHROPIC_API_KEY is empty — replies will fail until set, or set DRY_RUN_LLM=true"
        )
    app = create_engine_app(settings)
    uvicorn.run(
        app,
        host=settings.engine_bind,
        port=settings.engine_port,
        log_level="info",
    )


if __name__ == "__main__":
    run()
