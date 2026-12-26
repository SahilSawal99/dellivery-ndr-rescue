# API

For engineers at Dellivery. A test compares this page with the server's real addresses, so it cannot fall behind ([test_docs.py](../tests/test_docs.py)). Outside production, `/docs` shows every field.

## Rules for all of them

- JSON in, JSON out. Times are ISO 8601 in UTC, days are days in India.
- An error is `{"detail": "..."}` in plain words. An unexpected one is a 500 with a reference, and the same number is in the log and in the `X-Request-ID` header.
- A request may have 64 KB; a webhook from WhatsApp 3 MB.

| Code | Means |
|---|---|
| 422 | A field is missing or wrong. The answer names it and does not repeat what was sent |
| 401 | Not signed in, a wrong password, or a wrong signature. With `"code": true`, the password is right and the code from the phone is missing |
| 403 | This login may not do it, or the request came from another website |
| 404, 410 | Not found; a chat link that has ended |
| 409 | Not possible now. With `"owner"`, a colleague has the case: send it again with `take_from`. With `"confirm": true`, send it again with `sure: true` |
| 429 | Too many requests. Wait a little |
| 502, 503 | The TMS did not answer; the database is away or the conversation is busy |

## The contest's test hooks

Only with `EVAL_HOOKS_ENABLED=true`. Their addresses and fields do not change.

| | Address | Body | Answer |
|---|---|---|---|
| POST | `/api/eval/conversations` | `{"awb", "tms_api_key"}` | `{"conversation_id", "messages": [{"text"}]}` |
| POST | `/api/eval/conversations/{conversation_id}/messages` | `{"text"}` | `{"messages": [{"text"}]}` |

## The customer's chat

The key from the customer's link goes in the header `X-Chat-Key`. It opens this one chat and nothing else.

| | Address | What it does |
|---|---|---|
| GET | `/api/chat` | The messages, the quick answers, what the TMS has booked, and whether a person was asked for (`asked_for_person`) or is writing (`with_person`). Never the phone number, the address or the parcel's number |
| POST | `/api/chat/messages` | `{"text"}`. The customer's message. Answers with the whole chat |
| POST | `/api/try` | `{"texts": [...]}`. The front page's try-out, with up to 6 messages of 300 characters: nothing is stored and no parcel is touched. Not in production |

## The console

All need the cookie from signing in. **Role** is the least that is enough: viewer, agent, admin. The public demo login has an admin's rights, except where it says "not the demo login".

