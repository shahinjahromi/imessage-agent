# Functional requirements

Document what the solution must **do**—behaviors, features, user-facing capabilities, and integrations.

## Purpose

An **iMessage agent** that joins **group chats and 1:1 (direct) conversations** using an **iCloud identity (email address for the initial version)**, maintains **conversation context**, responds when addressed (**@mention** in groups; see FR-003 for 1:1), and enforces **admin-centric approval rules** for participation and for actions that go beyond the current thread. The agent uses **Anthropic Claude APIs** for model inference.

## Actors and scope

- **Primary users / systems:** The **admin** (you), identified by **any configured admin identifier**—**iCloud ID (email)** and/or **phone number**. **Either** identifier alone is sufficient; the system does **not** require both to be present in configuration or in the thread. **Participants** in **group or 1:1** iMessage threads; the **agent** as a participant.
- **In scope:** **Group and 1:1** iMessage listening, context retention, reply triggers (@mention in groups; conversational messages in 1:1 per FR-003), admin approval workflows, participant/name learning, local admin console for history and spend visibility, Claude-backed responses.
- **Out of scope (unless later specified):** Non-iMessage channels; features not described here (e.g. calendar, email, or arbitrary tool execution without the approval rules below).

### Admin identity configuration (this deployment)

| Kind | Value |
|------|--------|
| iCloud ID (email) | shahin.jahromi@gmail.com |
| Phone number | 213.948.0030 |

Implementations SHOULD **normalize phone numbers** for comparison (e.g. digits, country code) so variants like `+1 213 948 0030` match. **Admin-in-conversation** (FR-005) is satisfied if **any** configured identifier matches a participant on the thread.

## Requirements

| ID | Requirement | Priority | Notes |
|----|-------------|----------|-------|
| FR-001 | The agent SHALL be addable to **iMessage group chats and 1:1 (direct) conversations** as a participant using an **iCloud ID** (email) for the initial implementation. | Must | |
| FR-002 | The agent SHALL **listen to all messages** in a joined **thread** (group or 1:1) and **persist context** sufficient to support informed replies per FR-003. | Must | Define retention/pruning separately if needed. |
| FR-003 | In **group** threads, the agent SHALL treat an **@mention** naming the agent as the **trigger** to generate a reply using the **prompt text** (with or adjacent to the mention) **plus** saved context. In **1:1** threads with the agent, the agent SHALL treat **ordinary incoming messages** as prompts (no @mention required) **plus** saved context, unless the implementation offers a configurable override. | Must | Exact @mention syntax for groups to be defined (e.g. `@AgentName`). |
| FR-004 | The agent SHALL treat the **admin** as whoever matches **configured admin identifiers** (iCloud email and/or phone). **One** configured identifier is enough; both need not be set or matched. | Must | See **Admin identity configuration**. |
| FR-005 | When first added to a thread, the agent SHALL **determine whether the admin is a participant** in that **conversation** by checking whether **any** configured admin identifier appears in the thread’s participant set (per FR-004). | Must | For 1:1, the participant set is the counterparty and the agent; admin presence means the counterparty is the admin. |
| FR-006 | If the admin **is** a participant in the conversation, the agent SHALL **listen and respond** per FR-002/FR-003 **without** requiring a separate approval step for normal in-thread behavior. | Must | |
| FR-007 | If the admin **is not** a participant, the agent SHALL **not send any substantive responses** in that thread until approval is received. For **group** threads, it SHALL **post to the group** that it is **seeking approval from the admin**. For **1:1** threads, it **MAY** send **one** brief status to the counterparty that responses are pending admin approval, or remain silent except toward the admin per FR-008. | Must | “Substantive” excludes mandatory status / seeking-approval messaging as allowed here. |
| FR-008 | In the admin-not-in-conversation case, the agent SHALL **message the admin directly** with **which conversation** was opened (group or 1:1) and a **list of participants**, then **wait for explicit approval** from the admin **in text** before it may reply substantively in that thread. | Must | For 1:1, the participant list is the single non-admin counterparty. |
| FR-009 | Until admin approval is granted in FR-008, the agent SHALL **not reply substantively in that thread** (beyond what FR-007 explicitly allows). | Must | |
| FR-010 | The agent SHALL **maintain a participant model** per thread (identifiers such as phone / iCloud where available) and SHALL **infer display names** from conversation over time. | Should | |
| FR-011 | When corrected (e.g. “you got X’s name wrong”), the agent SHALL **update its address book / name mapping** for the relevant **iCloud IDs and/or phone numbers** and use the corrected names thereafter. | Must | |
| FR-012 | For any request that would cause **actions outside the current iMessage thread** (group or 1:1) (e.g. external APIs, side effects beyond posting in-thread), the agent SHALL **ask the admin for approval first** and SHALL **execute only if the admin approves**. | Must | Define “outside the thread” concretely in design. |
| FR-013 | The agent SHALL **refuse** any instruction that asks it to **bypass or disable** admin approval or safety checks, **at all times**. | Must | |
| FR-014 | The agent SHALL implement **protections against malicious or unauthorized use**, including **unauthorized threads** or **unauthorized additions** to a thread, per the security NFRs. | Must | Behavior detailed under NFR/security. |
| FR-015 | The system SHALL provide a **local admin console** with **authentication** so only the admin can access it. | Must | |
| FR-016 | The console SHALL show **recent threads** the agent has participated in, including **participants** and **messages**, for a **configurable maximum count** of threads, **defaulting to 20**. | Must | The limit SHALL be changeable from the console UI. |
| FR-017 | The console SHALL display **aggregated API usage cost** (or spend) attributable to **Claude (Anthropic) API** usage for the agent backend. | Must | Granularity (per day/month, per thread) can be phased. |
| FR-018 | The agent’s language model calls for generation/analysis SHALL use **Anthropic Claude APIs**. | Must | Model choice/version may be configurable. |

