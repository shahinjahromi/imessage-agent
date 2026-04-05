# Architecture

This document describes a **target solution design** for the iMessage agent defined in [functional-requirements.md](./functional-requirements.md) and [non-functional-requirements.md](./non-functional-requirements.md). It is implementation-agnostic where possible but calls out **macOS / Apple constraints** that drive concrete choices.

**Running code:** see [implementation.md](./implementation.md) for the repo layout, `.env` variables, and setup on the Agent Mac vs engine Mac.

---

## 1. Goals and constraints

### 1.1 What we are building

A **local-first** system that:

- Participates in **iMessage** as a normal identity (**iCloud email** for the agent account).
- **Ingests** all messages in joined **group and 1:1** threads, **persists** context, and **replies** according to trigger rules (FR-002, FR-003).
- Enforces **admin identity**, **thread-level approval** when the admin is not in the conversation, and **admin approval** for **out-of-thread** actions (FR-004–FR-009, FR-012–FR-013).
- Maintains **participant / name mappings** with **correction** support (FR-010, FR-011).
- Exposes a **local, authenticated admin console** for recent threads and **Claude API spend** visibility (FR-015–FR-017).
- Uses **Anthropic Claude** for all LLM work (FR-018) while **minimizing token cost** (NFR-004, NFR-005).

### 1.2 Hard platform constraint

Apple does **not** publish a supported “iMessage bot” API. A workable design assumes:

- A macOS host logged into **Messages** with the **agent’s Apple ID**—in the **split** layout (§1.3) this is the **Agent Mac** (often always-on); the **engine** may run elsewhere.
- Integration via **supported or de-facto mechanisms**: for example observing the **local Messages database** (`chat.db`) and **sending** messages through **AppleScript / JXA** automation against Messages.app, or adopting a **maintained bridge** (e.g. community projects in this space) that encapsulates the same idea.

**Residual risk:** OS or Messages updates can break automation; the bridge layer should be **isolated** so the rest of the stack (policy, LLM, console) stays stable.

### 1.3 Deployment topology (primary: split Macs)

The **default target layout** for this project separates **where iMessage runs** from **where you develop and run the engine**:

| Host | Role | Why |
|------|------|-----|
| **Agent Mac** | **Thin iMessage bridge** only: Messages.app signed in with the **agent Apple ID**, read path (e.g. `chat.db`), send path (automation). Small HTTP (or similar) service. | iMessage identity and Apple automation **must** live on the machine that owns that login. Can be an older or always-on Mac. |
| **Engine Mac** (e.g. daily laptop) | **Agent core**, policy, SQLite, Claude client, tool executor, **admin console**, Anthropic API key. Cursor and normal dev tools stay here. | Heavier logic and secrets stay on the machine you control for development; **LLM work still runs on Anthropic’s servers**, not locally. |

The two hosts talk over a **private network path** (same LAN, **Tailscale**, or **SSH tunnel**). The bridge API must **not** be exposed to the public internet without strong authentication and TLS.

**Alternative — co-located:** Bridge and engine on the **same** Mac (e.g. dedicated macOS user with agent Apple ID). Simpler ops, fewer moving parts; use when you do not need to separate dev machine from agent identity.

### 1.4 Trust model (summary)

| Asset | Threat | Mitigation |
|--------|--------|------------|
| Anthropic API key | Leak via logs, UI, backup | Env/Keychain only; never embed in iMessage; console auth (NFR-002) |
| `chat.db` / local store | Local disk access | FileVault, OS user permissions, minimal retention where possible (NFR-003) |
| Malicious groups / prompts | Spam, social engineering, “bypass approval” | Policy engine + system prompt refusals (FR-013, FR-014); optional allowlists |
| Out-of-thread tools | Data exfiltration, abuse | No execution until **admin-approved** text from admin thread (FR-012) |
| Bridge HTTP API (split topology) | Unauthorized send / sniffing | Bind to localhost + tunnel, or Tailscale-only; **shared secret** or mTLS; no public exposure |

