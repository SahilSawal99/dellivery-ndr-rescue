# Running it

## Is it working?

| Look at | It tells you |
|---|---|
| `/health` | The server is up. Render restarts it when this fails |
| `/ready` | The database answers and no TMS write has been stuck for over an hour. Otherwise 503, with the reason. It also says whether the AI reader is on, off or paused, and whether new failures are being contacted (`outreach`: on, off, or limit reached). 503 too when none could be read for over an hour |
| [The uptime check](../.github/workflows/uptime.yml) | Asks the live `/ready`. GitHub emails the owner when it fails. We ask for it every hour, but GitHub's timer is not punctual: asked for every 3 hours, it came after 5 to 9. So that email can be hours late |
| The console, **System** | How the TMS, the AI, webhooks and waiting writes do, and what somebody should look at now. Each new alert is also written to the log as `ALERT:`. With `ALERT_URL`, it goes to the team's chat (below) |
| The console, **Dashboard** | **Needs a person** should not keep growing. Also how many were contacted, booked and delivered, and what each costs |

## Someone reports a problem

An error on screen ends with "Reference: 3f2a…". Search the Render log for it: every log line of that request has it as `request_id`. Logs never hold phone numbers, emails, keys, chat links or the text of database errors.

| Problem | What to do |
|---|---|
| Customers are told "not confirmed yet" | The TMS is slow or down. Nothing to do: saved writes are retried with the same key. Do **not** book again by hand |
| `/ready` says writes are stuck | Look in the log for `TMS write ... not confirmed`. If the TMS is back and they stay, ask the TMS team about those AWBs |
| `/ready` says the database does not answer | Check Neon's status and its monthly hours |
| A bad version went live | Render, Events, **Rollback** to the one before. [What to know first](deployment.md#going-back-to-an-earlier-version) |
| The server does not start, "set up for production and does not start like this" | The log lists each setting that is not safe for real customers. [What they are](deployment.md#demo-or-production) |
| **System** shows something under "Given up" | The TMS did not answer for 24 hours, or a webhook failed again and again. Each has a case at the desk. If the TMS is back, choose **Try again**: it uses the same key, so nothing is booked twice. Or set it aside |
| The System page says webhooks could not be worked on | Nothing is lost: polling finds those parcels. Search the log for `webhook` |
| A customer's booking was wrong, or something else serious went wrong | Open the conversation, **Something went wrong**. A serious one stops the agent at once ([below](#stopping-the-agent)) |
| "The agent is paused" | Somebody paused it, or a serious problem did. **System** says who and why |
| "Our own server had unexpected errors" | Search the log for `request failed`. The customer or colleague saw a reference number |
| "Moved", "Cancelled" or "Returned by somebody else in the TMS" on a timeline | Somebody changed it in the TMS, not here. The desk has the case: ask the customer what is right |
| A server died while booking | Nothing to do. Its locks end by themselves, and another server, or the same one after its restart, finishes the write with the same key |
| A password leaked | Change `OPS_PASSWORD` or `OPS_USERS` on Render. Everyone using the old one is signed out |
| `/ready` says the AI reader is paused | Customers still get answers, from the rules and our own reader. Search the log for `AI reading failed`: 401 is a wrong key, 402 no credit, 403 the key's limit, 503 no provider that stores nothing. It tries again by itself every 5 minutes |
| `/ready` says `limit reached` | `MAX_AUTO_CONTACTS` customers have been written to. That protects a demo; raise it for a pilot |
| A message says "not delivered", or "not sure it was sent" | WhatsApp could not reach them, or its answer got lost. The desk has the first kind of case already: phone them. For the second, look whether they answered before you write again |
| "WhatsApp fails often" | Most often the token has ended. Make a permanent one: [whatsapp.md](whatsapp.md) |
| The AI misunderstands people | Nothing is booked without their yes, and the timeline shows what it read. "Read by AI" is the AI model; `AI_READINGS_PER_DAY=0` switches it off. "Read by our own reader" is the one inside the server: [teach it](#teaching-our-own-reader) |
| Customers keep asking something the agent cannot answer | Add a business rule on the **Brands** page (below) |
| The agent says something wrong | Take over in the console. Add the customer's words to `tests/test_wording.py`, then fix the rule |

## Stopping the agent

**System**, then **Pause the agent**. For admins, and not for the public demo login. It works at once, on every server, and stays after a restart.

| Goes on | Stops |
|---|---|
| STOP is obeyed. Changes the TMS has not confirmed are cleared up. The desk can do everything | New contacts, reminders, and the agent's answers. Who writes is told once that a person will come |

**When something went wrong with a customer**, choose **Something went wrong** in their conversation. These incidents stop the agent by themselves: a booking they did not want, a parcel booked twice, somebody saw data that was not theirs, something nobody had allowed, a wrong message or one after STOP, and a TMS or WhatsApp that did not do what it had confirmed. A complaint does not.

**The server also stops it by itself** when `AUTO_STOP` is on (always in production, not in the public demo): more than half of the calls to the TMS or WhatsApp failed in the last hour, 3 changes given up in a day, or 3 customers' messages that could not be answered. **System** says which. It looks every 10 minutes. After somebody let the agent go on, it waits an hour before it may stop it again.

To go on, an admin closes each serious incident with what was found, then chooses **Let the agent go on**. In **Tests**, incidents are only written down and stop nothing.

## Alerts in the team's chat

Make an "incoming webhook" in Slack, Google Chat or another chat that accepts `{"text": "..."}`, and set `ALERT_URL` to its address. Every 10 minutes the server looks for trouble: the TMS or WhatsApp failing often, changes stuck for an hour, customers waiting too long for a person. Each is told **once**, and once more when it is over. The audit log keeps both. Nothing about a customer is in them.

Every morning from 9, yesterday's figures of the pilot go there too: new, contacted, booked, delivered, failed again, returned, to a person, STOP, incidents, and how often the TMS and WhatsApp failed.

The address is a secret: whoever has it can write in your chat. And a server that is down cannot send an alert. The uptime check above can be hours late, so for a real pilot let a service outside ask `/ready` every few minutes.

## A brand's business rules

On the **Brands** page, choose **Edit**, then **Add a rule**.

1. **Words to look for:** one way of asking on each line, in each language that customers use: `size change`, `size chhota hai`, `साइज़ बदलना`. Short lines find more. Spelling mistakes are accepted.
2. **The agent answers:** the exact words. Add Hindi and Tamil under **The answer in other languages**, or everyone gets the English.
3. Tick **Then pass it to a person** when somebody has to do something about it.
4. Type a customer's question under **Try it before you save**, then **Save**. It counts from the next message.

The timeline says "Answered with a business rule" each time one is used.

## Teaching our own reader

1. Add messages to `evals/examples/<language>.txt`, one on each line: `meaning|day|slot|message`. **Never a real customer's name, number or address:** the files are public.
2. In a separate environment: `pip install scikit-learn==1.10.0`, then `python -m evals.train_reader`.
3. Run `python -m evals.unseen`, `python -m evals.unclear` and `pytest`. Keep the new version only if it does better. Never copy a message from those two tests into the examples: the test would then prove nothing.

A test fails if the examples have changed and the reader was not trained again.

## People

`OPS_USERS=fatima=a-long-password,asha:agent=another-long-one,ritu:viewer=a-third-long-one` gives each person a login and a role. The timeline then shows "by asha" beside what they did.

| Role | May |
|---|---|
| `viewer` | Read everything except the audit log |
| `agent` | Also take cases, write to customers, book, return, and give a case to somebody |
| `admin`, or no role | Also add, change and remove brands, read the audit log, and delete a customer's data |

`OPS_PASSWORD` is the shared login, with an admin's rights except deleting. With real customers, leave it empty. When somebody leaves, take them out of `OPS_USERS`: the restart signs them out. When a computer is lost, end that person's sessions at once under **System**, **Team**.

**A code from the phone:** `python -m app.auth fatima` prints a line for `OPS_TOTP` and one for an authenticator app. After a restart, fatima needs both the password and the code. Each code counts once. If the phone is lost, make a new secret. **In production every admin needs one**, or the server does not start. Give Render, Neon and GitHub access to two people at most, with two-step login.

## Cases for a person

A case comes to the desk with its reason, and should have a person within `DESK_SLA_MINUTES` (60, **our assumption**). The clock runs day and night. **Late** in the list shows the ones over it, **Mine** your own. Whoever takes over a case gets it; **Whose case** gives it to somebody else.

After **Take over**, the desk can book a day, return the order, correct the address or switch to online payment. Each goes to the TMS first, and the customer is told only what the TMS confirmed. A new address alone brings no parcel, so book a day after it.

- **Somebody else has it:** the console says who, and asks before you take it from them. Only the one who has a case can answer in it.
- **Several at once:** tick them in the list and give them to one person. Those that cannot be given are named.
- **A customer calls:** type the full phone number into the search. The number is not stored or logged.
- **Notes** are for colleagues. The customer and the AI never see them.
- **Urgent** cases come first, then the longest waiting. The agent marks some by itself: a customer who asked for a person, says they have paid, or waits for a change that the TMS refused. You can change it.
- **How it ended** has to be chosen when you finish a case. It feeds the dashboard.

**All figures, and how we know them**, on the dashboard, says for each number whether the TMS, WhatsApp or only we say so.

**Contacted within 30 minutes** on the dashboard runs from the failed attempt, as the TMS gives it, to our first message. On WhatsApp that is when it was sent. Failures from before this app was switched on are left out.

## Adding and removing a brand

**Brands**, then **Add a brand**: write the name exactly as the TMS does. **Remove** stops new contacts for that brand; open chats are finished. A brand that had customers keeps its settings and can be added back.

## Personal data

| What | Kept | Then |
|---|---|---|
| Messages, name, address, the TMS key of a chat | `RETENTION_DAYS` (90) after the last activity | Deleted. Reason, times and outcome stay, so the figures do not change |
| Phone number | Never stored, only a keyed hash | |
| STOP | For ever, as that hash | |
| Consent to WhatsApp | Until the customer takes it back or is deleted, as that hash, with place and day | Deleted |
| Webhooks | 90 days, only the parcel's number | Deleted |
| WhatsApp messages in our inbox | `QUEUE_RETENTION_DAYS` (10). The text goes as soon as it is answered | Deleted |
| A customer's chat link | `CHAT_LINK_DAYS` (7), or until **End all links** | Opens nothing |
| Audit log | `AUDIT_RETENTION_DAYS` (365). It never holds what a customer said | Deleted |
| Backups | 30 days (below) | Deleted |

**A customer asks to be deleted:** an admin opens the conversation and chooses **Delete personal data**. It works at once and the audit log keeps that it was done. Then write the AWB in a list outside this system: a restored backup would bring the data back, and it must be deleted again. The public demo login cannot delete.

**Do not change `APP_SECRET`** once real customers have opted out: their hashes would no longer match.

With the AI reader on, unclear messages leave this server, with the customer's name, street, phone, email and UPI ID hidden. The providers may not store them. [What it sees, and what hiding cannot catch](../ARCHITECTURE.md#the-ai-that-reads-unclear-messages).

## The keys that lock the TMS keys

Set `CREDENTIAL_KEYS` before real customers: `2027=` and the output of `openssl rand -base64 32`. Without it, the master key is made from `APP_SECRET`. **Keep a copy in the company's password manager, never beside the backups.** Without it, the stored TMS keys cannot be opened by anyone.

To change it, once a year or when it may have leaked:

1. Put the new one in front: `CREDENTIAL_KEYS=2028=<new>,2027=<old>`. Restart. The server locks every stored key with the new one, and the audit log says how many.
2. Take the old one out and restart.

If a **TMS key** itself leaked, ask the TMS team for a new one and change `TMS_API_KEY`.

## Backups

Neon's free plan can go back 6 hours. That is enough for this demo, not for real customers. For those, every night, from a machine that is **not** the server and in another account than the database:

```bash
# once: openssl rand -base64 32      This is BACKUP_KEY. Without it no backup opens. Keep a copy in the password manager
30 21 * * *  cd /srv/ndr && set -a && . ./backup.env && set +a && .venv/bin/python -m app.backup      # 3 at night in India, on a clock in UTC
```

`backup.env` holds `DATABASE_URL`, `BACKUP_KEY`, `BACKUP_DIR`, `BACKUP_KEEP_DAYS` (30) and `ALERT_URL`, and is readable for that user only. The machine needs `pg_dump` of the server's version or newer.

- **What it does:** saves the database, encrypts it, reads the file back from the disk, opens it, and looks whether every table is in it. Only then does it count, and only then are backups older than `BACKUP_KEEP_DAYS` deleted.
- **When it fails:** it ends with an error, tells the team's chat, and deletes nothing. If the machine itself is down, the server notices: in production, **System** and the team's chat say so when no backup was made for a day and a half.
- **Where they are:** copy `BACKUP_DIR` to a second place that the machine cannot delete from. The files are encrypted, but the key must not lie beside them.
- **Not set up for the demo**, and no machine has run it at night yet.

### When the database is lost

1. **Stop the server** (Render, **Suspend**). It must not write to anybody yet.
2. Open the newest backup, with `BACKUP_KEY` set: `python -m app.backup open ndr-….backup > ndr.dump`. Restore it into a new, empty database: `pg_restore --no-owner --exit-on-error --dbname "$NEW_DATABASE_URL" ndr.dump`. Then delete `ndr.dump`: it is not encrypted.
3. Set `DATABASE_URL` to the new one. `APP_SECRET` and `CREDENTIAL_KEYS` must be the old ones.
4. **`python -m app.after_restore 14`**, with the server's settings. The backup does not know the last bookings and STOPs, but the TMS does. This asks it about every chat of the last 14 days. It takes about 2 seconds for each. If it says that some got no answer, run it again.
5. Delete again whoever asked to be deleted since the backup.
6. Start the server, and look at **Needs a person**: chats that changed after the backup are there.

What is still lost: the messages since the backup, changes to brands, and part of a STOP: if that chat began after the backup, the TMS remembers it for that parcel only, not for the customer's other parcels.

`python -m evals.restore_drill` does all this with a throwaway database, from the backup command to the restored server, and checks the result. **Do it by hand every three months** with the newest real backup, into an empty database that you delete afterwards: a backup nobody has restored is a hope. It runs on every push.

## Changing the tables

```bash
alembic revision --autogenerate -m "what changed"   # then read what it wrote
```

Give a new column a `server_default`, and take nothing away that the version before still uses: after a rollback, that version runs on these tables. The server applies it when it starts. The checks on GitHub prove that every migration goes up, matches the code, and comes back down.

## Updating dependencies

Edit `requirements.in`, then:

```bash
docker run --rm -v "$PWD":/app -w /app python:3.13-slim sh -c "pip -q install -r requirements.in && pip freeze > requirements.txt"
```

## Limits to know about

- **More servers.** Start more containers with the same settings; nothing else is needed. The free plan has one.
- **The TMS allows 30 requests a minute.** That, not this server, limits how many customers can be handled at once.
