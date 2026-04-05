# iMessage-Agent

Split **iMessage bridge** (Agent Mac, agent Apple ID) + **engine** (your dev Mac: Claude, policy, SQLite, admin console). Requirements and architecture live under `docs/`.

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install --upgrade pip && pip install -e .
cp .env.example .env   # on each machine; edit secrets — never commit .env
```

- **Agent Mac:** `imessage-bridge`
- **Engine Mac:** `imessage-engine` → open `http://127.0.0.1:8080/console` (Basic auth: user `admin`, password from `CONSOLE_PASSWORD`)

Full setup, config tables, gaps vs requirements, and **what credentials to provide** are in **[docs/implementation.md](./docs/implementation.md)**.

## Documentation

| Doc | Purpose |
|-----|---------|
| [docs/implementation.md](./docs/implementation.md) | Runbook, `.env` reference, milestones |
| [docs/architecture.md](./docs/architecture.md) | System design, split Mac topology |
| [docs/functional-requirements.md](./docs/functional-requirements.md) | Functional requirements |
| [docs/non-functional-requirements.md](./docs/non-functional-requirements.md) | Non-functional requirements |

## License

Unspecified — add a `LICENSE` file if you open-source this.
