# Security and privacy checklist

24 December 2026. **Yes** means a test proves it, and the test is named. **Dellivery** means that only Dellivery can do it.

## A customer's data

| | Done? | How, and where it is tested |
|---|---|---|
| The phone number is never stored | Yes | Only a keyed hash; a test looks through every table (`test_links_and_deletion`). A number that customers type into the chat is kept with their message, and deleted with it |
| Data is deleted after a set time | Yes | Chats after 90 days, WhatsApp messages waiting in the queue after 10, the audit log after a year (`test_links_and_deletion`) |
| One customer can be deleted at once | Yes | An admin's **Delete personal data**: all chats of that person, the text of the messages, name, address, notes, links, and what waits in the WhatsApp queue. Refused while a change is not confirmed by the TMS (`test_links_and_deletion`) |
| What stays afterwards | Yes | Parcel number, brand, item, amount, city, reason, times and outcome. And the hash of a number that said STOP: without it we would write to them again |
| Deleted from backups | By hand | Backups are encrypted and end after 30 days (`test_backup`). After a restore, delete again whoever is on your list ([how](operations.md#personal-data)) |
| The AI model sees no personal details | Mostly | Names, numbers, addresses are hidden or the message is not sent (`test_reader`). [What this cannot catch](../ARCHITECTURE.md#the-ai-that-reads-unclear-messages) |
| Logs hold no chat links, and nothing a customer wrote | Yes | `test_production` |
| Nobody is written to on WhatsApp without a recorded yes | Yes | With its place and day, as a hash. Without one the desk gets the case (`test_pilot_safety`) |
| Asking the customer for that yes | **Dellivery** | Each brand's checkout has to ask |
| Agreement with the AI provider, Meta, Render and Neon | **Dellivery** | Legal has to approve them before real customers |

## A customer's chat link

| | Done? | |
|---|---|---|
| Cannot be guessed, and is not the chat's number | Yes | A random key of its own; only its hash is stored |
| Not in server logs or in the address sent to other sites | Yes | It stands after `#`, which browsers do not send. The page passes it in a header |
| Ends by itself, and can be ended | Yes | After 7 days, or with **End all links** in the console |
| Guessing is stopped | Yes | 20 wrong keys in 5 minutes from one address, then a pause |

All in `test_links_and_deletion`. Whoever has the link can still read and answer the chat: send it only to the customer.

## What the agent may do

| | Done? | |
|---|---|---|
| Nothing is written without a clear yes | Yes | `test_confirming`; and for every reading an AI could give, `test_reader` |
| "Ignore your instructions" does nothing | Yes | Such a message is not sent to an AI, and no answer of an AI can write (`test_safety`). 16 of 16 in the held-out test |
| No promise of money | Yes | Fixed sentences. A brand's own rule that promises money is refused, for the usual words (`test_business_rules`) |
| STOP is for every parcel and for ever | Yes | `test_conversations`, `test_whatsapp`, and the pilot run |
| One wish, one booking | Yes | `test_many_servers`, `evals.cluster` |

## The console and the server

| | Done? | |
|---|---|---|
| The front page's try-out can do no harm | Yes | It stores nothing, calls neither the TMS nor an AI, takes 30 messages a minute from one address, and does not exist in production (`test_front_page`) |
| Production does not start with the demo's settings | Yes | With `APP_ENV=production`: a shared password, an admin without a one-time code, a weak secret, WhatsApp without consent, open test hooks, made-up data, SQLite. CI starts the container both ways |
| Everyone has their own login and role | Yes | `OPS_USERS`; the role is checked on the server (`test_desk_work`) |
| A stolen cookie can be made worthless | Yes | Signing out ends the session on the server, and **Sign out everywhere** ends all of a person's. It counts on every server (`test_security`) |
| A second step at sign-in | Yes | A one-time code from an app (RFC 6238), for whoever is in `OPS_TOTP`. Each counts once, and guessing is stopped (`test_security`). **Production does not start without it for every admin** (`test_production_mode`). Agents and viewers may have one too |
| Passwords and codes cannot be guessed | Yes | 10 wrong tries in 5 minutes from one address, 300 from all (`test_security`) |
| A new address of the console cannot be forgotten | Yes | A test takes the list from the server and asks each without signing in (`test_security`) |
| Errors give nothing away | Yes | A reference number, no text from inside (`test_security`, `test_operations`) |
| A phone number is in no address and no log | Yes | The search sends it once, in the body, and gets a keyed hash back (`test_security`, and in a real browser) |
| Who did what is kept | Yes | The audit log. Notes and messages are not copied into it |
| Another site cannot act in a signed-in person's name | Yes | The cookie is `SameSite`, and changes from another site are refused (`test_production_mode`) |
| Webhooks are checked | Partly | WhatsApp: signature. **The TMS signs nothing today**, so nothing in its webhooks is believed; we ask the TMS |
| TMS keys are encrypted | Yes | With a master key that is not in the database (`test_vault`) |
| No secrets in the code or its history | Yes | CI scans every commit |
| Backups are encrypted | Yes | AES-256 with a key of their own; the restore on every push checks that another key does not open them (`test_backup`, `evals.restore_drill`) |
| The agent stops when what it needs is broken | Yes | `test_pilot_safety` |
| Known vulnerabilities | Yes | CI checks what we ship on each push |
| Accounts of the company | **No** | Logins are a setting on the server. A large desk should put its single sign-on in front |
| A test by an outside security firm | **No** | Only Claude agents have reviewed it |

## What an outside tester should try

Nobody independent has attacked it, and nothing here is a certificate. Claude wrote the code, the security tests, and reviewed both. **Before real customers, a security firm should test it.** What to prepare, what to try and what we already know: [penetration-test.md](penetration-test.md).

## The public demo is different, on purpose

The live site runs with `APP_ENV=demo`: its console password is public, and the contest's test hooks are open. It holds only the sandbox's made-up customers. **Never connect real customers to it.** Set up a second one with `APP_ENV=production`.

## Before the first real customer

- [ ] Its own server and database, with `APP_ENV=production`
- [ ] `APP_SECRET` and `CREDENTIAL_KEYS` in the password manager
- [ ] A test by an outside security firm, and its findings fixed
- [ ] A login for each person, a code from the phone for each admin, and at most two people with access to Render, Neon and GitHub, with two-step login
- [ ] [Nightly backups](operations.md#backups), and one restore done by whoever will be on call
- [ ] `ALERT_URL` set, and somebody who reads it
- [ ] Legal has approved WhatsApp and the AI provider, or both stay off
