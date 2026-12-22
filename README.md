# Dellivery NDR Rescue

[![checks](https://github.com/SahilSawal99/dellivery-ndr-rescue/actions/workflows/checks.yml/badge.svg)](https://github.com/SahilSawal99/dellivery-ndr-rescue/actions/workflows/checks.yml)

An agent that chats with customers whose delivery failed, fixes the problem in English, Hinglish, Hindi or Tamil, and writes the result to the Dellivery TMS without ever double-booking.

**Live:** https://dellivery-ndr-rescue-ilg3.onrender.com (console password: `ndr-desk-demo`)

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

Open http://localhost:8000/console. **Try as a customer** creates a failed delivery in the sandbox and gives you the customer's chat link.

Settings are listed in [.env.example](.env.example).

## Test logins

| Page | Login |
|---|---|
| Ops console, `/console` | Password `ndr-desk-demo` (no username) |
| Customer chat, `/chat/{id}` | None. Create a link with **Try as a customer** in the console |

This password is public on purpose, so that anyone can review the project. It opens a demo that holds only made-up sandbox customers.

## Test it

```bash
pytest                                                       # unit tests, no network
python -m evals.run_samples path/to/sample_conversations.jsonl           # the 300 samples
python -m evals.run_samples path/to/sample_conversations.jsonl --faults  # with the TMS failing
python -m evals.unclear                                      # 120 unclear messages: the rules alone, and with the AI if there is a key
python -m evals.cost path/to/sample_conversations.jsonl      # cost per rescued shipment
python -m evals.load_test 100 3                               # 100 customers at once, the TMS taking 3 seconds
python -m evals.live_check http://localhost:8000             # a running server and the real sandbox
```

| Check | Result (22 and 23 Dec 2026) |
|---|---|
| Unit tests, on SQLite and on PostgreSQL | 864 passed |
| 300 sample conversations | 300 correct |
| The same, with a third of TMS requests failing | 300 correct, no double booking |
| Real TMS sandbox, 8 conversations on the live site | 8 correct |
| 100 customers booking at once, TMS taking 3 s (pretend TMS, PostgreSQL, a laptop) | Each booked once; replies in 3.4 s, health check in under 0.1 s |
| New wording, on first sight | 73%, 72%, then 80% right in three batches |
| 120 unclear messages, worded to be hard, rules alone | 17 correct: this is what the AI reader is for |
| The same 120 with the AI reader | **Not measured yet**: it needs an OpenRouter key |

Every push runs the tests on both databases, the migrations, the load test, a container start, and scans for secrets and known vulnerabilities ([checks.yml](.github/workflows/checks.yml)).

The 300 samples are **not** independent proof: they were read while writing the rules. The honest numbers are in the last rows: messages the rules had never seen. Each miss in the three batches was then fixed and kept in `tests/test_wording.py`; the 120 are kept unfixed, to measure the AI. A miss costs an extra question, because nothing is written without a yes.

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
| M5 | Ops console, human takeover, metrics | Done; dashboard with results by reason, language and brand, light and dark themes, works on desktop, tablet and phone. Every action shows when it is running, slow, failed or done |
| M6 | Safety: masking, no promises, STOP | Done. Names, phones and addresses are hidden in logs and from the AI, and a message that may hold an address is never sent to it |
| | AI reader for messages the rules cannot understand | Built and tested without a real model. Off on the live site until a key is set; `/ready` says which |
| | Polling the NDR feed, customer web chat | Done |
| G1 | Scoring on the 300 samples, cost per rescued shipment | Done. Rs 1.23 per rescue on the samples, Rs 5.01 with desk time. [How it changes with the reply rate](docs/cost.md) |
| G2 | Settings per brand: tone, languages, what the agent may do | Done; the **Brands** page in the console. To see it, edit Wakefit (the sandbox's test brand), then use **Try as a customer** |
| Bonus | Pincode serviceability check, Hindi and Tamil script | Done |
| Bonus | Voice call to customers who do not reply | Not built: it needs a paid telephony account. After one unanswered reminder the desk gets the case, and can call |
| | Deployment | Live on Render, with the database on Neon. [Steps](docs/deployment.md), [running it](docs/operations.md) |

## Where AI is used, and where it is not

- **Used to build it.** Claude Code wrote the code, the tests and these documents. The log below says what, day by day.
- **How that work was checked.** By running it: the tests, the 300 samples with and without failures, the real sandbox, and a browser on the live site. A second AI agent reviewed the confirm step and found a serious bug: "yes, thu evening" booked the old day.
- **Rules read every message first** (`app/understand.py`). What we need from a message is small: a day, a time, an address, a yes or a no. Rules answer at once, cost nothing, send nothing to anyone, and give the same answer every time.
- **An AI model reads only what the rules cannot** (`app/reader.py`: Claude Haiku 5.5, through OpenRouter). It picks one meaning from a fixed list, such as "wants it delivered, Tuesday, evening". Our code then asks the customer to confirm.
- **Why then, and not always.** Claude Code wrote 40 unclear messages to decide this. In 24 of the rules' 27 mistakes they had understood nothing at all, and they know when that happens. In the 300 samples, 481 of 499 customer messages never need the AI.
- **Not used to write replies, to say yes, or to stop messages.** Replies are fixed sentences, so none can promise a refund. A reading never counts as a yes or as STOP, so it cannot change anything in the TMS. A test tries every answer the model can give at every stage of a conversation.
- **It may fail.** After about 5 seconds the rules carry on alone. [How it is limited, and what it sees](ARCHITECTURE.md#the-ai-that-reads-unclear-messages).

## AI usage log

| Date | Tool | Used for |
|---|---|---|
| 22 Dec 2026 | Claude Code (Claude Opus) | Studied the brief, data and sandbox. Wrote the TMS client, language rules, agent, service, tests, scoring scripts and these documents |
| 22 Dec 2026 | Claude Code (Claude Opus) | Ops console, customer chat page, polling, and testing them in a browser |
| 22 Dec 2026 | Claude Code (Claude Opus) | Checked the submission rules, tested on PostgreSQL, container and deployment steps |
| 22 Dec 2026 | Claude Code (Claude Opus) | Redesigned the console and the customer page, added tap-to-answer buttons and Hindi and Tamil page texts, and tested them in a browser |
| 22 Dec 2026 | Claude Code (Claude Opus) | Cost per rescued shipment: looked up the prices, wrote the calculation, the monthly projection and `docs/cost.md` |
| 22 Dec 2026 | Claude Code (Claude Opus) | Production hardening: automatic checks, migrations, rate limits, logs, personal logins, deletion of old data, load test |
| 22 Dec 2026 | Claude Code (Claude Opus) | Tested the live site; 267 new customer messages and the rule fixes they led to |
| 23 Dec 2026 | Claude Code (Claude Opus) | Dashboard, sidebar, and light and dark themes for the console and the customer page, styled after my earlier project LogisticsOps-AI |
| 23 Dec 2026 | Claude Code (Claude Opus) | Settings per brand: the Brands page, the formal tone in four languages, and the tests |
| 23 Dec 2026 | Claude Code (Claude Opus) | A second agent reviewed the confirm step and found that "yes, thu evening" booked the old day. Now the agent asks again when a yes is not clear, and "don't cancel" or "yes, I want it" no longer confirms a return |
| 23 Dec 2026 | Claude Code (Claude Opus) | Tested every screen with a slow, failing and disconnected server, and fixed what it showed: double sends, a lost customer message, a late answer replacing a newer list, and the chosen delivery slot jumping back |
| 23 Dec 2026 | Claude Code (Claude Opus) | The AI reader, its tests, and the 160 unclear messages behind the numbers above. Writing them also showed gaps in the rules, now fixed: "reschedule" and "when will it come?" were not understood, "leave me alone" then "ok" would have opted someone out, and "कहाँ" (where) was read as "हाँ" (yes) |
