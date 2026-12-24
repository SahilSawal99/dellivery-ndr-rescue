# What was tested against the real thing, and what was not

A pretend service proves that our code does what we think the real one needs. It does not prove that we understood the real one. So we keep four things apart:

| | What it means | TMS | WhatsApp | AI model |
|---|---|---|---|---|
| 1. **Automated simulation** | Our tests, with a service we wrote ourselves | Passed | Passed | Passed |
| 2. **Contract** | The real service's own examples, or its sandbox | **Passed: the real sandbox**, 17 of 17 | Passed: the examples in Meta's documentation | Not possible without credit |
| 3. **Real service** | The one that real customers would use | **Blocked** | **Blocked** | **Blocked** |
| 4. **Pilot with real customers** | | **Never** | **Never** | **Never** |

| Outside service | Tested against the real one? | What is proven | What is not |
|---|---|---|---|
| **Dellivery TMS, the sandbox** | **Yes** | Reading failures, booking, return, address, online payment, STOP, one booking for one wish, what it refuses, its webhooks arriving (seen on the live site on 23 December) | The production TMS: no access. Whether it behaves like the sandbox is for Karan's team to say |
| **Somebody changes our booking in the TMS** | **No: pretend** | We notice it, with or without a webhook, and the customer no longer sees the old day | The sandbox has no address to move or cancel a booking, so we never saw it happen |
| **A real browser** | **Yes: Chromium** | Tests click through the console and the customer's chat, with a pretend TMS | Safari, Firefox, and old phones |
| **Delivery results from the TMS** | **No: fixtures** | We ask, store the answer with its source and time, and count a delivery only then | The sandbox never reports "out for delivery" or "delivered". The words we listen for are our guess |
| **WhatsApp (Meta)** | **No: pretend** | We read the examples in Meta's documentation of 24 December 2026 correctly | Everything about the real one: approval of the templates, delivery, its limits |
| **The AI model (OpenRouter)** | **No: pretend** | The limits around it | How well it reads. The account has no credit, so it answers 402 |
| **PostgreSQL** | **Yes** | All tests, three servers at once, restore from a backup | Neon under a real load |

## The runs

| Run | TMS | WhatsApp | Result, 24 Dec 2026 |
|---|---|---|---|
| `python -m evals.tms_contract` | **Real sandbox** | None | 17 of 17. What our pretend TMS assumes, asked of the real one |
| `python -m evals.pilot --sandbox` | **Real sandbox** | Pretend | The flow in four languages, as far as the booking: 4 of 4 |
| `python -m evals.live_check URL` | **Real sandbox** | None, web chat | 8 of 8 conversations, three times. One earlier run was cut off by an error of the host: [pilot-readiness.md](pilot-readiness.md#seen-on-the-live-site-24-december-2026) |
| `python -m evals.pilot` | Pretend | Pretend | The flow in four languages, as far as a delivery (**fixture**): 4 of 4. Things that go wrong: 11 of 11 |
| `python -m evals.cluster` | Pretend, on PostgreSQL | None | Three servers, one killed: each parcel booked once |
| `python -m evals.restore_drill` | Pretend, on PostgreSQL | None | From an encrypted backup every row came back; nothing booked twice, no STOP forgotten |
| `python -m evals.whatsapp_live` | None | **Real**, once there are credentials | **BLOCKED**, nothing was sent |

## The pilot run, step by step

Failed delivery, webhook, message on WhatsApp, answer in the customer's language, wish understood, checked, yes, **one** booking in the TMS, no delivery counted yet, delivery reported, delivery counted.

Then what goes wrong: no answer, STOP, a change of mind, an address the courier does not serve, messages nobody understands, the TMS down, its answer lost, WhatsApp down, its answer lost, the server killed halfway, and the same news and messages several times.

The contract check found one fault, now fixed: the TMS accepts a booking for a parcel that is already going back, so we look at the parcel first.

The pilot run found another, also fixed: a customer who had booked and wrote "make it morning" was asked for the day again.

## What to do when each is unblocked

- **Delivery results:** ask the TMS team for the exact words and one test parcel that is really delivered. The words are in `TMS_STATUS` in [core.py](../app/core.py). A word we do not know changes nothing, and is shown on the timeline.
- **WhatsApp:** [whatsapp.md](whatsapp.md), then `evals.whatsapp_live`, then the four checks by hand that it prints.
- **The AI model:** [ai-evaluation.md](ai-evaluation.md#what-only-a-live-run-can-show).
