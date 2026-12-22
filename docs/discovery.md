# Discovery note: NDR rescue on chat

Sources: the client brief, the kick-off call, 2,000 NDR events, 300 sample conversations, and testing the TMS sandbox. Anything we assumed is marked **(assumption)**.

## Who it is for

| User | What they need |
|---|---|
| Customer whose delivery failed | Fix it in a minute, in their own language, without a phone call |
| NDR desk, 40 people, led by Fatima | See every conversation, step in, and get only the cases that need a person |
| Head of last-mile operations, Ritu | How many shipments were rescued, and what each rescue costs |
| Courier | One correct booking. A double booking gets them penalised |
| Brand | Fewer returns, and no promises made in its name |

## Today

A failed attempt goes into a spreadsheet and the desk phones the customer. They reach about 35%, usually after the courier has already marked the parcel for return. Each return costs the brand Rs 150 to 200.

What the 2,000 events show:

- **Why deliveries fail:** customer not reachable 38%, address problem 23%, asked for a later date 14%, refused 13%, cash not ready 12%.
- **Half (51%) are already on their second attempt**, so there is little room for another failure.
- **31% have no preferred language on file.** We open in English, say other languages work, and switch to whatever the customer writes.

## What success means

| Metric | Today | Pilot target (4 weeks) | How we measure it |
|---|---|---|---|
| RTO rate, pilot brands | 31% | below 24% | Returned / shipped, against brands not in the pilot |
| Re-attempt success | not given; ask Karan | above 70% | Delivered / re-attempts we booked |
| Median time to resolve | not given | under 2 hours | First message to outcome accepted by the TMS |
| Contacted within 30 minutes | not measured | every NDR | Failed attempt to first message |
| Cost per rescued shipment | about Rs 144 ([our estimate](cost.md)) | under Rs 10, before desk time | Messages, AI and hosting / shipments delivered after we stepped in. Desk time is shown beside it |

A shipment is truly **rescued** only when it is delivered. The sandbox does not report deliveries, so the console counts a rescue when the TMS has accepted our re-attempt and the parcel was not returned. That is an upper limit on the real figure, and the console says so.

**Week 1 of a real rollout:** reply rate by language, wrong bookings (target zero), opt-out rate, share handed to the desk, and a person reading 50 conversations a day.

## In scope

One conversation per failed delivery that ends in a new slot, a corrected address, online payment, a return, an opt-out, or a hand-over to the desk. One reminder. Results written to the TMS. A timeline per shipment. A console for the desk.

## Not in scope, and why

- **Refunds, discounts, compensation.** The client ruled them out.
- **Real WhatsApp.** It needs business verification and approved message templates. The pilot uses a web chat behind the same interface.
- **Changing a delivery that has been returned.** The TMS allows it, but the parcel may be on its way back, so a person decides.
- **Predicting failures before they happen.** Worth doing, but it needs history we do not have.

## Risks

| Risk | What we do about it |
|---|---|
| **A double booking.** A write can succeed and its response be lost | Every write is saved with its own idempotency key before it is sent, and retried with that key |
| **A changed mind is silently ignored.** The TMS answers 200 to a reused key but keeps the old slot (we tested this) | Each new decision gets a new key |
| **The TMS is slow or down.** 30 requests a minute, random 500s | Rate limiter, retries, and a background job. The customer is told "not confirmed yet", never "done" |
| **Polling speed.** 2,000 open events take 40 pages, over a minute of the limit | Poll steadily, and use the webhook as a hint because it drops events |
| **Wrong pincodes.** The TMS accepts a Bengaluru pincode for a Pune address (we tested this) | Check length, serviceability and city, then read it back to the customer |
| **Messaging someone who said STOP** | Blocked by phone number, across all their parcels, in our system as well as the TMS |
| **Personal data reaching an AI provider** | Our own rules read every message first. Only unclear ones go to an AI model, with the customer's name, phone and address hidden, to companies that store nothing. A message that may hold an address never goes. It can be switched off |
| **Language mistakes** | Everything is confirmed before it is written. Native speakers should review the Hindi and Tamil wording before launch |

## Questions for the client

1. What hours are morning, afternoon and evening? We use up to 12:00, 16:00 and 20:00 **(assumption)**.
2. After an address is corrected, should we also book a slot? The TMS does not do it by itself, so we ask the customer for a day **(assumption)**.
3. Which hours may we message customers? "Within 30 minutes" would mean night messages for late failures.
4. Can the TMS tell us when a re-attempt is delivered? Without it we cannot prove a rescue.
5. May unclear messages go to an outside AI provider, with the customer's details hidden? If not, we leave it off and more of them go to the desk.
