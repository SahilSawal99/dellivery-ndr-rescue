# Dellivery NDR Rescue

An agent that chats with customers whose delivery failed, fixes the problem in English, Hinglish, Hindi or Tamil, and writes the result to the Dellivery TMS without ever double-booking.

Built for India AI Open, Round 2 (Forward Deployed Engineer).
Read [docs/discovery.md](docs/discovery.md) for the problem and [ARCHITECTURE.md](ARCHITECTURE.md) for the design.

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
EVAL_HOOKS_ENABLED=true uvicorn app.main:app --port 8000
```

Settings are listed in [.env.example](.env.example).

## Test it

```bash
pytest                                                       # unit tests, no network
python -m evals.run_samples path/to/sample_conversations.jsonl           # the 300 samples
python -m evals.run_samples path/to/sample_conversations.jsonl --faults  # with the TMS failing
python -m evals.live_check http://localhost:8000             # a running server and the real sandbox
```

| Check | Result (22 Dec 2026) |
|---|---|
| Unit tests | 151 passed |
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
| M4 | Write-back and timeline | Write-back done; timeline is stored but has no screen yet |
| M5 | Ops console, human takeover, metrics | Not started |
| M6 | Safety: masking, no promises, STOP | Done. No AI provider is used, so no prompts exist yet |
| | Polling the NDR feed, customer web chat | Not started |
| G1 | Scoring on the 300 samples | Done; cost per rescue not started |
| G2 | Settings per brand | Not started |
| Bonus | Pincode serviceability check, Hindi and Tamil script | Done |
| | Deployment | Not started |

## AI usage log

| Date | Tool | Used for |
|---|---|---|
| 22 Dec 2026 | Claude Code (Claude Opus) | Studied the brief, data and sandbox. Wrote the TMS client, language rules, agent, service, tests, scoring scripts and these documents |
