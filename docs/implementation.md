# Implementation guide

This document describes how the codebase is laid out, how to run it, what is **already implemented** vs **still rough**, and **everything you need to provide** (credentials and configuration).

---

## 1. Repository layout

| Path | Purpose |
|------|---------|
| `imessage_agent/bridge/` | **Thin bridge** (runs on **Agent Mac**): read `chat.db`, HTTP API, send via AppleScript. |
| `imessage_agent/engine/` | **Engine** (runs on **dev Mac**): poll bridge, SQLite store, policy/approvals, Claude, admin console. |
| `imessage_agent/shared/` | Shared Pydantic models and auth helpers. |
| `.env.example` | **Template** for all configuration — copy to `.env` on each machine (never commit `.env`). |
| `docs/architecture.md` | Target architecture (split Macs, components, costs). |
| `docs/functional-requirements.md` / `non-functional-requirements.md` | Product requirements. |

**Entry points (after install):**

```bash
imessage-bridge   # Agent Mac
imessage-engine   # Engine Mac
```

Equivalent:

```bash
python -m imessage_agent.bridge.main
python -m imessage_agent.engine.main
```

---

## 2. What is implemented (v0.1)

- **Bridge**
  - `GET /health`
  - `GET /v1/messages?after_rowid=&limit=` (Bearer `BRIDGE_TOKEN`)
  - `POST /v1/send` JSON `{ "chat_guid", "text" }`
  - `GET /v1/chat_handles?chat_guid=` — participant handles for **admin-in-chat** detection
  - Read-only open of `CHAT_DB_PATH` (default `~/Library/Messages/chat.db`)
  - **Send** via `/usr/bin/osascript` targeting `text chat id "<guid>"` (may need tuning per your macOS / chat type)

- **Engine**
  - Polls bridge on an interval; ingests new rows into **SQLite** (`DATABASE_PATH`)
  - **Thread bootstrap**: loads handles from bridge → sets `admin_present` / `approval_required` / `approval_granted`
  - **Approval handshake**: posts `SEEKING_APPROVAL_MESSAGE` to the group/thread; optional **admin DM** with participant list if `ADMIN_DM_CHAT_GUID` is set
  - **Admin approval** (via DM thread): text containing `approve <full chat_guid>` or `approve all` (only when message is from an **admin** handle and, if `ADMIN_DM_CHAT_GUID` is set, only in that thread)
  - **Triggers**: **group** = substring match on `AGENT_MENTION_NAMES`; **direct (1:1)** = every inbound line (heuristic: `chat.style == CHAT_STYLE_DIRECT`, default `43`)
  - **Claude** reply with rolling transcript; **usage** stored with **estimated USD** (`engine/pricing.py` rates — update when Anthropic changes prices)
  - **Admin console** at `http://127.0.0.1:8080/console` — HTTP Basic, username **`admin`**, password `CONSOLE_PASSWORD`; thread list + spend + `max_threads` setting

**Not fully implemented vs your FR/NFR doc (intentional v0 gaps):**

- Out-of-thread **tool** execution and explicit **tool-approval** flow (FR-012) — only messaging path exists.
- **Name learning / corrections** (FR-010/FR-011) — store has no `identity_map` usage yet.
- **Strong** anti-abuse allowlists / rate limits (FR-014) — only scaffolding.
- **Attachment** handling, **vision**, **prompt caching** — not in v0.
- AppleScript **send** reliability for **all** chat GUID formats — you may need to adjust `send.py` after testing.

---

## 3. Prerequisites

1. **Python** 3.9+ on both Macs (3.10+ recommended). The project pulls `eval-type-backport` so 3.9 can parse modern type hints for Pydantic.
2. **Two machines** (or one with two users) per `docs/architecture.md`:
   - **Agent Mac**: Messages signed in with **agent Apple ID**; bridge runs here.
   - **Engine Mac**: your dev machine; engine + console + `ANTHROPIC_API_KEY`.
3. **Private network** between them (LAN, **Tailscale**, SSH tunnel). Engine `.env` must set `BRIDGE_BASE_URL` to the Agent Mac’s reachable URL (e.g. `http://100.x.y.z:8765`).
4. **Anthropic** API key with billing.
5. **macOS permissions** on **Agent Mac**: allow **Terminal** (or your IDE) to **Automation** → **Messages**; **Full Disk Access** may be required to read `chat.db` depending on OS privacy (grant to the Python binary you use).

