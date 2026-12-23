# Discovery note: NDR rescue on chat

Sources: the client brief, the kick-off call, 2,000 NDR events, 300 sample conversations, and tests on the TMS sandbox. **(assumption)** marks what we assumed.

## Who it is for

- **Customer whose delivery failed:** fix it in a minute, in their own language, without a call.
- **NDR desk** (40 people, led by Fatima): see every chat, step in, and get only what needs a person.
- **Head of last-mile operations** (Ritu): how many were rescued, and what each one costs.
- **Courier:** one correct booking. A double booking gets them penalised.
- **Brand:** fewer returns, and no promises made in its name.

## Today

A failed attempt goes into a spreadsheet and the desk phones the customer. They reach about 35%, usually after the courier has marked the parcel for return. Each return costs the brand Rs 150 to 200. The 2,000 events show:

- **Why deliveries fail:** not reachable 38%, address problem 23%, asked for a later date 14%, refused 13%, cash not ready 12%.
- **51% are already on their second attempt**, so there is little room for another failure.
- **31% have no language on file.** We open in English and switch to whatever the customer writes.

## What success means

| Metric | Today | Pilot target, 4 weeks | How we measure it |
|---|---|---|---|
| RTO rate, pilot brands | 31% | below 24% | Returned / shipped, against other brands |
| Re-attempt success | not given | above 70% | Delivered / re-attempts we booked |
| Median time to resolve | not given | under 2 hours | First message to the TMS accepting the outcome |
| Contacted within 30 minutes | unknown | every NDR | Failed attempt to first message |
| Cost per rescue | about Rs 144 ([estimate](cost.md)) | under Rs 10, before desk time | Messages, AI and hosting / shipments rescued |

A shipment is **rescued** only when it is delivered. The console shows bookings and deliveries apart. The sandbox never reports a delivery, so we guessed the TMS's words for it **(assumption)**.

**Week 1 of a real rollout:** reply rate by language, wrong bookings (target zero), opt-outs, share handed to the desk, and a person reading 50 conversations a day.

## In scope, and built

One conversation per failed delivery, ending in a new slot, a corrected address, online payment, a return, an opt-out or a hand-over. One reminder. Write-back to the TMS, a timeline per shipment, and a console for the desk.

## Not in scope, and why

- **Refunds, discounts, compensation.** The client ruled them out.
- **Going live on WhatsApp.** It is built, but needs the client's verified account and approved templates. A web chat stands in for it.
- **Voice calls.** They need a paid telephony account. After one unanswered reminder the desk gets the case.
- **Changing a returned delivery.** The parcel may be on its way back, so a person decides.
- **Predicting failures.** It needs history we do not have.

## Risks

| Risk | What we do about it |
|---|---|
| **Double booking:** the answer to a write is lost | Each write has its own key, saved first and used again on a retry |
| **Changed mind ignored:** the TMS keeps the old slot for a reused key (tested) | Each new decision gets a new key |
| **TMS slow or down:** 30 requests a minute, random 500s | Rate limiter, retries, a background job. We say "not confirmed yet", never "done" |
| **Late contact:** 2,000 open events are 40 pages | Read the newest page every minute, the backlog slowly |
| **Wrong pincode:** a Bengaluru one is accepted for Pune (tested) | Check length, service and city, then read it back |
| **Messaging after STOP** | Blocked by phone number, across all their parcels |
| **Personal data at an AI provider** | Only messages our rules cannot read go there, with name, phone and address hidden. Nothing is stored |
| **Language mistakes** | Confirmed before it is written. Native speakers should check Hindi and Tamil before launch |

## Questions for the client

1. When do morning, afternoon and evening end? We use 12:00, 16:00 and 20:00 **(assumption)**.
2. Should a corrected address also book a slot? We ask the customer for a day **(assumption)**.
3. May we message at night? "Within 30 minutes" would mean that for late failures.
4. Does the TMS report `OUT_FOR_DELIVERY` and `DELIVERED`, and can it sign its webhooks? Without the first we cannot prove a rescue.
5. May unclear messages go to an outside AI provider? If not, our own weaker reader does it, and more of them go to the desk.