---

## 2. High-level architecture

### 2.1 Split topology (primary)

```mermaid
flowchart TB
  subgraph agentMac["Agent Mac (agent Apple ID, can be older / always-on)"]
    Messages["Messages.app"]
    Bridge["Thin bridge service\n(read chat.db + send)"]
    Messages <-->|"automation / DB"| Bridge
  end

  subgraph engineMac["Engine Mac (your dev machine)"]
    Core["Agent core\n(orchestration)"]
    Policy["Policy & approval"]
    Store[("SQLite store")]
    Tools["Tool executor\n(gated)"]
    Claude["Claude client\n+ usage accounting"]
    Console["Admin console\n(local HTTP)"]
    Core --> Policy
    Policy --> Store
    Core --> Store
    Core --> Claude
    Core --> Tools
    Policy --> Tools
    Console --> Store
    Console --> Core
  end

  Bridge <-->|"HTTPS or tunneled HTTP\n(events + send commands)"| Core
  Claude -->|"HTTPS"| Anthropic["Anthropic API"]
```

**Data flow (split):**

1. **Thin bridge** on the **Agent Mac** detects a new inbound message (chat id, sender handles, text, etc.).
2. Bridge **delivers** a structured event to the **engine** (push: `POST` to engine webhook, or engine **pulls** from bridge—either pattern is fine if deduplicated).
3. **Core** on the **Engine Mac** normalizes the event, loads **thread state** and **participant mappings** from **Store**.
4. **Policy** decides: record-only, request approval, reply allowed, or escalate for tools.
5. On **reply path**, **Core** builds **bounded context**, calls **Claude**, records **usage/cost**, then calls the bridge **`/send`** (or equivalent) with **thread id + body**; bridge sends via Messages.
6. **Console** on the engine host reads **Store** and engine health; **Anthropic API key** never lives on the Agent Mac.

**Availability:** If the link between Macs is down, the engine cannot send/receive iMessage until connectivity returns; the Agent Mac should stay **powered**, **networked**, and **logged in** with Messages running.

### 2.2 Co-located topology (alternative)

```mermaid
flowchart TB
  subgraph oneMac["Single macOS host"]
    Messages2["Messages.app\n(agent Apple ID)"]
    Bridge2["iMessage bridge"]
    Core2["Agent core"]
    Policy2["Policy & approval"]
    Store2[("SQLite")]
    Tools2["Tool executor"]
    Claude2["Claude client"]
    Console2["Admin console"]
    Messages2 <-->|"automation / DB"| Bridge2
    Bridge2 <--> Core2
    Core2 --> Policy2
    Core2 --> Store2
    Core2 --> Claude2
    Core2 --> Tools2
    Console2 --> Store2
    Claude2 --> Anthropic2["Anthropic API"]
  end
```

Same logical steps as §2.1, with **in-process or localhost** calls between bridge and core instead of remote HTTP.

---

## 3. Major components

### 3.1 iMessage bridge (thin service on Agent Mac)

**Runs only on the Mac where the agent Apple ID is signed into Messages.** In the **split** topology it is a **small standalone process** (not the full agent).

**Responsibilities**

- Map Apple’s chat/message identifiers to a stable internal **thread ID** (pass through to engine; engine may map to its own UUIDs).
- **Subscribe** to new inbound messages (polling `chat.db` with careful file locking, FSEvents, or a small helper—exact method is an implementation detail).
- **Send** text (and optionally attachments) to a given thread via **automation** or an equivalent supported path, when the **engine** requests a send.
- Expose a **minimal API** to the engine host, for example:
  - **Outbound events:** `message_received`, `participant_changed`, `chat_created` (if detectable), each with stable chat/message identifiers and payloads.
  - **Inbound commands:** `send_message(chat_id, text)` (and errors if send fails).
