# Dellivery NDR Rescue

An agent that chats with customers whose delivery failed, fixes the problem in English, Hinglish, Hindi or Tamil, and writes the result to the Dellivery TMS without ever double-booking.

Built for India AI Open, Round 2 (Forward Deployed Engineer).
Read [docs/discovery.md](docs/discovery.md) for the problem and [ARCHITECTURE.md](ARCHITECTURE.md) for the design.

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env      # then fill in TMS_API_KEY and APP_SECRET
set -a; source .env; set +a
uvicorn app.main:app --port 8000
```

Open http://localhost:8000/console. **Try it as a customer** creates a failed delivery in the sandbox and gives you the customer's chat link.

Settings are listed in [.env.example](.env.example).

## Test logins

| Page | Login |
|---|---|
| Ops console, `/console` | Password `ndr-desk-demo` (no username) |
| Customer chat, `/chat/{id}` | None. Create a link with **Try it as a customer** in the console |

This password is public on purpose, so that anyone can review the project. It opens a demo that holds only made-up sandbox customers.

## Test it

```bash
pytest                                                       # unit tests, no network
python -m evals.run_samples path/to/sample_conversations.jsonl           # the 300 samples
python -m evals.run_samples path/to/sample_conversations.jsonl --faults  # with the TMS failing
python -m evals.live_check http://localhost:8000             # a running server and the real sandbox
```

| Check | Result (22 Dec 2026) |
|---|---|
| Unit tests, on SQLite and on PostgreSQL | 173 passed |
| 300 sample conversations | 300 correct |
| The same, with a third of TMS requests failing | 300 correct, no double booking |
| Real TMS sandbox, 8 conversations | 8 correct |

The 300 samples are **not** independent proof: they were read while writing the rules. `tests/test_understand.py` and `tests/test_conversations.py` hold messages written separately.

## Test hooks

Only when `EVAL_HOOKS_ENABLED=true`:

- `POST /api/eval/conversations` with `{"awb", "tms_api_key"}`
- `POST /api/eval/conversations/{id}/messages` with `{"text"}`

## Feature status

| | Feature | Status |
|---|---|---|
| M1 | Discovery note | Done |
| M2 | TMS client: retries, rate limit, pagination, idempotent writes | Done |
| M3 | Conversation agent, four languages, one reminder | Done |
| M4 | Write-back and timeline | Done; timeline shown in the console |
| M5 | Ops console, human takeover, metrics | Done |
| M6 | Safety: masking, no promises, STOP | Done. No AI provider is used, so no prompts exist yet |
| | Polling the NDR feed, customer web chat | Done |
| G1 | Scoring on the 300 samples | Done; cost per rescue not started |
| G2 | Settings per brand | Not started |
| Bonus | Pincode serviceability check, Hindi and Tamil script | Done |
| | Deployment | Container tested on PostgreSQL; [steps](docs/deployment.md). Not live yet |

## AI usage log

| Date | Tool | Used for |
|---|---|---|
| 22 Dec 2026 | Claude Code (Claude Opus) | Studied the brief, data and sandbox. Wrote the TMS client, language rules, agent, service, tests, scoring scripts and these documents |
| 22 Dec 2026 | Claude Code (Claude Opus) | Ops console, customer chat page, polling, and testing them in a browser |
| 22 Dec 2026 | Claude Code (Claude Opus) | Checked the submission rules, tested on PostgreSQL, container and deployment steps |
