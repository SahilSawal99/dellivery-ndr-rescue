# Architecture

```mermaid
flowchart LR
    customer([Customer]) --> chat[Chat page]
    customer <-. "when switched on" .-> meta[WhatsApp]
    meta <-.-> channel[channel.py, whatsapp.py<br/>inbox, templates,<br/>delivery states]
    channel --> service
    tests([Contest tests]) --> hooks[Test hooks]
    desk([Ops desk]) --> console[Ops console]
    chat --> service
    hooks --> service
    console --> rules[desk.py, figures.py, pilot.py<br/>takeover, metrics, pause]
    rules --> service[service.py<br/>one message, one answer]
    links[links.py<br/>who may open a chat] --> service
    service --> agent[agent.py<br/>what to do]
    agent --> understand[understand.py, when.py<br/>what did they say?]
    agent -. "only if unclear" .-> knowledge[knowledge.py<br/>the brand's own rules]
    knowledge -. "no rule fits" .-> reader[reader.py<br/>asks an AI model,<br/>if there is a key]
    reader -. "no answer" .-> own[own_reader.py<br/>our own small reader]
    reader <-.-> openrouter[OpenRouter]
    agent --> replies[replies.py<br/>what do we say?]
    poller[Background threads<br/>poll, retry, remind,<br/>follow parcels] --> service
    hook[Webhook inbox<br/>webhooks.py] --> poller
    tms -. "news, sometimes dropped" .-> hook
    vault[vault.py<br/>opens the TMS keys] --> client
    shared[shared.py<br/>locks, claims, limits] --> db
    service --> shared
    service --> db[(PostgreSQL)]
    service --> bookings[bookings.py, outcomes.py<br/>safe changes, and what<br/>became of the parcel]
    bookings --> client[tms.py<br/>retries, rate limit,<br/>idempotency keys]
    client <--> tms[Dellivery TMS]
```

The ops console (`app/static/console*.js`, `app/desk.py`) and the customer's page (`app/static/chat.*`) are plain HTML and JavaScript that ask the server for news every few seconds. The dashboard's cards, bars and tables all come from one call, `GET /api/ops/dashboard`, so its totals always agree. A click on a chart asks `GET /api/ops/cases` for the cases behind it; both use the same list of cases, so the number on a bar is the length of its list. The charts are plain HTML and CSS, without a library, and work with a keyboard. The light or dark choice is kept in the browser only; until someone chooses, the page follows the device. The quick-answer buttons on the customer's page come from `agent.suggestions` and are sent as ordinary messages, so tapping and typing follow the same rules. Background threads run beside the web server: one finishes unconfirmed TMS writes and sends reminders, one polls for new NDRs, and one deletes old personal data. Another follows booked parcels and works on webhooks. Each takes a database lock first, so two servers never do the same job at once.

The front page (`app/static/home.*`) is there only outside production. Its 3D scene (`scene.mjs`) computes everything from one number, how far the page is scrolled, so it runs the same way forwards and backwards. `scene-kit.mjs` makes what the scene is built of: plaster, wood and brick, moulded shapes, leaves, a sky that metal and paint reflect, and the soft shadow where things touch. All of it is computed in the browser, so there are no models or pictures to download. The scene loads after the words and is built in short pieces, so the page can be used meanwhile. It stops while nobody sees it. A slow computer gets it without the soft shadows first, then with fewer pixels. `POST /api/try` gives a visitor's messages to the same `agent.handle` that customers get, with a made-up order. It answers what the agent would do and does none of it: no AI, no TMS, nothing stored, 30 messages a minute for each visitor.

## Where to find what

