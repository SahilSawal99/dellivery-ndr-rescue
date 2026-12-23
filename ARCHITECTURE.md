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
    agent -. "only if unclear" .-> knowledge[knowledge.py<br/>the brand's own rules]
    knowledge -. "no rule fits" .-> reader[reader.py<br/>asks an AI model,<br/>if there is a key]
    reader -. "no answer" .-> own[own_reader.py<br/>our own small reader]
    reader <-.-> openrouter[OpenRouter]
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
2. `understand()` turns the text into facts: a day, a slot, an address, "yes", "STOP". If it finds nothing it can use, others are asked: the brand's business rules, then an AI model if there is a key, then our own small reader (below).
3. `agent.handle()` adds them to the decision so far and returns either a question or, after a yes, the TMS writes. The agent looks for a clear yes: every word must be a yes, a polite word, or the same day and time again. "Yes, I won't be home" is asked again, never booked. After three messages in a row that get us no further, a person takes over, and the old question is forgotten: a later "ok, thank you" confirms nothing. More than three days after a booked delivery, only a person can change it.
4. `Service._write` saves each write **with a new idempotency key**, then sends it.
5. `agent.finish()` words the reply from what the TMS answered. It says "booked" only if the TMS did.

## When the rules do not understand

The rules read every message first. Only when they find nothing to act on, and there are words they do not know, does the agent look further:

| Asked in this order | What it is | Leaves the server? |
|---|---|---|
| 1. The brand's business rules ([knowledge.py](app/knowledge.py)) | Finds the brand's own answer by its "words to look for", and sends it word for word | No |
| 2. An AI model ([reader.py](app/reader.py)) | Only if `OPENROUTER_API_KEY` is set. **Off on the live site** | Yes, with personal details hidden (below) |
| 3. Our own small reader ([own_reader.py](app/own_reader.py)) | Trained on made-up messages. Speaks only when at least 50% sure | No |

While the customer is giving an address, neither reader is asked. Business rules are skipped only while we wait for the street or the landmark, where any words may be the answer. After a booking, our own reader may not suggest a return or online payment: a guess must not put a booked delivery in doubt. How well each one does is in [the README](README.md#test-it).

## The AI that reads unclear messages

Optional: it is on when `OPENROUTER_API_KEY` is set.

| Question | Answer |
|---|---|
| What is sent? | The message with the customer's name, street, phone, email and UPI ID hidden, and other names as far as capital letters show them, our last question in English, and the dates to choose from |
| What is never sent? | A message with a digit, a number in words, an address word, a landmark, "my name is", "give it to ..." or an illness in it, and anything written while we wait for an address |
| What does it know? | Its instructions, the brand's business rules, and the brand's notes. The Brands page shows the whole prompt |
| What comes back? | One meaning from a list: 14 requests, 7 questions, and one for each business rule. Also a day and a time of day. Anything else is thrown away |
| What can it cause? | A question to the customer, or a hand-over to a person. It never counts as a yes or as STOP, so it cannot change anything in the TMS |
| What if it is slow or down? | We wait about 5 seconds, once. Then our own reader is asked, as if the model did not exist. After 3 failures in a row it is left alone for 5 minutes |
| What if it is wrong? | The customer sees what we understood and says no. After three rounds a person takes over |
| What limits the cost? | 10 readings a day for each conversation, 1,000 for the server, 20 at once, and the credit limit on the key |
| Who may process it? | Only companies that store nothing and train on nothing. Every request demands it |
| Who sees what it did? | The desk. The timeline says "Unclear message, read by AI" and what it made of it |

**What hiding cannot catch:** a name without a capital letter, or in another script, in an ordinary sentence ("ravi will be home"), and the name of a town. So before real customers use this, Dellivery has to agree to the provider.

## Settings per brand

Each brand can choose a tone, the languages the agent answers in, and whether the agent may offer online payment, change an address or confirm a return ([brands.py](app/brands.py)). They are read with every message, so a change counts at once.

- **Business rules** are the brand's own answers: words to look for, what the agent says, and whether a person then takes over. The agent repeats them exactly and then asks its open question again. **Try it before you save** shows what a customer would hear.
- **A rule is refused** if it promises a discount, a refund or free delivery, if its answer holds a link or a phone number, or if the agent already understands those words as a request, because the rule would then never be used.
- **Notes** go only into the AI model's prompt, so they do nothing while no model is connected. The page says so.

- **Off means a person does it.** The agent still collects the details and asks for a yes, then passes the case to the desk with the reason. Online payment is the exception: it is simply not offered.
- **Every language is still understood.** A Tamil message to a brand without Tamil is acted on, and answered in English.
- **Not a setting:** STOP, no promises about money, and a yes before every write.
- **The contest's test hooks always use the standard settings.** The demo password is public, so a visitor's choice must not change those results.

## Trade-offs

| Choice | Why | The price |
|---|---|---|
| Rules first. A reader only gets what they cannot understand, and never decides | Most messages get the same answer every time, at once, free, and never leave the server | More than one way to understand a message, so more to test. With an AI model, an unclear one takes a second or more longer |
| Our own small reader, trained on made-up messages | It works without a key, for free, and nothing leaves the server | Weaker than a language model: 77 of 120 hard messages, against 102 with one. Real customers' words will differ from the examples |
| Business rules are found by words, not by an AI's search index | No extra service, and the desk can see why a rule was used | It misses a question asked in quite different words: 138 of 349 in our test |
| Fixed reply texts | It cannot promise a refund, because no such sentence exists | Less natural than generated text |
| Confirm before every write | A misread costs one message, not a courier's trip | One extra message for everyone |
| Save the write before sending it | A crash or lost response can be finished later, once | An extra table and a background job |
| Plain threads, no async | Easier to read and reason about | Fewer simultaneous conversations per server; enough for a pilot |
| Ask for news every 3 to 4 seconds, no WebSockets | Survives dropped connections and needs nothing extra from the host | A few seconds of delay |
| Console logins kept in a setting | No user table or reset emails to build for a small team. `OPS_USERS` gives each person a login and records who did what; the public demo uses one shared password | Adding a person means changing a setting. A large desk needs the company's single sign-on |
| Two fixed tones for our sentences. A brand's own words only in its answers | Every sentence about the delivery is tested, and a rule that promises money is refused | The check knows the usual words for a promise, not every way to make one. The brand answers for what it writes |
| One server process | Locks, the rate limiter and the AI's daily count live in memory | To run several, they must move to the database or Redis |

## Finding new failures within the limit

The TMS adds new NDRs to the **last** page. Each minute the poller reads that page, plus one page of the backlog, and contacts up to 10 customers. That is about 13 requests, which leaves 17 for customers who are replying. At this rate the 2,000 old events take over three hours, so "within 30 minutes" holds for new failures, not for the backlog.

## Who can see what

- **Customer:** only their own chat, through a link with a random 128-bit id. The page never receives the phone, address or AWB.
- **Desk:** the console, after signing in. The cookie is signed and cannot be read by scripts. Ten wrong passwords in five minutes lock out that caller, not the desk.
- **AI provider:** only unclear messages, with this customer's details hidden, and only when the key is set.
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
        json answers "business rules"
        text notes "for the AI model"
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
