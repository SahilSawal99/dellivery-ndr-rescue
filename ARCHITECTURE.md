# Architecture

```mermaid
flowchart LR
    customer([Customer]) --> chat[Chat page]
    tests([Contest tests]) --> hooks[Test hooks]
    desk([Ops desk]) --> console[Ops console]
    chat --> service
    hooks --> service
    console --> rules[desk.py<br/>takeover, metrics]
    rules --> service[service.py<br/>saves, locks, sends]
    service --> agent[agent.py<br/>what to do]
    agent --> understand[understand.py<br/>what did they say?]
    agent --> replies[replies.py<br/>what do we say?]
    poller[Background threads<br/>poll, retry, remind] --> service
    service --> db[(PostgreSQL)]
    service --> client[tms.py<br/>retries, rate limit,<br/>idempotency keys]
    client <--> tms[Dellivery TMS]
```

The ops console (`app/static/console.*`, `app/desk.py`) and the customer's page (`app/static/chat.*`) are plain HTML and JavaScript that ask the server for news every few seconds. The dashboard's cards, bars and tables all come from one call, `GET /api/ops/dashboard`, so its totals always agree. The light or dark choice is kept in the browser only; until someone chooses, the page follows the device. The quick-answer buttons on the customer's page come from `agent.suggestions` and are sent as ordinary messages, so tapping and typing follow the same rules. Background threads run beside the web server: one finishes unconfirmed TMS writes and sends reminders, one polls for new NDRs, and one deletes old personal data. Each takes a database lock first, so two servers never do the same job at once.

## What the screens show while the server works

The screens never guess. A success message appears only after the server has confirmed the action.

| Situation | What people see |
|---|---|
| An action is running | The button says so, and every action for that conversation is off, so nothing is done twice. This holds while the desk looks at another conversation |
| The TMS takes over 4 seconds | "Still waiting for its answer, so nothing is confirmed yet" |
| The TMS never confirmed | A failure message, and booking stays off until the saved write has been retried |
| The connection broke during an action | "Check here whether it was done before you try again". The typed text is kept |
| The server or connection is gone | A banner with the time of the data on screen. It retries every 4 seconds |
| A customer's message got no answer | The page asks the server what it has. If the message is missing, the text goes back into the box and the customer is told |
| An older answer arrives after a newer one | It is dropped, so the list always matches the filters |

## One message, step by step

1. `Service.receive` locks the conversation, so two quick messages cannot both book.
2. `understand()` turns the text into facts: a day, a slot, an address, "yes", "STOP".
3. `agent.handle()` adds them to the decision so far and returns either a question or, after a yes, the TMS writes. The agent looks for a clear yes: every word must be a yes, a polite word, or the same day and time again. "Yes, I won't be home" is asked again, never booked.
4. `Service._write` saves each write **with a new idempotency key**, then sends it.
5. `agent.finish()` words the reply from what the TMS answered. It says "booked" only if the TMS did.

## Settings per brand

Each brand can choose a tone, the languages the agent answers in, and whether the agent may offer online payment, change an address or confirm a return ([brands.py](app/brands.py)). They are read with every message, so a change counts at once.

- **Off means a person does it.** The agent still collects the details and asks for a yes, then passes the case to the desk with the reason. Online payment is the exception: it is simply not offered.
- **Every language is still understood.** A Tamil message to a brand without Tamil is acted on, and answered in English.
- **Not a setting:** STOP, no promises about money, and a yes before every write.
- **The contest's test hooks always use the standard settings.** The demo password is public, so a visitor's choice must not change those results.

## Trade-offs

| Choice | Why | The price |
|---|---|---|
| Rules, not an AI model, decide and write | Same input, same result; testable; free; no personal data leaves | Unusual phrasing is missed. After three unclear messages a person takes over |
| Fixed reply texts | It cannot promise a refund, because no such sentence exists | Less natural than generated text |
| Confirm before every write | A misread costs one message, not a courier's trip | One extra message for everyone |
| Save the write before sending it | A crash or lost response can be finished later, once | An extra table and a background job |
| Plain threads, no async | Easier to read and reason about | Fewer simultaneous conversations per server; enough for a pilot |
| Ask for news every 3 to 4 seconds, no WebSockets | Survives dropped connections and needs nothing extra from the host | A few seconds of delay |
| Console logins kept in a setting | No user table or reset emails to build for a small team. `OPS_USERS` gives each person a login and records who did what; the public demo uses one shared password | Adding a person means changing a setting. A large desk needs the company's single sign-on |
| Two fixed tones, not free text per brand | A brand cannot type a promise into the agent's mouth, and every sentence is tested | A brand with its own voice needs its sentences added to `replies.py` |
| One server process | Locks and the rate limiter live in memory | To run several, both must move to the database or Redis |

## Finding new failures within the limit

The TMS adds new NDRs to the **last** page. Each minute the poller reads that page, plus one page of the backlog, and contacts up to 10 customers. That is about 13 requests, which leaves 17 for customers who are replying. At this rate the 2,000 old events take over three hours, so "within 30 minutes" holds for new failures, not for the backlog.

## Who can see what

- **Customer:** only their own chat, through a link with a random 128-bit id. The page never receives the phone, address or AWB.
- **Desk:** the console, after signing in. The cookie is signed and cannot be read by scripts. Ten wrong passwords in five minutes lock out that caller, not the desk.
- **Logs:** no phone numbers, emails, keys, chat links or database error texts.
- **After 90 days:** nobody. Messages, names and addresses are deleted ([operations.md](docs/operations.md)).
- **Desk rules:** they must take over before writing, cannot message someone who opted out (STOP works during a takeover too), and are warned before mentioning a discount or refund. Their bookings use the same safe write path as the agent's.

## What the TMS really does (tested on the sandbox)

- A reused idempotency key returns the first result, **even if the body changed**.
- A new key on a booked shipment books again and adds a second timeline entry.
- It accepts a booking after an RTO. We do not send one.
- An address update does not schedule a re-attempt.
- It rejects bad dates, 5-digit pincodes and unserviceable pincodes, but not a pincode from the wrong city.
- After an opt-out, a booking is refused with 409.

## Data model

```mermaid
erDiagram
    conversations ||--o{ messages : has
    conversations ||--o{ tms_writes : makes
    conversations ||--o{ events : records
    conversations }o--o| opt_outs : "same phone_hash"
    conversations {
        string id PK "random, also the chat link"
        string awb
        string ndr_id
        string source "pilot or test"
        string phone_hash "never the number"
        json order "brand, item, amount, reason"
        json state "the decision so far"
        string language
        string status
        datetime resolved_at
    }
    messages {
        int id PK
        string conversation_id FK
        string sender "customer, agent or desk"
        text text
    }
    tms_writes {
        int id PK
        string conversation_id FK
        string action
        json payload
        string idempotency_key UK
        string status "pending, ok, rejected, replaced"
    }
    events {
        int id PK
        string awb
        string conversation_id
        string type
        string detail "no personal data"
    }
    brand_settings {
        string brand PK "no row: the standard settings"
        string tone
        json languages
        json actions "what the agent may do"
        string changed_by
    }
    opt_outs {
        string phone_hash PK
        datetime at
    }
```

- **`tms_writes`** is saved before the TMS is called. That is what makes a lost response safe to retry.
- **`events`** is the shipment timeline.
- **`opt_outs`** keeps a keyed hash of the phone number, so we recognise it without storing it.

Conversation status: `waiting`, `resolved`, `closed`, `needs_desk`, `human` (the desk is talking, the agent is silent), `opted_out`.
