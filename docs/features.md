# Each feature, and how far it is

The short list is in the [README](../README.md#feature-status). M, G and Bonus are the brief's own names.

| | Feature | Status |
|---|---|---|
| M1 | Discovery note | Done |
| M2 | TMS client: retries, rate limit, pagination, idempotent writes | Done. It looks at the parcel before a change is sent for the first time, asks before every new try whether the change is still wanted, and believes only an answer that shows it. Lost, refused and expired writes are cleared up by asking the TMS what it has. Near the limit it asks less, and spreads the last requests of a minute |
| M3 | Conversation agent, four languages, one reminder | Done. It knows a polite question from a wish, a day that does not suit from one that does, and a parcel that was already received. What a customer refused is not offered again. A question about returning is answered and returns nothing. "Only the pincode is wrong" keeps the street that the TMS has, and "to my office" asks for that address. "Leave it with the guard", "call me before you come" and "bring change for 500" reach the courier as a note, or through a person if it is booked already. "He never gave my change back" goes to a person at once. Who asks for Hindi, Tamil or English gets it. One reminder after an hour of silence, at any point of the chat; still silent, and the desk gets it |
| M4 | Write-back and timeline | Done; timeline shown in the console |
| M5 | Ops console, human takeover, metrics | Done; the dashboard has charts where a click shows the cases behind it, each in a few sentences with the next step. In the queue, the longest-waiting case is on top, with the reason a person is needed, whose case it is, and how much time is left. A case belongs to one person at a time, with notes, urgency and how it ended. The desk can book, return, correct an address or switch to online payment for the customer. Logins can have a role, and an audit log keeps who did what. A **System** page shows the TMS, the AI, webhooks and waiting writes. Several cases can be given at once, and a customer found by phone number without storing it. Dashboard with what waits now, and results by reason, language, brand, city, pincode and days, light and dark themes, works on desktop, tablet and phone. Every action shows when it is running, slow, failed or done |
| M6 | Safety: masking, no promises, STOP | Done. STOP, also in the customer's own words, ends every chat with that phone number and holds back every change that is not sent yet. The customer's name, phone and address are hidden from the AI, and a message that may hold an address, a spoken number, someone's name, an illness or orders to a machine is not sent to it. TMS keys are stored encrypted. [What this cannot catch](../ARCHITECTURE.md#the-ai-that-reads-unclear-messages) |
| | Our own small reader for messages the rules cannot understand | Done, and **on** on the live site. No key, no cost, and no message leaves the server |
| | AI model for the same messages | Built, and measured with a Claude agent in place of the model. **Off on the live site** until a key with credit is set; `/ready` says which. Our own reader then steps in only when the model gives no answer |
| | Polling the NDR feed, customer web chat | Done. When the TMS has confirmed a booking, a ticket with the day appears above the chat, and only then |
| | Front page with a 3D scene, where a visitor can answer the agent | Done. It is off in production. Without WebGL it shows a picture, and with "reduce motion" nothing moves by itself |
| | WhatsApp: signed webhooks, templates, buttons, delivery states, STOP | Built, and tested against a pretend WhatsApp only. **Off on the live site:** it needs Dellivery's verified business account. [Switching it on](whatsapp.md) |
| | Contacted within 30 minutes, measured from the failed attempt | Done, on the dashboard. The sandbox's old failures from before we started are left out |
| | Alerts to the team's chat | Built: each problem is told once, and once more when it is over. Off until `ALERT_URL` is set |
| | Webhooks from the TMS | Done, beside the polling, because the TMS drops some. It signs nothing today, so nothing in one is believed: we ask the TMS |
| | Customer's chat link | Done: a random key, stored as a hash, for 7 days; the desk can end it |
| | Deleting a customer | Done: after 90 days by itself, or at once by an admin |
| | A change the TMS does not confirm for 24 hours | Done: the desk gets the case, and can try again with the same key |
| | Somebody moves, cancels or returns our booking in the TMS | Done: the customer no longer sees the old day, and the desk gets the case. Tested with a pretend TMS, because the sandbox cannot do it. A parcel returned or delivered meanwhile is not booked: we look first |
| | Stopping the agent without a restart; serious incidents, or a broken TMS or WhatsApp, stop it by themselves | Done, under **System**. The public login cannot do it |
| | Consent to WhatsApp: recorded with place and day, taken back, and needed before the first message | Done. The brand has to supply it |
| | A production server contacts nobody until nine points are there | Done; the list is under **System** |
| | The pilot day by day, and yesterday's figures in the team's chat each morning | Done. No chat is connected to the demo |
| | Encrypted, checked backups, and an alert when there is none | The command is done, and restored from on every push. **No machine runs it at night yet** |
| | Signing out ends the session on the server; a one-time code from the phone | Done. In production every admin needs the code |
| | Results by courier | **Blocked**: the TMS does not say which courier had the parcel |
| | A mode for production that refuses unsafe settings | Done: `APP_ENV=production`, with [a blueprint](../render.production.yaml). The live demo is `demo`; **no production server has run yet** |
| | What became of each parcel: booked, out for delivery, delivered, failed again, sent back | Done, with who told us and when; apart from the state of the chat. **"Out for delivery" and "delivered" are our guess of the TMS's words:** the sandbox never shows them |
| G1 | Scoring on the 300 samples, cost per rescued shipment | Done. Rs 1.23 per rescue on the samples, Rs 5.01 with desk time. [How it changes with the reply rate](cost.md) |
| G2 | Settings per brand: tone, languages, what the agent may do, and the brand's own business rules | Done; the **Brands** page in the console, where brands are also added and removed. A rule can be tried before it is saved, and the system prompt can be read there. To see it, edit Wakefit (the sandbox's test brand), then use **Try as a customer** |
| Bonus | Pincode serviceability check, Hindi and Tamil script | Done |
| Bonus | Voice call to customers who do not reply | Not built: it needs a paid telephony account. After one unanswered reminder the desk gets the case, and can call |
| | Deployment | Live on Render, with the database on Neon. [Steps](deployment.md), [running it](operations.md) |