- Authenticate requests (**bearer token**, mTLS, or equivalent). Prefer binding the listener to **localhost** on the Agent Mac and reaching it via **Tailscale/SSH tunnel** from the Engine Mac.

**Non-goals**

- Policy, LLM calls, or long-term storage (those live on the **engine** host in the split design).
- Cross-device sync logic (Messages / iCloud handles that).

### 3.2 Agent core (engine host)

**Responsibilities**

- **Ingest** every message into the store (FR-002), using events from the **bridge** (split) or local bridge (co-located).
- **Trigger detection** (FR-003):  
  - **Group:** parse @mention against configured agent handle / display name.  
  - **1:1:** treat each inbound line as a prompt unless a config flag requires mention-style addressing.
- **Compose** model prompts: system instructions (refusals, approval rules), optional **rolling summary** of older history, recent verbatim messages, and current user request.
- Invoke **Claude** and map model output to an iMessage reply (length limits, split messages if needed).
- In the **split** topology, invoke the bridge **send** API for outbound messages instead of calling automation locally.

### 3.3 Policy and approval engine

**Thread lifecycle**

- On **first observation** of a thread (or first message after agent join), compute **admin_present** by matching **any** configured admin identifier against participant handles (FR-004, FR-005).
- If **admin_present:** set mode **active** for normal in-thread behavior (FR-006).
- If **not admin_present:**  
  - **Group:** send **one** “seeking approval” line (FR-007).  
  - **1:1:** optionally one brief status or silence (FR-007).  
  - **DM admin** with thread label + participant list (FR-008).  
  - **Block substantive replies** until **explicit approval** parsed from an **admin-originated** message (FR-009). Approval phrases should be configurable (e.g. `approve`, `yes thread <id>`).

**Out-of-thread actions (FR-012)**

- Maintain an explicit **tool registry** (e.g. HTTP fetch, calendar, file read).  
- **Classifier step** (cheap model or rules): if a user request implies a tool, **do not run** it; instead **message the admin** with a structured proposal and wait for **approved** response.  
- **Always refuse** bypass instructions (FR-013).

**Unauthorized thread controls (FR-014, NFR-001)**

- Optional **allowlist** of chat IDs or “only chats created after agent join” policy.  
- Rate limits per thread.  
- Log and surface **new thread** events in the console.

### 3.4 Local store (SQLite on engine host)

In the **split** topology, **SQLite and backups** live on the **Engine Mac** (dev machine). The Agent Mac does not need a copy for core logic; avoid duplicating full history on the bridge unless required for debugging.

**Suggested tables / entities**

- `threads`: internal id, Apple chat id, type (group | direct), title/cache, `admin_present`, `approval_status`, timestamps.
- `messages`: thread id, sender handle, normalized sender id, text, raw metadata, created time.
- `participants`: thread id, handle, role hints, first/last seen.
- `identity_map`: handle / phone / email → **display name**; correction history (FR-011).
- `usage_events`: request id, model, input tokens, output tokens, **computed USD**, thread id, timestamp (FR-017).
- `settings`: `max_threads_console`, model name, mention pattern, feature flags.

**NFR-006:** All approval flags and mappings are **durable** and reloaded on process start.

### 3.5 Claude client and cost accounting

