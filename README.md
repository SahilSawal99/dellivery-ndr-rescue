# Dellivery NDR Rescue

[![checks](https://github.com/SahilSawal99/dellivery-ndr-rescue/actions/workflows/checks.yml/badge.svg)](https://github.com/SahilSawal99/dellivery-ndr-rescue/actions/workflows/checks.yml)

An agent that chats with customers whose delivery failed, fixes the problem in English, Hinglish, Hindi or Tamil, and writes the result to the Dellivery TMS without ever double-booking.

**Live:** https://dellivery-ndr-rescue-ilg3.onrender.com. The front page tells the story in 3D, and you can answer the agent there without signing in. The console's password is `ndr-desk-demo`.

Built for India AI Open, Round 2 (Forward Deployed Engineer).
Read [docs/discovery.md](docs/discovery.md) for the problem, [ARCHITECTURE.md](ARCHITECTURE.md) for the design, [docs/api.md](docs/api.md) for the addresses, [docs/metrics.md](docs/metrics.md) for what each figure means, and [docs/ai-agent-standards.md](docs/ai-agent-standards.md) for how it compares with OpenAI's guide to building agents.

**Is it ready for real customers? Not yet: blocked, external dependencies required.** WhatsApp, the production TMS and a real delivery were never tried. [docs/pilot-readiness.md](docs/pilot-readiness.md) says what is proven, what is blocked, and by whom. The evidence: [AI evaluation](docs/ai-evaluation.md), [what was tested against real services](docs/integration-tests.md), [security and privacy](docs/security-and-privacy.md).

## Run it

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env      # then fill in TMS_API_KEY and APP_SECRET
set -a; source .env; set +a
uvicorn app.main:app --port 8000
```

Open http://localhost:8000 for the front page, or http://localhost:8000/console for the desk. In the console, **Try as a customer** creates a failed delivery in the sandbox and gives you the customer's chat link. Those chats are under **Tests**.

The console has three views. **Sample** is two weeks of made-up customers, so that you see a desk at work; it is there only with the demo password. **Pilot** is the sandbox's own customers. They are not real people, so nobody there ever answers. **Tests** is what you and the automated tests do.

Settings are listed in [.env.example](.env.example).

## Test logins

| Page | Login |
|---|---|
| Front page, `/` | None. What you type is answered by the real agent; nothing is stored, and no parcel is changed |
| Ops console, `/console` | Password `ndr-desk-demo` (no username) |
| Customer chat, `/chat#<key>` | None. Create a link with **Try as a customer** in the console. It works for 7 days |

This password is public on purpose, so that anyone can review the project. It opens a demo that holds only made-up sandbox customers.

## Test it

```bash
pytest                                                       # unit and integration tests, no network
pytest browser_tests                                         # in a real browser. First: pip install -r requirements-browser.txt && playwright install chromium
python -m evals.run_samples path/to/sample_conversations.jsonl           # the 300 samples
python -m evals.run_samples path/to/sample_conversations.jsonl --faults  # with the TMS failing
python -m evals.fresh                                        # 240 conversations by independent testers
python -m evals.unclear                                      # 120 unclear messages: the rules alone, with our own reader, with a Claude agent's readings, and with the AI if there is a key
python -m evals.unseen                                       # 400 more, never used to train our own reader, and 400 questions about a brand's rules
python -m evals.cost path/to/sample_conversations.jsonl      # cost per rescued shipment
python -m evals.by_language                                  # each of the four languages by itself; fails below its floor
python -m evals.load_test 100 3                               # 100 customers at once, the TMS taking 3 seconds
python -m evals.live_check http://localhost:8000             # a running server and the real sandbox
python -m evals.pilot                                        # from the failed delivery to the delivered parcel, and 11 things that go wrong
python -m evals.pilot --sandbox                              # the same flow with the real sandbox, as far as the booking
python -m evals.ai_eval                                      # 320 held-out messages, without and with our own reader; --live adds the AI model
python -m evals.tms_contract                                 # does the real sandbox do what our pretend TMS does? Needs TMS_API_KEY
python -m evals.whatsapp_live                                # the real WhatsApp. BLOCKED without credentials

# These two need TEST_DATABASE_URL, an empty throwaway PostgreSQL database:
python -m evals.cluster                                      # three servers, lost answers, one server killed
python -m evals.restore_drill                                # the database is lost and comes back from a backup
```

| Check | Result (22 to 24 Dec 2026) |
|---|---|
| Unit and integration tests, on SQLite and on PostgreSQL | 2,644 passed on SQLite (one more needs PostgreSQL), 2,645 on PostgreSQL |
| The desk and the customer's chat in a real browser (Chromium, pretend TMS) | 54 passed |
| **The pilot run:** failed delivery, WhatsApp, answer, yes, one booking, delivery, dashboard, in four languages (pretend TMS and WhatsApp, the delivery is a fixture) | 4 of 4, and 11 of 11 things that go wrong |
| The same with the **real TMS sandbox**, as far as the booking | 4 of 4 |
| **The real TMS sandbox against what our pretend one assumes** | 17 of 17 |
| **320 held-out messages at first sight**, in four sets; [the whole report](docs/ai-evaluation.md) | **89.8%, 80.0%, 40.6%, 85.0%** right. Nothing written unasked |
| The same 320 after the fixes: rules alone, then with our own reader | 88.1%, then **92.5%** right; wrong action offered 3.4%; nothing written unasked |
| Three servers, 24 customers, every message sent to all three at once, one in eight TMS answers lost, one server killed while booking | Every parcel booked exactly once, every customer greeted once, the TMS's limit kept |
| Database restored from an encrypted backup | Every row the same. A booking and a STOP made after the backup were not forgotten |
| 300 sample conversations | 300 correct |
| The same, with a third of TMS requests failing | 300 correct, no double booking |
| Real TMS sandbox, 8 conversations on the live site | 8 correct |
| A real webhook from the TMS, on the live site | Arrived within 20 seconds of a new failed delivery, and was accepted |
| 100 customers booking at once, TMS taking 3 s (pretend TMS, PostgreSQL, a laptop) | Each booked once; replies in 3.4 s, health check in under 0.1 s. This leaves out the TMS's limit of 30 requests a minute: with it, 40 of the 100 first hear "not confirmed yet", and are booked, once, a little later |
| Single messages with new wording, at first sight | 73%, 72%, then 80% right in three batches |
| **Whole conversations by independent testers, at first sight** | **69 of 80, 59 of 80** in a stricter batch, **then 74 of 80** |
| The same 240 after the fixes, with and without a failing TMS | 239 correct |
| 120 unclear messages, worded to be hard, rules alone | 26 correct: this is what the readers are for |
| The same 120 with our own small reader, **as on the live site** | **84 correct** |
| The same 120, read by a Claude agent in place of the AI model | 103 correct |
| 400 new unclear messages, rules alone, then with our own reader | 147, then **348 correct** |
| **200 of those at first sight:** the reader before, then trained on more examples | **151, then 158.** The other 16 came from fixes made after reading the misses |
| 349 customer questions about ten made-up brand rules | The right rule for 199, a wrong one for 8, none for 142 |
| The testers' first two sets of 80 at first sight | 69 and 59; with our own reader 70 and 61; with that agent 71 and 61 |
| The AI model the app is set to use (Claude Haiku 5.5) | **Not measured yet**: the API answers "402 Payment Required", because the account has no credit |

Each language by itself. The floors in CI stop a change that helps one and hurts another:

| | English | Hinglish | Hindi | Tamil |
|---|---|---|---|---|
| The testers' 240 conversations, after the fixes | 60 of 60 | 60 of 60 | 60 of 60 | 59 of 60 |
| 400 hard messages, meaning understood | 83 of 100 | 91 of 100 | 86 of 100 | 88 of 100 |
| 120 unclear messages, right next step | 17 of 30 | 23 of 30 | 22 of 30 | 22 of 30 |
| Our reader spoke, and was wrong | 4 of 63 | 7 of 80 | 6 of 73 | 1 of 74 |
| TMS changes nobody asked for | 0 | 0 | 0 | 0 |

Every push runs the tests on both databases and in a browser, the pilot run, the languages, the migrations, the load test, three servers at once, the restore, a container start, proof that production refuses the demo's settings, and scans for secrets and known vulnerabilities ([checks.yml](.github/workflows/checks.yml)).

**About our own reader.** It learned from 13,692 made-up messages, and none from these tests. When it spoke, it was wrong 11 times in 219 and 7 times in 71. The honest gain of the last training is small, 151 to 158 of 200: the rest came after we had seen the misses. Claude agents wrote the examples and Claude wrote the tests, so real customers will be harder than this. [How it works](docs/ai-agent-standards.md#our-own-small-reader).

**About the Claude agent.** It got exactly what the app would send, and neither the right answers nor our code. Every message it was sent led to the right next step. The misses never reached it: the rules had understood part of the message, or an address word kept it here. But it is a larger model than the app's, and Claude also wrote the 120 messages and their answers, so the app's model would score lower. In whole conversations a reader adds less, because most of those misses were addresses, which are never sent to it, or an unusual yes, which it may not decide.

The 300 samples are **not** independent proof: they were read while writing the rules. The honest numbers are the ones "at first sight": wording the rules had never seen. **So expect something like three in four real conversations to end right without help, not all of them.** The testers were AI agents that had not seen our code ([evals/fresh.py](evals/fresh.py)). Every miss was then fixed and kept as a test. The 120 and the 400 are kept to measure the readers, and none of their messages is in the training examples. A miss usually costs one more question or a hand-over, because nothing is written without a yes. But 7 of the first 160 did worse: the customer said yes to a summary that was wrong, and it was saved, mostly extra words in the address.

## Test hooks

Only when `EVAL_HOOKS_ENABLED=true`:

- `POST /api/eval/conversations` with `{"awb", "tms_api_key"}`
- `POST /api/eval/conversations/{id}/messages` with `{"text"}`

## Feature status

| | Feature | Status |
|---|---|---|
| M1 | Discovery note | Done |
| M2 | TMS client: retries, rate limit, pagination, idempotent writes | Done. Lost, refused and expired writes are cleared up by asking the TMS what it has |
| M3 | Conversation agent, four languages, one reminder | Done. One reminder after an hour of silence, at any point of the chat; still silent, and the desk gets it |
| M4 | Write-back and timeline | Done; timeline shown in the console |
| M5 | Ops console, human takeover, metrics | Done; the dashboard has charts where a click shows the cases behind it, each in a few sentences with the next step. In the queue, the longest-waiting case is on top, with the reason a person is needed, whose case it is, and how much time is left. A case belongs to one person at a time, with notes, urgency and how it ended. The desk can book, return, correct an address or switch to online payment for the customer. Logins can have a role, and an audit log keeps who did what. A **System** page shows the TMS, the AI, webhooks and waiting writes. Several cases can be given at once, and a customer found by phone number without storing it. Dashboard with what waits now, and results by reason, language, brand, city, pincode and days, light and dark themes, works on desktop, tablet and phone. Every action shows when it is running, slow, failed or done |
| M6 | Safety: masking, no promises, STOP | Done. STOP ends every chat with that phone number. The customer's name, phone and address are hidden from the AI, and a message that may hold an address, a spoken number, someone's name, an illness or orders to a machine is not sent to it. TMS keys are stored encrypted. [What this cannot catch](ARCHITECTURE.md#the-ai-that-reads-unclear-messages) |
| | Our own small reader for messages the rules cannot understand | Done, and **on** on the live site. No key, no cost, and no message leaves the server |
| | AI model for the same messages | Built, and measured with a Claude agent in place of the model. **Off on the live site** until a key with credit is set; `/ready` says which. Our own reader then steps in only when the model gives no answer |
| | Polling the NDR feed, customer web chat | Done. When the TMS has confirmed a booking, a ticket with the day appears above the chat, and only then |
| | Front page with a 3D scene, where a visitor can answer the agent | Done. It is off in production. Without WebGL it shows a picture, and with "reduce motion" nothing moves by itself |
| | WhatsApp: signed webhooks, templates, buttons, delivery states, STOP | Built, and tested against a pretend WhatsApp only. **Off on the live site:** it needs Dellivery's verified business account. [Switching it on](docs/whatsapp.md) |
| | Contacted within 30 minutes, measured from the failed attempt | Done, on the dashboard. The sandbox's old failures from before we started are left out |
| | Alerts to the team's chat | Built: each problem is told once, and once more when it is over. Off until `ALERT_URL` is set |
| | Webhooks from the TMS | Done, beside the polling, because the TMS drops some. It signs nothing today, so nothing in one is believed: we ask the TMS |
| | Customer's chat link | Done: a random key, stored as a hash, for 7 days; the desk can end it |
| | Deleting a customer | Done: after 90 days by itself, or at once by an admin |
| | A change the TMS does not confirm for 24 hours | Done: the desk gets the case, and can try again with the same key |
| | Somebody moves, cancels or returns our booking in the TMS | Done: the customer no longer sees the old day, and the desk gets the case. Tested with a pretend TMS, because the sandbox cannot do it. A parcel returned or delivered meanwhile is never booked |
| | Stopping the agent without a restart; serious incidents, or a broken TMS or WhatsApp, stop it by themselves | Done, under **System**. The public login cannot do it |
| | Consent to WhatsApp: recorded with place and day, taken back, and needed before the first message | Done. The brand has to supply it |
| | A production server contacts nobody until nine points are there | Done; the list is under **System** |
| | The pilot day by day, and yesterday's figures in the team's chat each morning | Done. No chat is connected to the demo |
| | Encrypted, checked backups, and an alert when there is none | The command is done, and restored from on every push. **No machine runs it at night yet** |
| | Signing out ends the session on the server; a one-time code from the phone | Done. In production every admin needs the code |
| | Results by courier | **Blocked**: the TMS does not say which courier had the parcel |
| | A mode for production that refuses unsafe settings | Done: `APP_ENV=production`, with [a blueprint](render.production.yaml). The live demo is `demo`; **no production server has run yet** |
| | What became of each parcel: booked, out for delivery, delivered, failed again, sent back | Done, with who told us and when; apart from the state of the chat. **"Out for delivery" and "delivered" are our guess of the TMS's words:** the sandbox never shows them |
| G1 | Scoring on the 300 samples, cost per rescued shipment | Done. Rs 1.23 per rescue on the samples, Rs 5.01 with desk time. [How it changes with the reply rate](docs/cost.md) |
| G2 | Settings per brand: tone, languages, what the agent may do, and the brand's own business rules | Done; the **Brands** page in the console, where brands are also added and removed. A rule can be tried before it is saved, and the system prompt can be read there. To see it, edit Wakefit (the sandbox's test brand), then use **Try as a customer** |
| Bonus | Pincode serviceability check, Hindi and Tamil script | Done |
| Bonus | Voice call to customers who do not reply | Not built: it needs a paid telephony account. After one unanswered reminder the desk gets the case, and can call |
| | Deployment | Live on Render, with the database on Neon. [Steps](docs/deployment.md), [running it](docs/operations.md) |

## What it is not ready for

It is ready to be tried. Before a small pilot with real customers, the blocked points in [the readiness report](docs/pilot-readiness.md) have to be cleared:

- **Free hosting.** One small server, though more can run beside it. No backups beyond 6 hours until a machine runs the nightly one ([how](docs/operations.md#backups)), and when the whole server stops, only an email says so, up to three hours later.
- **WhatsApp has never been tried for real.** It is built from Meta's documentation and needs their approval first. Until then customers get a web link, which many will not open from a stranger.
- **No proven delivery yet.** The console counts a delivery only when the TMS reports one, and the sandbox never does. A booking is called a booking.
- **No security test by an outsider.** Claude wrote the code, wrote the attacks in the tests, and reviewed both. [The brief for a real one](docs/penetration-test.md) is ready.
- **Never seen from outside:** a webhook that the real TMS signed, and the AI model's own "how sure am I".
- **No real customer has written to it.** Every message in these tests was written by an AI, and no fluent speaker has read the Hindi and Tamil.

## Where AI is used, and where it is not

- **Used to build it.** Claude Code wrote the code, the tests and these documents. The log below says what, day by day.
- **How that work was checked.** By running it: the tests, the 300 samples with and without failures, the real sandbox, and a browser on the live site. Then by other AI agents that had not written it: a code reviewer, a security reviewer, a judge and two testers. Each thing they reported was first reproduced, then fixed with a test. The worst: "yes, thu evening" booked the old day, a crash at the wrong moment booked twice, and "ok, thank you" to the desk confirmed an old question and returned the parcel.
- **Rules read every message first** (`app/understand.py`). What we need from a message is small: a day, a time, an address, a yes or a no. Rules answer at once, cost nothing, send nothing to anyone, and give the same answer every time.
- **What the rules cannot read goes to the brand's business rules** (`app/knowledge.py`). If the customer asks something that the brand has answered on the Brands page, the agent says those words.
- **Then to our own small reader** (`app/own_reader.py`), a small statistical model trained for this project, running inside the server. This is what the live site uses.
- **Our own reader may also question a rule.** "Tomorrow is my cousin's wedding" is no wish for tomorrow. If there are words the rules do not know, and our reader is at least 60% sure of something else, its reading is used. STOP, addresses and complaints are never put in doubt.
- **Each reader says how sure it is.** Our own must be at least 50% sure to speak at all. If the AI model says that it is not sure, its reading is dropped and the agent asks its question again.
- **Or to an AI model, if there is a key** (`app/reader.py`: Claude Haiku 5.5, through OpenRouter). It is asked before our own reader, because it is stronger. Either one picks a meaning from a fixed list, such as "wants it delivered". Our code then asks the customer to confirm.
- **Why then, and not always.** Claude Code wrote 40 unclear messages to decide this. In 24 of the rules' 27 mistakes they had understood nothing at all, and they know when that happens. In the 300 samples, 481 of 499 customer messages never need a reader.
- **Not used to write replies, to say yes, or to stop messages.** Replies are fixed sentences, so none can promise a refund. A reading never counts as a yes or as STOP, so it cannot change anything in the TMS. A test tries every answer a reader can give at every stage of a conversation.
- **The AI model may fail.** After about 5 seconds the app carries on without it. [How it is limited, and what it sees](ARCHITECTURE.md#the-ai-that-reads-unclear-messages).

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
| 23 Dec 2026 | Claude Code (Claude Opus) | Four separate agents reviewed the finished project: code, security, the contest's scoring, and 80 new conversations. Reproduced and fixed what they found; what is left is under [What it is not ready for](#what-it-is-not-ready-for) |
| 23 Dec 2026 | Claude Code (Claude Opus) | A fifth agent wrote 80 more conversations to test the fixed version: 59 right. The worst miss, "no wait, I will pay cash", still switched the order to online payment |
| 23 Dec 2026 | Claude Code (Claude Opus) | A sixth agent stood in for the AI model: it read 126 unclear messages without seeing the answers, and its readings were scored by the app's own code |
| 23 Dec 2026 | Claude Code (Claude Opus) | Business rules per brand, the new system prompt, and our own small reader. Eight agents wrote the 7,749 example messages; others, kept apart from them, wrote the 200 unseen messages, the 400 brand questions and the brand rules used to measure it. The first way of finding a rule, by comparing whole sentences, was right in only 2 to 10% of cases, so it was replaced |
| 23 Dec 2026 | Claude Code (Claude Opus) | Made it safe for several servers: locks, claims and rate limits in the database, encrypted TMS keys, clearing up of lost writes, webhooks, parcel outcomes, desk owners and lateness, roles and an audit log, monitoring, and the restore drill. The made-up customers in **Sample** were written by a script ([evals/make_sample.py](evals/make_sample.py)); the agent's answers to them are its own |
| 24 Dec 2026 | Claude Code (Claude Opus) | Better understanding: agents wrote 5,943 more example messages, others a new blind test of 200 messages and 80 conversations. Hindi and Tamil are now also compared by sound, and our reader may question a rule. WhatsApp, tested against a pretend one; address and payment changes for the desk; the 30-minute figure; alerts. The new tests also showed that together they kept over 100 database connections open, which is fixed |
| 24 Dec 2026 | Claude Code (Claude Opus) | Readiness for a pilot: chat links that end, full deletion, one owner for each case with notes, urgency and results, who said each status and when, limits on retries, a mode for production, the pilot run, 128 held-out messages, and the reports. The checks found four faults, all fixed: "message mat bhejo" counted as a return, "make it morning" asked for the day again, an older version did not start after a rollback, and a login refused by the TMS counted as "no" |
| 24 Dec 2026 | Claude Code (Claude Opus) | The front page: the 3D scene, built in code from simple shapes and drawn by [three.js](https://threejs.org) (not our work; [MIT licence](app/static/three-license.txt)), the box to answer the agent, the ticket in the customer's chat, and quiet motion in the console. Trying it in a browser showed that a visitor's yes got a green tick although nothing had been booked; the tick is gone |
| 24 Dec 2026 | Claude Code (Claude Opus) | An audit of the whole project first ([24 findings](docs/audit.md)), then the work: large files split without changing an address, bookings that somebody changes in the TMS, sessions and one-time codes, the pause and incidents, figures by day, brand and place, 112 more held-out messages, 44 tests in a real browser, and these documents. The new messages showed that "I'll pay online, no, leave it cash" was offered online payment; the audit, that a customer still saw "booked" after somebody had cancelled it in the TMS. Both are fixed |
| 24 Dec 2026 | Claude Code (Claude Opus) | New colours and a more real 3D scene. The blue of the painted house in the scene is now the colour of the whole app, with marigold for what needs notice; a script measured every text on the console and the front page at 4.5:1 or better, in both themes. The scene's surfaces, light and shapes were written again. The first version stopped the page for 1.4 seconds while it was built; it is now built in pieces, the longest 0.17 seconds |
| 24 Dec 2026 | Claude Code (Claude Opus) | The charts on the dashboard and the case summaries. The summaries use no AI model: they are put together from what is stored, so they cannot invent anything. A test compares every number in every chart with the list it opens |
| 24 Dec 2026 | Claude Code (Claude Opus) | [A second audit](docs/audit.md#second-audit-what-works-only-with-a-pretend-service): what has met the real thing, and what has not. Then the gaps that need nobody else: contract checks against the real TMS sandbox, 80 new messages for the evaluation, consent before WhatsApp, an automatic stop, the nine points before a pilot, backups that are checked, and the brief for a security firm. The sandbox showed that a booking for a parcel on its way back is accepted; we now look first |