| | Address | Role | What it does |
|---|---|---|---|
| GET | `/api/ops/sign-in` | none | Whether to ask for a name |
| POST | `/api/ops/sign-in` | none | `{"name", "password", "code"}`. Sets the cookie for 12 hours |
| POST | `/api/ops/sign-out` | viewer | Ends this session, also for a copy of its cookie |
| POST | `/api/ops/sign-out-everywhere` | viewer | `{"name"}`. Ends all your sessions, or as an admin a colleague's. Not the demo login |
| GET | `/api/ops/me` | viewer | Who you are, what you may do, who else is here, and whether the agent is paused |
| GET | `/api/ops/dashboard` | viewer | What waits now, the figures, results in groups, what happened last, and `charts` |
| GET | `/api/ops/cases` | viewer | The cases behind a part of a chart, each with its `story`: a few sentences and the next step. Takes the dashboard's filters, `limit`, and `pick` |
| GET | `/api/ops/metrics` | viewer | The figures alone. [What each one means](metrics.md) |
| GET | `/api/ops/pilot` | viewer | Paused or not, incidents, and the pilot beside the time before |
| POST | `/api/ops/automation` | admin | `{"paused", "reason"}`. Stops the agent, or lets it go on. Not the demo login |
| POST | `/api/ops/incidents/{incident_id}/close` | admin | `{"finding"}`. Not the demo login |
| GET | `/api/ops/daily` | viewer | One line for each day, today first: `days` up to 31. A case counts on the day when something happened to it |
| GET | `/api/ops/consents` | viewer | How many people's yes to WhatsApp is recorded, and whether it is required |
| POST | `/api/ops/consents` | admin | `{"numbers", "source", "agreed_on"}`, up to 500 numbers. Only their hashes are kept. Not the demo login |
| POST | `/api/ops/consents/withdraw` | admin | `{"numbers"}`. They took it back. Not the demo login |
| GET | `/api/ops/system` | viewer | How the TMS, the AI, webhooks and waiting changes do, and the alerts |
| GET | `/api/ops/audit` | admin | Who did what, 50 at a time. `before` is the last number you have |
| GET | `/api/ops/given-up` | viewer | Changes and webhooks that failed too often |
| POST | `/api/ops/given-up/{kind}/{item}/{step}` | agent | `kind` is `writes` or `webhooks`, `step` is `again` (with the same key) or `set-aside` |
| GET | `/api/ops/conversations` | viewer | The list. Filters below |
| POST | `/api/ops/phone-key` | viewer | `{"phone"}`. Gives a key to search with, so that no number is in an address or a log |
| POST | `/api/ops/conversations/assign-many` | agent | `{"ids", "to"}`, up to 100. Those that cannot be given are named, the others are done |
| GET | `/api/ops/conversations/{conversation_id}` | viewer | One conversation: messages, timeline, notes, and every change in the TMS with its state, tries and key |
| POST | `/api/ops/conversations/{conversation_id}/messages` | agent | `{"text", "sure"}`. Only for who has the case |
| POST | `/api/ops/conversations/{conversation_id}/actions` | agent | `{"action", "date", "slot", "address"}`. `reattempt`, `rto`, `address` or `prepaid`. The answer says what the TMS confirmed |
| POST | `/api/ops/conversations/{conversation_id}/{step}` | agent | `take-over`, `hand-back` or `resolve`. Body: `take_from`, `resolution` |
| POST | `/api/ops/conversations/{conversation_id}/assign` | agent | `{"to"}` |
| POST | `/api/ops/conversations/{conversation_id}/notes` | agent | `{"text"}`. For colleagues only |
| POST | `/api/ops/conversations/{conversation_id}/priority` | agent | `{"priority"}`: `normal` or `high` |
| POST | `/api/ops/conversations/{conversation_id}/incident` | agent | `{"kind", "note"}`. A serious one in the pilot stops the agent. In the pilot, not the demo login |
| POST | `/api/ops/conversations/{conversation_id}/chat-link` | agent | A new link for the customer. The only answer that holds its key |
| POST | `/api/ops/conversations/{conversation_id}/revoke-links` | agent | Ends all links of this chat |
| POST | `/api/ops/conversations/{conversation_id}/delete-personal-data` | admin | Cannot be undone. Not the demo login |
| GET | `/api/ops/brands` | viewer | Each brand's settings |
| POST | `/api/ops/brands` | admin | Saves the settings of one brand |
| POST | `/api/ops/brands/add` | admin | `{"name"}` |
| POST | `/api/ops/brands/remove` | admin | `{"name"}`. Nobody new is contacted; open chats are finished |
| POST | `/api/ops/brands/try` | viewer | What the agent would say with these settings. Nothing is saved |
| POST | `/api/ops/test-shipments` | agent | `{"reason", "language", "brand"}`. A failed delivery in the sandbox. Not in production |

**Filters.** `/dashboard` and `/metrics` take `source` (`pilot`, `test`, `demo`), `brand`, `since` and `until`: days in India from 2020 to 2100, both included, about when the parcel came to us. `/conversations` takes `source`, `status`, `reason`, `language`, `brand`, `outcome`, `search`, `limit`, `skip` for the next page, and `only`: `mine`, `late`, `risk`, `urgent`, `replied`, `open` or `people`.

**`/cases`** takes the same filters as `/dashboard`, `limit` (up to 200, normally 20), and `pick` as often as needed: a word, a colon and a value. All of them have to fit. The words are `day` (`2026-12-21`, or `2026-12-21..2026-12-27`), `stage` (`delivered`, `booked`, `returned`, `open`, `ended`), `reply` (`5`, `15`, `60`, `180`, `720`, `later`, `never`), `time` (`0-9` is Monday from 6 pm), `why`, `outcome`, `reason`, `language`, `brand`, `city` and `pincode`. The answer has `total` and `cases`; those who wait for a person come first. The [definitions](metrics.md) are the same as in the charts.

## Webhooks and monitoring

| | Address | What it does |
|---|---|---|
| POST | `/api/webhooks/tms/{part}` | News from the TMS. `part` is secret. Stored and answered with 202; nothing in it is believed, we ask the TMS |
| GET | `/api/webhooks/whatsapp` | Meta's question whether the address is ours. Only with WhatsApp on |
| POST | `/api/webhooks/whatsapp` | Messages and delivery states, signed by Meta. Only with WhatsApp on |
| GET | `/health` | The server is up. Needs no database |
| GET | `/ready` | 503 if the database is away, or changes or new failures have waited for over an hour |

## What changed on 24 December 2026

Nothing was removed or renamed. New: `cases`, `charts` in the dashboard, `story` in a conversation, `sign-out-everywhere`, `phone-key`, `assign-many`, `incident`, `pilot`, `automation`, `incidents/{incident_id}/close`, `daily`, `consents`, `consents/withdraw`, `needs` in the pilot, `integration_failures` in the figures; the filters `brand`, `since`, `until`, `outcome` and four new words for `only`; `code` at sign-in; `asked_for_person` in the chat.
