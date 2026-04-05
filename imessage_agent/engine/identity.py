from __future__ import annotations

from imessage_agent.engine.settings import EngineSettings


def normalize_handle(h: str | None) -> str:
    if not h:
        return ""
    return h.strip().lower()


def handle_is_admin(handle: str | None, settings: EngineSettings) -> bool:
    h = normalize_handle(handle)
    if not h:
        return False
    if "@" in h:
        return h in settings.admin_emails_list()
    digits = "".join(c for c in h if c.isdigit())
    if digits and digits in settings.admin_phones_normalized():
        return True
    # Also compare if configured phone is substring (last 10 digits)
    for p in settings.admin_phones_normalized():
        if len(p) >= 10 and digits.endswith(p[-10:]):
            return True
        if digits and p.endswith(digits):
            return True
    return False


def any_admin_in_handles(handles: list[str], settings: EngineSettings) -> bool:
    return any(handle_is_admin(h, settings) for h in handles)
