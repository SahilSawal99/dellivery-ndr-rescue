# Dellivery NDR Rescue

[![checks](https://github.com/SahilSawal99/dellivery-ndr-rescue/actions/workflows/checks.yml/badge.svg)](https://github.com/SahilSawal99/dellivery-ndr-rescue/actions/workflows/checks.yml)

A delivery fails. This agent writes to the customer in English, Hinglish, Hindi or Tamil, finds out what they want, reads it back, and after their yes changes the parcel in the Dellivery TMS. One wish is one booking, even when the TMS loses its answer. What the agent cannot solve goes to a person at the desk.

**Try it:** https://dellivery-ndr-rescue-ilg3.onrender.com. On the front page you can answer the agent without signing in. The console's password is `ndr-desk-demo`.

A solo entry for India AI Open, Round 2 (Forward Deployed Engineer). Start with [the problem](docs/discovery.md) and [the design](ARCHITECTURE.md).

**Ready for real customers? Not yet.** WhatsApp, the production TMS and a real delivery were never tried. [What is proven, what is blocked, and by whom](docs/pilot-readiness.md).

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env      # then fill in TMS_API_KEY and APP_SECRET
set -a; source .env; set +a
uvicorn app.main:app --port 8000
```

Open http://localhost:8000 for the front page, or http://localhost:8000/console for the desk. There, **Try as a customer** makes a failed delivery in the sandbox and gives you the customer's chat link. Every setting is explained in [.env.example](.env.example).

The console has three views. **Sample** is two weeks of made-up customers, so that you see a desk at work. **Pilot** is the sandbox's own customers; they are not real people, so nobody there answers. **Tests** is what you and the automated tests do.

## Test logins

| Page | Login |
|---|---|
| Front page, `/` | None. The real agent answers; nothing is stored, and no parcel is changed |
| Ops console, `/console` | Password `ndr-desk-demo` (no username) |
| Customer chat, `/chat#<key>` | None. Create a link with **Try as a customer**. It works for 7 days |

This password is public on purpose. It opens a demo that holds only made-up customers.

## Test hooks

Only when `EVAL_HOOKS_ENABLED=true`, as on the live site:

- `POST /api/eval/conversations` with `{"awb", "tms_api_key"}`
- `POST /api/eval/conversations/{id}/messages` with `{"text"}`

## Does it work?

| | Result, 26 December 2026 |
|---|---|
| Tests, on SQLite, PostgreSQL and in a real browser | About 1,000, which check 10,500 cases, most of them single messages. All passed. Every push runs them |
| The brief's 300 sample conversations | 300 right, also with a third of the TMS's answers failing |
| **New conversations at first sight** | **69, 59 and 74 of 80** from testers who had not seen the code. In our own reviews **70 of 82**, then **160 of 187** and **147 of 160**. On 26 December, from agents playing difficult customers, **69 of 90** |
| **320 single messages at first sight**, in four sets | **89.8%, 80.0%, 40.6%, 85.0%** right. After the fixes: 94.7% |
| Changes in the TMS without the customer's yes | None, in all of these |
| The real TMS sandbox | Behaves as we assume in 17 of 17 checks; 8 of 8 conversations right on the live site |
| Three servers, lost answers, one server killed while booking | Every parcel booked exactly once |

**Expect about three in four real conversations to end right without help.** AI agents wrote every test message, and real customers will be harder. [Every check, its command and its result](docs/testing.md).

```bash
pytest                                                                   # no network needed
python -m evals.run_samples path/to/sample_conversations.jsonl --faults  # the samples, with the TMS failing
python -m evals.pilot                                                    # one parcel from failed to delivered, and 11 things that go wrong
python -m evals.live_check http://localhost:8000                         # a running server and the real sandbox
```

## Feature status

| | Feature | Status |
|---|---|---|
| M1 | Discovery note | Done |
| M2 | TMS client: retries, rate limit, pages, one key for each wish | Done |
| M3 | Conversation in four languages, one reminder | Done |
| M4 | Write-back and timeline; lost answers are cleared up | Done |
| M5 | Ops console: queue, takeover, charts, roles, audit log | Done |
| M6 | Safety: STOP, no promises, masking, encrypted TMS keys | Done |
| G1 | Scoring on the samples, cost per rescued shipment | Done: Rs 1.23, or [Rs 5.01 with desk time](docs/cost.md) |
| G2 | Settings and business rules for each brand | Done: the **Brands** page |
| Bonus | Pincode check, Hindi and Tamil script | Done |
| Bonus | Voice call to customers who do not reply | Not built: it needs a paid telephony account |
| | Our own small reader, for messages the rules cannot understand | Done, and **on** |
| | An AI model for the same messages | Built, and **off**: the account has no credit |
| | New failures by polling and webhooks, what became of each parcel | Done. The words for "delivered" are our guess: the sandbox never shows one |
| | WhatsApp | Built from Meta's documentation. **Never tried for real** |
| | A mode for production, consent, stop button, alerts, backups | Built. **No production server has run yet** |
| | Results by courier | **Blocked**: the TMS does not name the courier |

[Each feature in detail](docs/features.md).

## What is missing before real customers

- **WhatsApp.** It needs Dellivery's verified account. Until then customers get a web link, which many will not open from a stranger.
- **A proven delivery.** The sandbox never reports one, so the console counts bookings and calls them bookings.
- **Room for a rush.** The TMS allows 30 requests a minute for each key, which is about eight conversations. Above that, customers wait their turn, and after a minute they hear "not confirmed yet" until it is done.
- **Paid hosting.** Today it is one small free server without a nightly backup. If it stops, the only notice is an email, which can be hours late.
- **A test by outsiders.** Only Claude has attacked it ([the brief for a firm](docs/penetration-test.md)), no fluent speaker has read the Hindi and Tamil, and no real customer has written to it.

## Where AI is used, and why there

1. **Rules read every message first** ([understand.py](app/understand.py), with [a file for each subject](ARCHITECTURE.md#where-to-find-what), such as [when.py](app/when.py) for days and times). A day, a time, an address, a yes or a no: rules answer at once, for free, and the same way every time. They also know when they do not understand.
2. **Then the brand's own answers** ([knowledge.py](app/knowledge.py)), for questions the brand has answered on the Brands page.
3. **Then a reader.** Our own small model ([own_reader.py](app/own_reader.py)), trained for this project, runs inside the server and is what the live site uses. With a key that has credit, Claude Haiku 5.5 is asked first ([reader.py](app/reader.py)). It sees no name, phone or address. A reader picks a meaning from a fixed list and says how sure it is.
4. **No AI writes a reply, says yes, or stops messages.** Replies are fixed sentences, so none can promise a refund. A reading never counts as a yes, so it cannot change anything in the TMS. A test tries every answer a reader can give at every stage.

**AI also built it.** Claude Code wrote the code, the tests and these documents. That work was checked by running it, and by other AI agents that had not written it. The worst they found: "yes, thu evening" booked the old day, and a crash at the wrong moment booked twice. Both were fixed with a test.

## AI usage log

The tool is always Claude Code (Claude Opus). [The long version](docs/ai-usage-log.md) also says what each check found.

| Date | Used for |
|---|---|
| 22 Dec 2026 | Studying the brief, the data and the sandbox. TMS client, language rules, agent, tests, documents |
| 22 Dec 2026 | Console, customer chat, polling, deployment, cost per rescue |
| 22 Dec 2026 | Automatic checks, migrations, limits, logs, logins, load test. 267 new messages, and the rule fixes they led to |
| 23 Dec 2026 | Dashboard and themes, settings and business rules for each brand |
| 23 Dec 2026 | Separate agents reviewed code, security and scoring, and wrote 160 conversations; what they found was fixed |
| 23 Dec 2026 | The AI reader, then our own small reader. Eight agents wrote its examples; others, kept apart, wrote its tests |
| 23 Dec 2026 | Several servers at once, encrypted keys, webhooks, outcomes, roles, audit log, restore drill |
| 24 Dec 2026 | More training, a blind test, WhatsApp against a pretend one, alerts, production mode, the pilot run |
| 24 Dec 2026 | Front page with a 3D scene ([three.js](https://threejs.org), not our work, [MIT licence](app/static/three-license.txt)), colours, charts, case summaries |
| 24 Dec 2026 | Two audits ([24 findings](docs/audit.md), then what works only with a pretend service) and their fixes |
| 24 Dec 2026 | A review with 82 new conversations: polite questions, days and hours that do not suit, parcels already received, shorter waits at the TMS's limit, and this shorter README |
| 25 Dec 2026 | Three more rounds of new conversations, 471 in all, and lists of new messages: addresses in pieces, corrections, wings and floors, "leave it with the guard", waiting and complaints, opt-outs, "Hindi please". A pattern that one long message could keep busy for minutes. This page and its figures |
| 26 Dec 2026 | Seven agents tried to break the version online, one for each part. [What they found](docs/testing.md#what-the-agents-of-26-december-found) was fixed: questions about returns, STOP in other words, another address, bookings undone in the TMS, the desk on a laptop, the front page on a phone |

## All documents

[Problem](docs/discovery.md) · [Design](ARCHITECTURE.md) · [Checks](docs/testing.md) · [Features](docs/features.md) · [Readiness](docs/pilot-readiness.md) · [API](docs/api.md) · [Figures](docs/metrics.md) · [Running it](docs/operations.md) · [Deployment](docs/deployment.md) · [Security and privacy](docs/security-and-privacy.md) · [WhatsApp](docs/whatsapp.md) · [Cost](docs/cost.md) · [AI evaluation](docs/ai-evaluation.md) · [OpenAI's agent guide, compared](docs/ai-agent-standards.md) · [Real or pretend](docs/integration-tests.md) · [Audits](docs/audit.md)