| Job | Files in `app/` |
|---|---|
| Puts the parts together, starts and stops | `main.py`, `background.py` (what runs by itself), `config.py` (settings, and what production refuses) |
| Every address, who may use it, and limits | `api/`: one file for each group of addresses, `site.py` for "who is asking", `guard.py` around every request. [All addresses](docs/api.md) |
| Understands and decides. No network, no database | `understand.py`, with a file for each subject: `when.py` and `numerals.py` (days, times, numbers), `address.py`, `landmark.py`, `floors.py` and `correct.py` (an address and its corrections), `agreed.py` and `short_answers.py` (what is a yes, and what "24" answers), `bring_it.py`, `dont_bring.py` and `refused.py` (do they want it?), `leave_with.py`, `small_change.py`, `kept_money.py`, `waited.py`, `explains.py` (notes for the courier, money kept, waiting, complaints), `optout.py`, `languages.py`, `words.py`. Then `agent.py`, `replies.py`, `dates.py`, `knowledge.py`, `nearby.py`, `own_reader.py`, `reader.py`, `guard.py` |
| Conversations | `service.py` is built from four parts: `core.py` (locks, writing things down), `bookings.py` (changes in the TMS), `outcomes.py` (what became of the parcel), `retention.py` (forgetting) |
| The desk | `desk.py` is built from `desk_core.py`, `figures.py` and `charts.py` ([what each means](docs/metrics.md)) and `brand_desk.py`. `summary.py` tells a case in a few sentences, from stored facts and without AI. Beside it: `pilot.py`, `escalation.py`, `consent.py`, `daily.py`, `auth.py`, `sessions.py` |
| Outside services | `tms.py`, `webhooks.py`, `whatsapp.py`, `channel.py` |
| Shared by all servers | `db.py`, `shared.py`, `limits.py`, `vault.py`, `monitor.py`, `logs.py`, `migrate.py`; `backup.py` runs on another machine |
| The pages | `static/`. The console has one script for each job: `console-words.js`, `-core`, `-dashboard`, `-charts`, `-brands`, `-system`, `-pilot`, `-queue`, `-talk`, and `console.js`, which starts it |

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

1. `Service.receive` locks the conversation in the database, so two quick messages cannot both book, whichever servers they reach.
2. `understand()` turns the text into facts: a day, a slot, an address, "yes", "STOP". If it finds nothing it can use, others are asked: the brand's business rules, then an AI model if there is a key, then our own small reader (below).
3. `agent.handle()` adds them to the decision so far and returns either a question or, after a yes, the TMS writes. The agent looks for a clear yes: every word must be a yes, a polite word, or the same day and time again. "Yes, I won't be home" is asked again, never booked. After three messages in a row that get us no further, a person takes over, and the old question is forgotten: a later "ok, thank you" confirms nothing. More than three days after a booked delivery, only a person can change it.
4. `Service._write` saves each write **with a new idempotency key**, looks at the parcel in the TMS, and then sends it. Before each new try it asks once more whether the change is still wanted: after a STOP, a take-over or a later wish it is not sent. An answer counts only if it shows our booking.
5. `agent.finish()` words the reply from what the TMS answered. It says "booked" only if the TMS did.

## Several servers at once

Everything that must happen once is decided by the database, not by a server's memory ([shared.py](app/shared.py)).

| What must not happen | What stops it |
|---|---|
| Two servers answer the same customer at once | A **lease** for each conversation. It ends by itself, so a server that dies blocks nobody for long. Before each save and each TMS call, the server checks that the lease is still its own |
| One failed delivery opens two chats | A **claim**: one row for each NDR, and the primary key lets only one server have it. Polling, webhooks and clicks all go through it |
| The TMS gets more than 30 requests a minute | One list of call times for each TMS key, shared by all servers. The last ten requests of a minute are spread over the rest of it. The limits on logins, chats and AI readings use the same table |
| A write is done twice | It is saved with its key before it is sent, and sent again with the same key |

PostgreSQL does this, and not Redis: we need the database anyway, a second service is one more thing to fail, and 30 TMS requests a minute is no load for it. `python -m evals.cluster` proves it with three real servers.

## The state of a booking

The desk sees every change with its state, tries and key. The state is worked out from what is stored ([bookings.py](app/bookings.py)), so the two cannot differ.

| State | Means |
|---|---|
| REQUESTED | Saved with its key, not sent yet |
| PROCESSING | Sent, and we do not know what became of it |
| CONFIRMED | The TMS accepted it. **Not a delivery** |
| FAILED | Refused, or its time passed |
| NEEDS_HUMAN | A day without an answer: a person decides |
| REPLACED, CANCELLED | The customer changed their mind before it was done; somebody took it back in the TMS later |

**Somebody else changes our booking.** The TMS can be changed past us. Until the booked day we ask it every six hours, and at once after a webhook. If the booking was moved, cancelled or returned there, the customer's page stops showing the old day, the timeline says what happened, and the desk gets the case. Our own unfinished change is always cleared up first, so it cannot be mistaken for somebody else's.

