from __future__ import annotations

import subprocess


def send_via_applescript(chat_guid: str, text: str) -> tuple[bool, str]:
    """
    Send an iMessage using Messages.app automation.

    `chat_guid` must match the `chat.guid` value from chat.db (e.g. iMessage;+;...).
    May require Automation permission for Terminal/Python in System Settings.
    """
    if not chat_guid.strip():
        return False, "empty chat_guid"
    safe_guid = chat_guid.replace("\\", "\\\\").replace('"', '\\"')
    safe_text = text.replace("\\", "\\\\").replace('"', '\\"')

    script = f'''
    tell application "Messages"
        set targetChat to a reference to text chat id "{safe_guid}"
        send "{safe_text}" to targetChat
    end tell
    '''
    try:
        result = subprocess.run(
            ["/usr/bin/osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if result.returncode != 0:
            err = (result.stderr or result.stdout or "").strip() or f"exit {result.returncode}"
            return False, err
        return True, ""
    except subprocess.TimeoutExpired:
        return False, "osascript timeout"
    except Exception as e:
        return False, str(e)