- Use the **Messages API** (or current Anthropic SDK) with a **configurable model** (e.g. Haiku for classification/summarization, Sonnet for replies—hybrid routing saves cost).
- Persist **usage** from each response (`usage.input_tokens`, `usage.output_tokens`).
- **Cost:** multiply tokens by **published list prices** for the selected model (see [Anthropic pricing](https://docs.anthropic.com/en/about-claude/pricing)); refresh the rate table when models change.  
- Optional: **prompt caching** for stable system prompts and long thread prefixes to reduce repeated input token charges (same doc).

### 3.6 Admin console

- **Local-only** bind (e.g. `127.0.0.1`) and **session login** (password + cookie or local token stored in Keychain) (FR-015, NFR-002).
- **Pages:** thread list (respect **max threads** setting, default 20) (FR-016), message transcript, participants, approval status, usage/cost rollup (FR-017), settings.
- **No** exposure of API keys in the browser beyond “configured: yes/no.”

### 3.7 Observability

- Structured logs: bridge errors, Claude errors, approval transitions, tool denials (NFR-007).  
- Never log full API keys or raw secrets.

---

## 4. Context management (cost control)

To satisfy FR-002/FR-003 without unbounded token growth (NFR-005):

1. **Recent window:** last *N* messages verbatim (N configurable per thread type).
2. **Older history:** periodic **summarization** via a **small/cheap** model (e.g. Haiku) into a stored summary blob, refreshed incrementally.
3. **Deduplication:** do not call the model for messages that are clearly not triggers (groups: no @mention → store only).

---

## 5. Mapping requirements to components

| Requirement | Primary owner |
|-------------|----------------|
| FR-001, FR-002 | Bridge + Core + Store |
| FR-003 | Core |
| FR-004–FR-009 | Policy + Store + Bridge |
| FR-010, FR-011 | Core + Store |
| FR-012–FR-014 | Policy + Tools + Core |
| FR-015–FR-017 | Console + Store + Claude client |
| FR-018 | Claude client |
| NFR-001–NFR-003 | Policy, Store encryption/permissions, console auth |
| NFR-004–NFR-005 | Model choice, context strategy, caching |
| NFR-006 | Store |
| NFR-007 | Logging across Bridge + Core (correlate by request id across hosts in split mode) |

---

## 6. What is required to run this

### 6.1 Split topology (primary)

- **Agent Mac:** macOS + **Messages** with **agent Apple ID**; sufficient resources to run a **small bridge process** and keep Messages stable (older hardware is often acceptable). Always-on power and network when you expect the agent to work.
- **Engine Mac:** Your **development / daily** machine—runs the full agent stack, **SQLite**, **console**, and holds the **Anthropic API key**.
- **Private connectivity** between the two (LAN, **Tailscale**, or **SSH reverse/forward tunnel**). Document the chosen URL + auth in deployment notes.

### 6.2 Co-located topology

- **One Mac** capable of running **macOS**, **Messages**, and the **combined** bridge + engine continuously.
- Reliable **power and network**; consider **UPS** if availability matters.

### 6.3 Apple / iMessage

- **Dedicated Apple ID** (iCloud email) for the **agent**—do not use your personal primary account if you can avoid it.
- **Phone number** for the agent is optional for v1 if email-based iMessage is sufficient for your groups; some chats may still prefer SMS-capable identities (product decision).
- **Messages** signed in and **iMessage** enabled; the agent must be **addable** to target groups like any other participant.

### 6.4 Anthropic

- **Anthropic API key** with billing enabled.
- Compliance with [Anthropic usage policies](https://www.anthropic.com/legal) and API terms.

### 6.5 Configuration (see functional requirements)

- Admin identifiers (iCloud and/or phone)—configured via env or local secure config, not hard-coded in code.
- Agent display name / @mention token.
- Console credentials and bind address.

### 6.6 Implementation stack (suggested, not mandatory)

- **Runtime:** Python or Node.js (strong libraries for SQLite, HTTP, Anthropic SDK).
- **Console:** lightweight web UI (e.g. React/Vite or server-rendered) served by the same process or a sidecar.
- **Process supervision:** `launchd` plist on **each** host that runs a long-lived process (bridge on Agent Mac, engine on Engine Mac).

---

## 7. Likely monthly cost

### 7.1 Recurring cloud fees for *this* design

If everything runs on **your own hardware** and the **console is local** to the engine host, the **only recurring variable cost** in scope is typically **Anthropic API usage**. There is **no mandatory** AWS/GCP monthly fee in the baseline architecture.

Fixed items you might still pay:

- **Electricity** for **one or two** Macs (Agent Mac + Engine Mac in split mode).
- **Apple** services if you add paid iCloud storage or phone plans for the agent (often $0 beyond what you already use).

### 7.2 Claude API (variable)

Official **list** prices (USD per million tokens) should be taken from Anthropic’s page; as of the pricing table in [Anthropic Claude pricing](https://docs.anthropic.com/en/about-claude/pricing), examples include:

| Model (examples) | Input (base) | Output (base) |
|-------------------|--------------|---------------|
| Claude Sonnet 4.6 | $3 / MTok | $15 / MTok |
| Claude Haiku 4.5 | $1 / MTok | $5 / MTok |

*MTok = million tokens. Prices change—reconcile against the live doc before budgeting.*

**Rough order-of-magnitude** (purely illustrative; your threads and verbosity dominate):

Let:

- **R** = agent **reply-generating** API calls per month (not every stored message).
- For each reply, approximate **input tokens** \(I\) (system + context + user) and **output tokens** \(O\).

**Cost per reply (single model, no cache):**

\[
\text{USD} \approx I \times P_{\text{in}} + O \times P_{\text{out}}
\]

with \(P\) in **dollars per token** (e.g. Sonnet 4.6: \(P_{\text{in}} = 3/10^{6}\), \(P_{\text{out}} = 15/10^{6}\)).

**Example A — light personal use (Sonnet 4.6):**

- **R = 60** replies/month, **I ≈ 3,000**, **O ≈ 400** per reply.  
- Input cost ≈ \(60 \times 3000 \times 3/10^{6} \approx \$0.54\)  
- Output cost ≈ \(60 \times 400 \times 15/10^{6} \approx \$0.36\)  
- **Total ≈ $0.90/month** (plus negligible summarization if Haiku is used cheaply).

**Example B — active groups (Sonnet 4.6):**

- **R = 1,500** replies/month, **I ≈ 6,000**, **O ≈ 800**.  
- Input ≈ \(1500 \times 6000 \times 3/10^{6} \approx \$27\)  
- Output ≈ \(1500 \times 800 \times 15/10^{6} \approx \$18\)  
- **Total ≈ $45/month**.

**Example C — cost-optimized routing:**

- Use **Haiku 4.5** for most replies with smaller **I, O**, or use **Haiku** for “triage/summarize” + **Sonnet** only when needed; **prompt caching** on stable prefixes further lowers input cost. Many personal deployments can aim for **single-digit to low tens of USD/month** if traffic is moderate and context is bounded.

### 7.3 How to make the estimate concrete

1. Pick **model(s)** and read **current** $/MTok from [Anthropic pricing](https://docs.anthropic.com/en/about-claude/pricing).  
2. Prototype **one** typical reply and read **actual** `usage` from the API.  
3. Multiply by expected **R** per month; add **~10–30%** headroom for retries, errors, and summarization jobs.

The **admin console** (FR-017) should display **rolling spend** using the same rate table so estimates and reality stay aligned.

---

## 8. Phased delivery (suggested)

1. **M1:** Thin **bridge** on Agent Mac (read-only + forward events) + **engine** ingest + store + console read-only over **private network**; then add bridge **send**.  
2. **M2:** Policy engine + admin approval flows + group @mention replies.  
3. **M3:** 1:1 behavior + participant naming + corrections.  
4. **M4:** Gated tool executor + spend dashboard + hardening (rate limits, allowlists, bridge auth review).

---

## 9. Open design decisions

- **Exact** @mention string and disambiguation in large groups.  
- **Attachment** handling (ignore vs. describe via vision-capable model—adds cost).  
- Whether **1:1 non-admin** threads send the optional single status line or stay silent (FR-007).  
- **Retention**: how long to keep full message text vs. summary-only for old threads (privacy vs. FR-002).

This document should be updated when the bridge **HTTP contract** (paths, schemas, auth) and implementation language are chosen.