---

## 4. Setup steps

### 4.1 Clone and install (on each Mac that runs code)

```bash
cd iMessage-Agent
python3 -m venv .venv
source .venv/bin/activate   # or .venv\Scripts\activate on Windows (engine only; bridge is macOS-only)
pip install --upgrade pip
pip install -e .
```

### 4.2 Agent Mac — `.env`

Copy `.env.example` → `.env`. Set at minimum:

| Variable | Description |
|----------|-------------|
| `BRIDGE_TOKEN` | Long random secret; **same** value must appear on the engine. |
| `BRIDGE_BIND` | `127.0.0.1` if you tunnel; `0.0.0.0` only on trusted networks (prefer Tailscale + firewall). |
| `BRIDGE_PORT` | Default `8765`. |
| `CHAT_DB_PATH` | Usually `~/Library/Messages/chat.db` for the **agent** macOS user. |

Run:

```bash
source .venv/bin/activate
imessage-bridge
```

### 4.3 Engine Mac — `.env`

| Variable | Description |
|----------|-------------|
| `BRIDGE_BASE_URL` | Base URL of bridge (e.g. Tailscale IP). |
| `BRIDGE_TOKEN` | **Same** as Agent Mac. |
| `ANTHROPIC_API_KEY` | From Anthropic Console. |
| `CLAUDE_MODEL` | Model id (see Anthropic docs). |
| `ADMIN_ICLOUD_EMAILS` | Comma-separated; compared lowercase to handles. |
| `ADMIN_PHONE_NUMBERS` | Comma-separated; digits normalized for match. |
| `AGENT_MENTION_NAMES` | Comma-separated substrings for **group** triggers (e.g. `@MyBot,mybot`). |
| `CONSOLE_PASSWORD` | Password for console user **`admin`**. |
| `DATABASE_PATH` | e.g. `./data/engine.db`. |
| `ADMIN_DM_CHAT_GUID` | **Strongly recommended**: iMessage `chat.guid` of the **1:1** thread between **admin** and **agent**. Used to DM approval requests and to accept `approve …` commands. Find via console after some traffic or inspect `chat` table. |
| `DRY_RUN_LLM` | `true` to skip Claude (testing ingest/policy). |

Run:

```bash
source .venv/bin/activate
imessage-engine
```

Open `http://127.0.0.1:8080/console` (or your `ENGINE_BIND`/`ENGINE_PORT`).

### 4.4 Process supervision (optional)

Use `launchd` plists on each Mac to restart `imessage-bridge` / `imessage-engine` on failure or at login (document your own plist paths).

---

## 5. What I need from you to run the **full** solution

Provide (in `.env`, not in chat):

1. **`BRIDGE_TOKEN`** — one shared secret (generate e.g. `openssl rand -hex 32`).
2. **`ANTHROPIC_API_KEY`** — engine only.
3. **`CLAUDE_MODEL`** — exact model string you want billed.
4. **`ADMIN_ICLOUD_EMAILS`** and/or **`ADMIN_PHONE_NUMBERS`** — how the engine recognizes **you** in handles (must match what appears in `chat.db` / bridge participant list).
5. **`AGENT_MENTION_NAMES`** — how people @ the bot in **groups** (plain substring match in message text).
6. **`CONSOLE_PASSWORD`** — for the web console.
7. **`ADMIN_DM_CHAT_GUID`** — the **chat.guid** for your **1:1** with the agent, so approval DMs and `approve` commands work reliably.
8. **Network**: Agent Mac **host:port** reachable from engine as **`BRIDGE_BASE_URL`** (Tailscale IPs work well).
9. **Confirmation** that **Messages** is open and iMessage active for the **agent** Apple ID on the Agent Mac.

**iCloud / Apple:** the agent’s Apple ID is **not** stored in this repo — you sign in on the Agent Mac. No Apple API key exists for iMessage.

---

## 6. Operational checks

1. From **engine Mac**: `curl -H "Authorization: Bearer $BRIDGE_TOKEN" "$BRIDGE_BASE_URL/health"`
2. Same with `/v1/messages?after_rowid=0&limit=1` — should return JSON (may be `[]`).
3. Start engine; watch logs for `poll_once failed` — usually wrong URL/token or bridge down.
4. Send yourself a test **direct** message to the agent; confirm a row appears in console thread list.
5. Test **send** from engine: use `curl` to `POST /v1/send` on bridge with a known `chat_guid` (risk: sends real iMessage).

