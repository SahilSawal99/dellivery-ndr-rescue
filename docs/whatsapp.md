# Switching on WhatsApp

The agent can talk to customers on WhatsApp, through Meta's Cloud API. The same rules answer there as in the web chat.

**It has never talked to the real WhatsApp, and no test here has used Meta.** It was written from Meta's documentation and tested against a pretend one ([fake_whatsapp.py](../evals/fake_whatsapp.py), [test_whatsapp.py](../tests/test_whatsapp.py)) and the examples in that documentation ([test_contracts.py](../tests/test_contracts.py)). Start with your own phone (step 6) before any customer.

## What Dellivery has to do first

1. **A verified business account** at Meta, with a phone number that is not used in the WhatsApp app. Verification takes days, so start early.
2. **The customers' consent.** Meta wants people to have agreed to messages from this business. Each brand's checkout has to ask for it. The TMS does not tell us who agreed, so somebody enters it here (step 6).
3. **Approved templates.** Outside 24 hours after a customer's last message, WhatsApp accepts only texts it has approved. That includes our first message to everyone. `python -m app.whatsapp` prints all of them, in the form Meta asks for. Meta decides, and may ask for changes.

## Setting it up

4. Set these on the server, and restart. If one of the first four is missing, the server says so and does not start.

| Variable | What it is |
|---|---|
| `WHATSAPP_TOKEN` | A **permanent** token of a system user. The one on Meta's start page ends after a day |
| `WHATSAPP_PHONE_NUMBER_ID` | The number's id, not the number |
| `WHATSAPP_APP_SECRET` | From the app's basic settings. It proves that a webhook comes from Meta |
| `WHATSAPP_VERIFY_TOKEN` | Any long random text. You type the same one in step 5 |
| `WHATSAPP_TO` | Who may be written to: numbers with country code, separated by commas, or `everyone`. **Empty means nobody.** The sandbox's made-up numbers may belong to real people |

| `WHATSAPP_CONSENT_REQUIRED` | `true`, also when it is not set. Only people whose yes is recorded are written to. Production does not start without it |

5. In Meta's app, set the webhook to `https://YOUR-URL/api/webhooks/whatsapp` with that verify token, and subscribe to `messages`.
6. Put only **your own number** in `WHATSAPP_TO`, and record its consent: **System**, **Record consents**, with where and on which day the person agreed. Up to 500 numbers at once, for admins, and not for the public demo login. A new failed delivery with that number now arrives on your phone. Answer it, book a day, then write STOP. In the console the messages should say "arrived" or "read".
7. `python -m evals.whatsapp_live --server https://YOUR-URL` asks Meta about the number and the templates, and checks that your server takes only signed webhooks. It lists what is left to check by hand. Without the settings it says **BLOCKED**.
8. Only then `everyone`.

A customer whose number is not in `WHATSAPP_TO` gets the web chat, as before. One without a recorded yes gets nothing: the desk has the case, and can phone.

## What it does

| Situation | What happens |
|---|---|
| The first message, or more than 24 hours of silence | A template. Otherwise free text, with up to three buttons |
| A voice message or a photo | We ask for text. After three messages that got us no further, a person takes over |
| A place on the map | A person takes over at once |
| The same webhook twice, or late, or in the wrong order | Each message is stored once and answered once. Delivery states only move forward |
| A forged webhook | Refused: the signature is wrong |
| The number has no WhatsApp, or the customer blocked us | The desk gets the case at once, and can phone |
| WhatsApp is busy or down | Tried again for two hours, in the right order |
| Its answer got lost | "Not sure it was sent". **Not sent again:** Meta has no key that would stop a copy, and we do not spam. The message carries our own reference (`biz_opaque_callback_data` in Meta's documentation), so Meta's later news still tells us whether it arrived |
| News about a message comes before the answer to sending it | Found by the same reference, so nothing is lost |
| The server dies between two steps | The message and our answer are saved together, so it is either answered once or worked on again |
| A message fails again and again | The desk gets it, with the customer's words |
| STOP | Nothing more is sent to that number, for any parcel |

A consent is kept as a hash of the number, with its place and day. It can be taken back in the same window, and is deleted with the customer. STOP is stronger than any consent.

The customer's number is not stored. It comes with their message, and otherwise from the TMS.

The console shows **on WhatsApp** and the state of each message. **System** shows how many arrived. Prices are in [cost.md](cost.md).
