# Architecture

```
TMS (NDR events)                                  customer (chat, or the test hooks)
      |  read NDR                                          |  message
      v                                                    v
  app/tms.py  <-----------  app/service.py  <-----  app/main.py
  retries, rate limit,      saves, sends, locks           web server
  idempotency keys               |      |
      ^                          |      v
      |  write-back              |   app/agent.py  -->  app/understand.py   what did they say?
      +--------------------------+   what to do    -->  app/replies.py      what do we say?
                                 v
                            app/db.py   conversations, messages, tms_writes, events, opt_outs
```

The ops console (`app/static/console.*`, `app/desk.py`) and the customer's page (`app/static/chat.*`) are plain HTML and JavaScript that ask the server for news every few seconds. Two background threads run beside the web server: one finishes unconfirmed TMS writes and sends reminders, the other polls for new NDRs.

## One message, step by step

1. `Service.receive` locks the conversation, so two quick messages cannot both book.
2. `understand()` turns the text into facts: a day, a slot, an address, "yes", "STOP".
3. `agent.handle()` adds them to the decision so far and returns either a question or, after a yes, the TMS writes.
4. `Service._write` saves each write **with a new idempotency key**, then sends it.
5. `agent.finish()` words the reply from what the TMS answered. It says "booked" only if the TMS did.

## Choices, and what they cost

| Choice | Why | The price |
|---|---|---|
| Rules, not an AI model, decide and write | Same input, same result; testable; free; no personal data leaves | Unusual phrasing is missed. After three unclear messages a person takes over |
| Fixed reply texts | It cannot promise a refund, because no such sentence exists | Less natural than generated text |
| Confirm before every write | A misread costs one message, not a courier's trip | One extra message for everyone |
| Save the write before sending it | A crash or lost response can be finished later, once | An extra table and a background job |
| Plain threads, no async | Easier to read and reason about | Fewer simultaneous conversations per server; enough for a pilot |
| Ask for news every 3 to 4 seconds, no WebSockets | Survives dropped connections and needs nothing extra from the host | A few seconds of delay |
| One shared console password | Enough for a pilot and for judging | No record of which person acted. A real rollout needs a login each |
| One server process | Locks and the rate limiter live in memory | To run several, both must move to the database or Redis |

## Finding new failures within the limit

The TMS adds new NDRs to the **last** page. Each minute the poller reads that page, plus one page of the backlog, and contacts up to 10 customers. That is about 13 requests, which leaves 17 for customers who are replying. At this rate the 2,000 old events take over three hours, so "within 30 minutes" holds for new failures, not for the backlog.

## Who can see what

- **Customer:** only their own chat, through a link with a random 128-bit id. The page never receives the phone, address or AWB.
- **Desk:** the console, after signing in. The cookie is signed and cannot be read by scripts.
- **Desk rules:** they must take over before writing, cannot message someone who opted out (STOP works during a takeover too), and are warned before mentioning a discount or refund. Their bookings use the same safe write path as the agent's.

## What the TMS really does (tested on the sandbox)

- A reused idempotency key returns the first result, **even if the body changed**.
- A new key on a booked shipment books again and adds a second timeline entry.
- It accepts a booking after an RTO. We do not send one.
- An address update does not schedule a re-attempt.
- It rejects bad dates, 5-digit pincodes and unserviceable pincodes, but not a pincode from the wrong city.
- After an opt-out, a booking is refused with 409.

## Data

| Table | Holds |
|---|---|
| `conversations` | Order details, the decision so far, language, status |
| `messages` | Every message, in order |
| `tms_writes` | Each write, its key, and whether it is pending, ok, rejected or replaced |
| `events` | The shipment timeline, without personal data |
| `opt_outs` | A keyed hash of the phone number, never the number |

Conversation status: `waiting`, `resolved`, `closed`, `needs_desk`, `human` (the desk is talking, the agent is silent), `opted_out`.
