from __future__ import annotations

import asyncio
import logging
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.templating import Jinja2Templates

from imessage_agent.engine.bridge_client import BridgeClient
from imessage_agent.engine.processor import InboundProcessor
from imessage_agent.engine.settings import EngineSettings
from imessage_agent.engine.store import EngineStore

log = logging.getLogger(__name__)

security_basic = HTTPBasic(auto_error=False)
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))


def create_engine_app(settings: EngineSettings) -> FastAPI:
    store = EngineStore(settings.database_path)
    store.init_schema()
    bridge = BridgeClient(settings.bridge_base_url, settings.bridge_token)
    processor = InboundProcessor(settings, store, bridge)
    stop_event = asyncio.Event()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        log.info("engine starting poll loop")
        task = asyncio.create_task(processor.poll_loop(stop_event))
        yield
        stop_event.set()
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        log.info("engine stopped")

    app = FastAPI(title="iMessage Agent Engine", version="0.1.0", lifespan=lifespan)

    def require_console_password(credentials: HTTPBasicCredentials | None = Depends(security_basic)) -> None:
        if not settings.console_password:
            raise HTTPException(status_code=503, detail="CONSOLE_PASSWORD not configured")
        if credentials is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                headers={"WWW-Authenticate": "Basic"},
            )
        user_ok = secrets.compare_digest(credentials.username, "admin")
        pass_ok = secrets.compare_digest(credentials.password, settings.console_password)
        if not (user_ok and pass_ok):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                headers={"WWW-Authenticate": "Basic"},
            )

    @app.get("/health")
    async def health() -> dict:
        return {"ok": True, "service": "imessage-engine"}

    @app.get("/")
    async def root() -> RedirectResponse:
        return RedirectResponse("/console", status_code=302)

    @app.get("/console", response_class=HTMLResponse)
    async def console_page(
        request: Request,
        _: None = Depends(require_console_password),
    ) -> HTMLResponse:
        max_threads = int(store.get_console_setting("max_threads", "20"))
        threads = store.list_threads(limit=max_threads)
        total_usd, _tok = store.usage_totals()
        return templates.TemplateResponse(
            "console.html",
            {
                "request": request,
                "threads": threads,
                "max_threads": max_threads,
                "total_usd": total_usd,
            },
        )

    @app.post("/console/max_threads")
    async def console_max_threads(
        max_threads: int = Form(..., ge=1, le=200),
        _: None = Depends(require_console_password),
    ) -> RedirectResponse:
        store.set_console_setting("max_threads", str(max_threads))
        return RedirectResponse("/console", status_code=303)

    @app.get("/api/summary")
    async def api_summary(_: None = Depends(require_console_password)) -> dict:
        total_usd, total_tok = store.usage_totals()
        max_threads = int(store.get_console_setting("max_threads", "20"))
        return {
            "estimated_spend_usd": round(total_usd, 6),
            "total_tokens_accounted": total_tok,
            "max_threads": max_threads,
        }

    @app.get("/api/threads")
    async def api_threads(_: None = Depends(require_console_password)) -> dict:
        max_threads = int(store.get_console_setting("max_threads", "20"))
        rows = store.list_threads(limit=max_threads)
        return {
            "threads": [
                {
                    "chat_guid": t.chat_guid,
                    "display_name": t.display_name,
                    "admin_present": t.admin_present,
                    "approval_required": t.approval_required,
                    "approval_granted": t.approval_granted,
                }
                for t in rows
            ]
        }

    @app.get("/api/threads/{chat_guid:path}/messages")
    async def api_thread_messages(
        chat_guid: str,
        _: None = Depends(require_console_password),
    ) -> dict:
        return {"messages": store.recent_messages(chat_guid, limit=200)}

    return app