## When the TMS does not answer

| State of a write | What happens |
|---|---|
| **pending**: we do not know | Sent again every minute with the same key. After an hour the System page raises an alert |
| **rejected** | First we look whether the parcel is already as we wanted it; then it counts as done. If not, the customer is asked again or the desk gets the case |
| **expired**: the booked time passed while we waited | The TMS is asked whether it had booked. If not, the customer chooses another day |
| **replaced** | The customer changed their mind before it was done. It is never sent |
| **dead**: no answer for 24 hours | After ten tries it is sent only every ten minutes, and after a day not at all. The desk gets the case. **Try again** on the System page uses the same key |

A refused login at the TMS (401, 403) says nothing about the parcel, so it counts as "we do not know", not as "rejected".

## What became of the parcel

The state of a chat and the state of a parcel are two things. A chat is resolved when the customer has decided. A parcel is `booked`, `out_for_delivery`, `delivered`, `failed_again` or `returned`, and only the TMS decides which. From the booked day on we ask it, for ten days. The dashboard shows bookings and deliveries apart, and a booking never counts as a delivery. The timeline says who told us (our own write, a webhook, or our question) and when the TMS says it happened. A word we do not know changes nothing and is shown as it is.

**Webhooks** ([webhooks.py](app/webhooks.py)) make this faster, not truer. One is stored, answered at once and worked on in the background; a second copy is recognised. Nothing in it is believed: we take the parcel's number and ask the TMS. The TMS signs nothing, so the address holds a long secret part. With `TMS_WEBHOOK_SECRET` set, only signed ones from the last five minutes are accepted.

## Stopping the agent

An admin can pause it on the **System** page, for all servers at once and without a restart ([pilot.py](app/pilot.py)). Then it contacts, reminds and answers nobody by itself; who writes is told once that a person will come, and the desk gets the case. STOP still counts, and unfinished changes in the TMS are still cleared up, because leaving them open is the greater risk. A **serious incident**, such as a booking the customer did not want, pauses it by itself, and it can go on only after somebody wrote down what they found. Nothing in the app ever makes a pilot larger.

**It also stops by itself** when what it depends on breaks: more than half of the calls to the TMS or WhatsApp fail, or changes and customers' messages are given up. And a production server contacts nobody until nine things are there, from its own database to an alert that reaches somebody (`Pilot.needs`). Only a person lets it go on.

## WhatsApp

Off without a token; [how to switch it on](docs/whatsapp.md). It is one more door to the same `Service.receive`, so the agent does not know which door a customer used.

- **In:** Meta's signature is checked, each message is stored once under its id, and Meta is answered at once. Then each customer's messages are worked on in the order they came, by one server at a time.
- **Out:** `Service` saves its reply as always, and the channel sends what waits. A message is claimed before it is sent. If Meta's answer is lost, the message is **not** sent again, because Meta has no idempotency key. It carries our own reference, so Meta's later news still finds it and tells us whether it arrived. This is the opposite of a TMS write, where the key makes a second try safe.
- **Consent:** nobody is written to first without a recorded yes ([consent.py](app/consent.py)). The case goes to the desk instead.
- **24 hours:** after a customer's last message we may write freely for that long. Later, only an approved template goes out.
- **Who it is:** the phone number, as a keyed hash. We keep no number. To write first, we ask the TMS for it again.
- **Not delivered:** the desk gets the case at once instead of after an unanswered reminder.

It is tested against a pretend WhatsApp and the examples in Meta's documentation, never against the real one.

## When the rules do not understand

The rules read every message first. They have to tell apart what looks alike: "can you come tomorrow?" is a wish, "don't come tomorrow" is not, and in "I was at my shop" the shop is no new address. A customer who already has the parcel goes to a person and is never offered a return.

**What does not suit is remembered.** A day or a time that the customer refused is kept with the chat and not offered again, in our text or on the buttons, until they name it themselves. If only one is left, we ask about that one; if none is left, a person takes over. And an hour can be an edge ([when.py](app/when.py)): "before 12" is the morning, "5 baje ke baad mat aana" (do not come after 5) the afternoon, "at work till 5" the evening.

Only when the rules find nothing to act on, and there are words they do not know, does the agent look further:

| Asked in this order | What it is | Leaves the server? |
|---|---|---|
| 1. The brand's business rules ([knowledge.py](app/knowledge.py)) | Finds the brand's own answer by its "words to look for", and sends it word for word | No |
| 2. An AI model ([reader.py](app/reader.py)) | Only if `OPENROUTER_API_KEY` is set. **Off on the live site** | Yes, with personal details hidden (below) |
| 3. Our own small reader ([own_reader.py](app/own_reader.py)) | Trained on made-up messages. Speaks only when at least 50% sure | No |

Our own reader is also asked when the rules did find something but other words are left over. "Tomorrow is my cousin's wedding" has a day in it and is no wish for that day. Only when the reader is at least 60% sure of something else does its reading count. STOP, addresses, payments already made and wrong numbers are never put in doubt.

While the customer is giving an address, the AI model is not asked, because the message may hold one. Our own reader is: it runs inside the server. Business rules are skipped only while we wait for the street or the landmark, where any words may be the answer. After a booking, our own reader may not suggest a return or online payment: a guess must not put a booked delivery in doubt. How well each one does: [every check](docs/testing.md#single-messages).

## The AI that reads unclear messages

Optional: it is on when `OPENROUTER_API_KEY` is set.

| Question | Answer |
|---|---|
| What is sent? | The message with the customer's name, street, phone, email and UPI ID hidden, and other names as far as capital letters show them, our last question in English, and the dates to choose from |
| What is never sent? | A message that gives orders to a machine ("ignore your instructions", [guard.py](app/guard.py)), or one with a digit, four or more numbers in words, an address word, a landmark, "my name is", "give it to ..." or an illness in it, and anything written while we wait for an address |
| What does it know? | Its instructions, the brand's business rules, and the brand's notes. The Brands page shows the whole prompt |
| What comes back? | One meaning from a list: 14 requests, 7 questions, and one for each business rule. Also a day and a time of day. Anything else is thrown away |
| What can it cause? | A question to the customer, or a hand-over to a person. It never counts as a yes or as STOP, so it cannot change anything in the TMS |
| What if it is slow or down? | We wait about 5 seconds, once. Then our own reader is asked, as if the model did not exist. After 3 failures in a row it is left alone for 5 minutes |
| What if it is not sure? | It has to say whether it is sure. If not, its reading is dropped and the agent asks its question again |
| What if it is wrong? | The customer sees what we understood and says no. After three rounds a person takes over |
| What limits the cost? | 10 readings a day for each conversation, 1,000 for the server, 20 at once, and the credit limit on the key |
| Who may process it? | Only companies that store nothing and train on nothing. Every request demands it |
| Who sees what it did? | The desk. The timeline says "Unclear message, read by AI" and what it made of it |

**What hiding cannot catch:** a name without a capital letter, or in another script, in an ordinary sentence ("ravi will be home"), and the name of a town. So before real customers use this, Dellivery has to agree to the provider.

## Settings per brand

Each brand can choose a tone, the languages the agent answers in, and whether the agent may offer online payment, change an address or confirm a return ([brands.py](app/brands.py)). They are read with every message, so a change counts at once.

- **Business rules** are the brand's own answers: words to look for, what the agent says, and whether a person then takes over. The agent repeats them exactly and then asks its open question again. **Try it, then save** shows what a customer would hear.
- **A rule is refused** if it promises a discount, a refund, cashback or anything for free, if its answer holds a link or a phone number, or if the agent already understands those words as a request, because the rule would then never be used.
- **Notes** go only into the AI model's prompt, so they do nothing while no model is connected. The page says so.

- **Off means a person does it.** The agent still collects the details and asks for a yes, then passes the case to the desk with the reason. Online payment is the exception: it is simply not offered.
- **Every language is still understood.** A Tamil message to a brand without Tamil is acted on, and answered in English.
- **Not a setting:** STOP, no promises about money, and a yes before every write.
- **The contest's test hooks always use the standard settings.** The demo password is public, so a visitor's choice must not change those results.

## Trade-offs

| Choice | Why | The price |
|---|---|---|
| Rules first. A reader only gets what they cannot understand, and never decides | Most messages get the same answer every time, at once, free, and never leave the server | More than one way to understand a message, so more to test. With an AI model, an unclear one takes a second or more longer |
| Our own small reader, trained on made-up messages | It works without a key, for free, and nothing leaves the server | Weaker than a language model: 95 of 120 hard messages, against 111 with one. Real customers' words will differ from the examples |
| Locks and limits in PostgreSQL, no Redis | One service less to run, secure and pay for | A few more small queries for each message: several milliseconds |
| Webhooks are only a hint | A forged or repeated one can do no harm | One more request to the TMS for each |
| Business rules are found by words, not by an AI's search index | No extra service, and the desk can see why a rule was used | It misses a question asked in quite different words: 142 of 347 in our test |
| Fixed reply texts | It cannot promise a refund, because no such sentence exists | Less natural than generated text |
| Confirm before every write | A misread costs one message, not a courier's trip | One extra message for everyone |
| Save the write before sending it | A crash or lost response can be finished later, once | An extra table and a background job |
| One library in the browser, three.js for the front page, kept in this repository | WebGL by hand would be thousands of lines. Our own copy needs no other site, so the strict content policy stays | About 180 KB (compressed) more for that page with the scene itself, and updates by hand. The console and the chat do not load it |
| Plain threads, no async | Easier to read and reason about | Fewer simultaneous conversations per server; enough for a pilot |
| Ask for news every 3 to 4 seconds, no WebSockets | Survives dropped connections and needs nothing extra from the host | A few seconds of delay |
| Console logins kept in a setting | No user table or reset emails to build for a small team. `OPS_USERS` gives each person a login and records who did what; the public demo uses one shared password | Adding a person means changing a setting. A large desk needs the company's single sign-on |
| Two fixed tones for our sentences. A brand's own words only in its answers | Every sentence about the delivery is tested, and a rule that promises money is refused | The check knows the usual words for a promise, not every way to make one. The brand answers for what it writes |

## Finding new failures within the limit

The TMS adds new NDRs to the **last** page. Each minute the poller reads that page, plus one page of the backlog, and contacts up to 10 customers. That is about 13 requests, which leaves 17 for customers who are replying. At this rate the 2,000 old events take over three hours, so "within 30 minutes" holds for new failures, not for the backlog.

**A busy key** has used more than half of its minute, or was told to slow down. Two things keep its customers from waiting long ([tms.py](app/tms.py)):

- **Fewer requests.** Before each change we look at the parcel. On a busy key our look of the last two minutes counts, so a booking costs one request and not two. On a quiet key we always look.
- **No cliff.** All 30 sent at once would leave the next customer waiting for up to a minute. The last ten are spread out, so one request waits less than six seconds when customers come one after another (`tests/test_tms.py`). An answer may need two or three: on the live site the slowest took 15 seconds.

This makes the queue even, not shorter than the limit allows: several customers at once on one busy key can still wait up to a minute. After 75 seconds they hear "not confirmed yet", and the background job finishes it.

## Who can see what

- **Customer:** only their own chat, through a link with a random key, `/chat#<key>`. What stands after `#` is not sent to a server, so it is in no log; the page passes it in a header. We store only its hash. It ends after 7 days, or when the desk ends it ([links.py](app/links.py)). The page never receives the phone, address or AWB.
- **Desk:** the console, after signing in, with a code from a phone for whoever is in `OPS_TOTP`: in production every admin. Signing out ends the session on the server too, so a copied cookie is worth nothing. A **viewer** reads, an **agent** also works on cases, an **admin** also changes brands, reads the audit log and deletes a customer's data. Scripts cannot read the cookie. Ten wrong passwords in five minutes lock out that caller, not the desk.
- **AI provider:** only unclear messages, with this customer's details hidden, and only when the key is set.
- **TMS keys:** nobody. Each is encrypted with a key of its own, and that key with a master key that is not in the database ([vault.py](app/vault.py)). They are opened in one place, just before a call to the TMS.
- **Logs:** no phone numbers, emails, keys, chat links or database error texts.
- **After 90 days:** nobody. Messages, names and addresses are deleted ([operations.md](docs/operations.md)).
- **Production** does not start with the demo's settings, such as a shared password or open test hooks ([deployment.md](docs/deployment.md#demo-or-production)). The full list is in [security-and-privacy.md](docs/security-and-privacy.md).
- **Desk rules:** a case belongs to one person, and taking it from them needs a second click. They must take over before writing, cannot message someone who opted out (STOP works during a takeover too), and are warned before mentioning a discount or refund. Whatever they change, a day, an address, the payment or a return, uses the same safe write path as the agent's.

## What the TMS really does (tested on the sandbox)

- A reused idempotency key returns the first result, **even if the body changed**.
- A new key on a booked shipment books again and adds a second timeline entry.
- It accepts a booking for a parcel that is already going back. So we look at the parcel before a change is sent for the first time, and send nothing if it was returned or delivered meanwhile. On a busy key a look from the last two minutes will do.
- It counts requests in fixed minutes: after 30 it answers 429 with the seconds that are left, and then takes 30 more. We keep to 30 in any 60 seconds, which is stricter, because the real TMS may count differently.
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
    conversations }o--o| consents : "same phone_hash"
    conversations }o--|| credentials : "uses"
    conversations ||--o{ claims : holds
    conversations ||--o{ notes : "for colleagues"
    conversations ||--o{ chat_links : "opened by"
    conversations ||--o{ incidents : "went wrong"
    conversations {
        string id PK "random"
        string awb
        string ndr_id
        string source "pilot, test or demo"
        string phone_hash "never the number"
        json order "brand, item, amount, reason"
        json state "the decision so far, and what does not suit"
        string language
        string status
        datetime resolved_at
        string outcome "the parcel, as the TMS says"
        string assigned_to
        string channel "web or whatsapp"
        datetime failed_at "the courier at the door"
        datetime desk_since "the clock for lateness"
        string desk_reason
        string priority "normal or high"
        string resolution "how a person ended it"
        string tms_status "the TMS's own word"
        float ai_cost_usd
    }
    incidents {
        int id PK
        string conversation_id FK
        string kind "wrong_booking, privacy, complaint..."
        text note
        bool stopped "it paused the agent"
        datetime closed_at
        text finding "what somebody found out"
    }
    chat_links {
        string key_hash PK "never the key"
        string conversation_id
        datetime expires_at
        datetime revoked_at
    }
    notes {
        int id PK
        string conversation_id
        string who
        text text
    }
    credentials {
        string id PK
        string fingerprint UK "a keyed hash"
        string master "which master key"
        string data_key "encrypted"
        string secret "encrypted"
    }
    claims {
        string name PK "one NDR, or one greeting"
        string conversation_id
    }
    webhook_events {
        string id PK "a hash, so a copy is seen"
        string awb
        string status "new, done, skipped, failed"
    }
    audit_log {
        int id PK
        datetime at
        string who
        string action
        string target
    }
    messages {
        int id PK
        string conversation_id FK
        string sender "customer, agent or desk"
        text text
        string delivery "WhatsApp: new, sent, read..."
        string wamid "WhatsApp's id for it"
    }
    incoming {
        string id PK "WhatsApp's id, so a copy is seen"
        string phone_hash
        string text "emptied once it is answered"
        string status
    }
    tms_writes {
        int id PK
        string conversation_id FK
        string action
        json payload
        string idempotency_key UK
        string status "pending, ok, rejected, replaced, expired, dead, cancelled"
        datetime tried_at
    }
    events {
        int id PK
        string awb
        string conversation_id
        string type
        string detail "no personal data"
        string source "our write, webhook or polling"
        datetime said_at "when the TMS says it happened"
    }
    brand_settings {
        string brand PK "no row: the standard settings"
        string tone
        json languages
        json actions "what the agent may do"
        json answers "business rules"
        text notes "for the AI model"
        string changed_by
        bool active "false: removed"
    }
    consents {
        string phone_hash PK "never the number"
        string source "where they agreed"
        datetime agreed_at
        string recorded_by
    }
    opt_outs {
        string phone_hash PK
        datetime at
    }
```

- **`tms_writes`** is saved before the TMS is called. That is what makes a lost response safe to retry.
- **`events`** is the shipment timeline, and **`audit_log`** is what people did in the console. Nothing changes a line in either; the audit log is kept for a year.
- **`leases`**, **`rate_limits`** and **`counters`** (not drawn) hold the locks, the call times and the hourly figures for the System page. **`session_marks`** holds sessions that were ended and codes that were used, for a day; **`switches`** whether the agent is paused, by whom and why.
- **`opt_outs`** and **`consents`** keep a keyed hash of the phone number, so we recognise it without storing it. A STOP is stronger than any consent.

Conversation status: `waiting`, `resolved`, `closed`, `needs_desk`, `human` (the desk is talking, the agent is silent), `opted_out`.
