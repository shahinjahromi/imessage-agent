# Non-functional requirements

Document **how** the solution must perform—quality attributes, constraints, and operational expectations (not individual features).

## Purpose

This agent must be **trustworthy in untrusted group settings**: resist **unauthorized use** and **thread manipulation**, keep **monthly operating cost low** by design, protect **admin and participant data**, and remain **operable** via a **local** admin surface. **Latency** should be acceptable for chat (targets to be refined during implementation).

## Categories

### Performance and scalability

- Chat-triggered work (ingest, @mention reply) SHOULD complete within an **interactive** time window; exact p95 targets TBD once infrastructure is chosen.
- Architecture SHOULD avoid unnecessary **duplicate model calls** and SHOULD **batch or summarize** context where it reduces cost without breaking FR-002/FR-003.
- Scale expectations: **moderate** concurrent threads and message volume typical of personal/small-group use unless requirements expand.

### Availability and reliability

- The agent SHOULD **recover gracefully** from restarts (reload persisted context, thread state, approval flags, participant mappings).
- **Message delivery** and **iMessage platform availability** are external dependencies; the solution SHOULD **log failures** and avoid silent drops where possible.

### Security and privacy

- The system SHALL enforce **admin-only** access to the **local console** and to **sensitive configuration** (API keys, identity mappings, full history).
- The system SHALL implement **controls against malicious or unauthorized use**, including: **unauthorized threads** (e.g. agent should not expand scope beyond joined threads without policy), and **unauthorized participant changes** where detectable (e.g. unexpected re-adds or spoofing mitigations limited by platform—document residual risk).
- Stored **message content** and **participant identifiers** SHALL be protected at rest on the admin’s machine per a **threat model** (disk encryption, file permissions, secrets not in logs).
- **API keys** for Claude SHALL never be exposed to group participants; only backend/components under admin control SHALL hold them.

### Usability and accessibility

- The **admin console** SHOULD be **simple and fast** for the stated tasks (thread list, drill-down, spend view, setting for max threads).
- Console UI MAY target **desktop-first** local use; accessibility level TBD.

### Maintainability and operability

- **Cost visibility** (per FR-017) SHOULD be **explainable** (what time range, which API, currency) so the admin can reconcile spikes.
- Logs SHOULD support **auditing** of approvals, denials, and out-of-thread action requests without logging secrets.

### Compliance and legal

- The admin is responsible for **Apple / iMessage terms**, **telecommunications**, and **data protection** applicable to their jurisdiction; the design SHOULD **minimize retained data** where consistent with functional needs.
- **Anthropic usage policies** and **API terms** SHALL be adhered to for Claude integration.

### Cost and efficiency

- The architecture SHALL be designed to **minimize monthly recurring cost** (efficient prompting, context window discipline, caching/summarization where appropriate, model tier selection, avoiding redundant calls).
- **Spend** SHOULD remain **predictable**; optional **hard/soft budgets** or alerts MAY be added later.

## Requirements

| ID | Category | Requirement | Target / metric | Priority |
|----|----------|-------------|-----------------|----------|
| NFR-001 | Security | Protect against **unauthorized threads** and **abuse of thread membership** per agreed threat model; refuse policy-violating instructions (aligns with FR-013/FR-014). | Documented threats + mitigations | Must |
| NFR-002 | Security | **Console and secrets** hardened: authn for console, least-privilege file access, no key leakage via UI or logs. | Admin-only access | Must |
| NFR-003 | Privacy | **Participant and message data** stored only where needed; access limited to admin-operated components. | No exposure to unrelated parties | Must |
| NFR-004 | Cost | **Monthly operating cost** kept **as low as practicable** while meeting functional accuracy. | Track spend in console; periodic review | Must |
| NFR-005 | Cost / performance | Reduce **Claude token usage** via **context management** (summarization, truncation policy, avoid duplicate calls). | TBD token/call budgets after baseline | Should |
| NFR-006 | Reliability | **Durable state** for approvals, mappings, and thread context across process restarts. | No silent loss of approval gates | Must |
| NFR-007 | Operability | **Observable** failures for iMessage bridge and API errors with actionable logs for the admin. | Key errors visible in logs/console | Should |