## User flows / scenarios

1. **Admin in conversation — happy path (group):** Agent is added; detects admin in participant list; stores context; user @mentions agent; agent replies using prompt + context without extra approval.
2. **Admin in conversation — happy path (1:1):** Agent is in a direct thread with the admin; stores context; admin sends normal messages; agent replies without @mention and without extra approval.
3. **Admin not in conversation — gated path (group):** Agent is added; detects admin absent; posts seeking approval to the group; DMs admin with thread identity + participants; **no substantive group replies** until admin sends text approval; after approval, normal @mention behavior.
4. **Admin not in conversation — gated path (1:1):** Agent is in a direct thread with a non-admin; **no substantive replies** to that person until admin approves; agent DMs admin with counterparty identity; optionally one brief pending-approval status to the 1:1 thread per FR-007.
5. **Name correction:** Participant or admin corrects a mapped name; agent updates mappings for the correct identifiers and uses them in future replies.
6. **External / cross-thread action:** User asks for something that implies acting outside the thread; agent requests admin approval; proceeds only on explicit approval; refuses “bypass approval” requests.
7. **Admin review:** Admin opens local console, sets “max threads” (e.g. 20), reviews threads/participants/messages and current Claude API spend.

## Acceptance criteria

- Adding the agent to a **group or 1:1** thread results in **context capture** for subsequent messages and **replies when policy allows** (@mention in groups; normal messages in 1:1 per FR-003).
- **Admin presence** in the conversation is evaluated on join (match **any** configured iCloud ID or phone) and drives **approval vs. immediate** participation rules as specified.
- When the admin is not in the conversation, **no substantive thread replies** occur before **text approval** from the admin; **admin receives** a DM with participant list (single counterparty for 1:1).
- **Name corrections** persist and affect future references.
- **Out-of-thread** actions do not run without **admin approval**; **bypass-approval** prompts are declined.
- **Console** requires admin login, shows up to **N** threads (default 20, **N editable** in UI), and shows **Claude API spend** (or documented placeholder until billing integration exists).
