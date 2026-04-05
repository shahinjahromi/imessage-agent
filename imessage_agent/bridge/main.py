from __future__ import annotations

import uvicorn

from imessage_agent.bridge.app import create_bridge_app
from imessage_agent.bridge.settings import BridgeSettings


def run() -> None:
    settings = BridgeSettings()
    if not settings.bridge_token:
        raise SystemExit("BRIDGE_TOKEN must be set (see .env.example)")
    app = create_bridge_app(settings)
    uvicorn.run(
        app,
        host=settings.bridge_bind,
        port=settings.bridge_port,
        log_level="info",
    )


if __name__ == "__main__":
    run()