---

## 7. Security reminders

- Never commit **`.env`** or real **`chat.db`** copies.
- Keep **`BRIDGE_TOKEN`** secret; treat bridge like a remote control for Messages.
- Bind bridge to **non-public** interfaces unless you add TLS + strong auth in front.

---

## 8. Next implementation milestones (suggested)

1. Harden **AppleScript send** for your real group GUIDs (document working pattern in repo comments).
2. Add **`identity_map`** + correction parsing (FR-010/FR-011).
3. Add **tool registry** + admin approval for side effects (FR-012).
4. **Rate limits** + optional **chat allowlist** (FR-014).
5. Refresh **`pricing.py`** from Anthropic’s live table or API.

When you have the values in section 5, paste **redacted** `.env` (placeholders only) if you want a sanity review — do **not** paste real API keys or tokens into tickets.

---

## 9. Guide: `BRIDGE_BASE_URL` (item 7) and `ADMIN_DM_CHAT_GUID` (item 6)

### 9.1 `BRIDGE_BASE_URL` — how the **engine** reaches the **bridge**

The engine polls `BRIDGE_BASE_URL` over HTTP. That host must be the **Agent Mac** (where `imessage-bridge` runs), as seen from the **engine Mac**.

**Pick one approach:**

| Setup | What to put in `BRIDGE_BASE_URL` |
|--------|----------------------------------|
| **Same Mac** (co-located) | `http://127.0.0.1:8765` |
| **Same Wi‑Fi / LAN** | `http://<Agent-Mac-LAN-IP>:8765` — on Agent Mac: System Settings → Network → Wi‑Fi → Details → IP (e.g. `192.168.1.42`). Bridge must listen on that interface: set `BRIDGE_BIND=0.0.0.0` on the Agent Mac (only on trusted home networks). |
| **Tailscale (recommended for two laptops)** | Install Tailscale on both Macs. On Agent Mac run `tailscale ip -4` → use `http://100.x.y.z:8765`. Bind bridge to `0.0.0.0` or the Tailscale interface only if you prefer stricter binding. |

**Verify from the engine Mac before starting the engine:**

```bash
export BRIDGE_TOKEN='your-token'
curl -sS -H "Authorization: Bearer $BRIDGE_TOKEN" "http://REPLACE_WITH_AGENT_IP:8765/health"
```

You should see JSON like `{"ok":true,"service":"imessage-bridge"}`.

### 9.2 `ADMIN_DM_CHAT_GUID` — your **1:1** thread with the **agent**

The engine sends “please approve this group” messages **into one specific iMessage thread** and only accepts `approve …` / `approve all` from you **in that thread** (when this variable is set).

That thread must be a **direct message** between **your personal Apple ID** (phone or iCloud) and the **agent’s Apple ID** — the same conversation where you would text the bot privately.

**Steps:**

1. On the **Agent Mac**, open **Messages** and start (or open) a **1:1** chat: **you → agent**.
2. Send any message there (e.g. “hi”) so the chat exists in `chat.db`.
3. On that same Mac, run the helper (read-only):

   ```bash
   cd /path/to/iMessage-Agent
   python3 scripts/list_imessage_chats.py
   ```

4. In the output, find the row that matches your **1:1** with the agent (check `display_name`, `chat_identifier`, or trial-and-error). Copy the full **`guid:`** line value — that string is `ADMIN_DM_CHAT_GUID`.

**Tips:**

- **Direct chats** often have `style` **43** in the listing (heuristic used elsewhere in the app); groups differ.
- If several rows look similar, pick the `guid` for the thread where only you and the agent appear; you can temporarily set a wrong value, send a test message, and re-run the script to see which `guid` updates.

### 9.3 If you skip `ADMIN_DM_CHAT_GUID`

Approval DMs to you will **not** be sent automatically. You can still use `approve all` / `approve <guid>` from **any** thread where the engine sees your handle as admin **only if** `ADMIN_DM_CHAT_GUID` is **unset** — that mode is weaker; setting the DM thread is strongly recommended.
