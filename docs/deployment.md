# Deployment

One container and one PostgreSQL database. More containers can run beside it with the same settings: the locks and limits are in the database.

## Settings

The main ones. [.env.example](../.env.example) explains **every** setting, and a test fails if one is missing there.

| Variable | Value |
|---|---|
| `DATABASE_URL` | From the database. `postgres://` and `postgresql://` both work |
| `TMS_API_KEY` | From `POST /v1/sandbox/tenants` on the TMS sandbox |
| `APP_ENV` | `demo` for the public demo, `production` for real customers. See below |
| `APP_SECRET` | A long random string: `openssl rand -hex 32` |
| `OPS_PASSWORD` | `ndr-desk-demo`, the public demo login in the README |
| `OPS_USERS`, `RETENTION_DAYS` | Optional. A login for each person, and when old personal data is deleted; see [operations.md](operations.md) |
| `CREDENTIAL_KEYS` | Optional for a demo, needed for real customers: locks the stored TMS keys. See [operations.md](operations.md#the-keys-that-lock-the-tms-keys) |
| `OPS_TOTP` | A one-time code from the phone. Production does not start without it for every admin. `python -m app.auth fatima` makes the secret |
| `AUTO_STOP` | On by itself in production: the server pauses the agent when the TMS or WhatsApp breaks down. See [operations.md](operations.md#stopping-the-agent) |
| `BACKUP_...` | Only on the machine that makes the backups. See [operations.md](operations.md#backups) |
| `PILOT_BRAND`, `PILOT_BASELINE_PERCENT` | Only for a pilot with real customers; see [pilot-readiness.md](pilot-readiness.md#how-we-would-start) |
| `TMS_WEBHOOK_SECRET` | Only when the TMS can sign its webhooks |
| `DESK_SLA_MINUTES`, `SAMPLE_DATA` | Optional. When a waiting case is late, and the made-up customers of the demo |
| `EVAL_HOOKS_ENABLED` | `true`, so the contest's tests can reach the hooks |
| `MESSAGE_PRICE_RS`, `DESK_MINUTE_RS`, `DESK_MINUTES_PER_CASE` | Optional. Prices for the "Cost per rescue" figure; see [cost.md](cost.md) |
| `SLEEPY_DATABASE` | `true` with Neon, `false` with a database that is always on |
| `WHATSAPP_...` | Optional: WhatsApp beside the web chat. All steps: [whatsapp.md](whatsapp.md) |
| `ALERT_URL` | Optional: tells the team's chat what is wrong. See [operations.md](operations.md#alerts-in-the-teams-chat) |
| `OPENROUTER_API_KEY` | Optional: lets an AI read the messages our rules cannot. See below |

## Demo or production

The public demo runs with `APP_ENV=demo`: a shared password that everybody may know, and open test hooks. **Real customers need a second server and database, with `APP_ENV=production`.** That one does not start, and says why, if any of these is wrong:

| Must be so | Why |
|---|---|
| `DATABASE_URL` is PostgreSQL, `TMS_BASE_URL` begins with `https://` | |
| `APP_SECRET` has 32 or more characters, and `CREDENTIAL_KEYS` is set | They sign the logins and lock the TMS keys |
| `OPS_USERS` names each person, and `OPS_PASSWORD` is empty | So that it is known who did what |
| `OPS_TOTP` has a secret for every admin, and nobody has the demo's password | So that a stolen password alone opens nothing |
| `WHATSAPP_CONSENT_REQUIRED` is on, if WhatsApp is | Nobody is written to who has not agreed |
| `SAMPLE_DATA` is off | |
| `EVAL_HOOKS_ENABLED` is off | Anybody could start chats. `EVAL_HOOKS_IN_PRODUCTION=true` allows it on purpose |

There is no `/docs` page in production, and nobody can create test deliveries. If `APP_ENV` is not set, PostgreSQL means production, unless the password is the public one.

It starts, but **contacts nobody** until the list under **System** is complete: [the nine points](pilot-readiness.md#before-the-first-real-customer).

## Setting up production

**Not done yet.** Nobody has used this blueprint.

1. Create a new PostgreSQL database, in another project than the demo's. Never copy the demo's data into it.
2. In Render: **New**, **Blueprint**, this repository, and `render.production.yaml` as the file. It needs a paid plan: a free server sleeps.
3. Render asks for each secret. [.env.example](../.env.example) says how to make each. Keep `APP_SECRET`, `CREDENTIAL_KEYS` and `BACKUP_KEY` in the password manager.
4. If the server does not start, its log names the setting that is not safe.
5. Set up [the nightly backup](operations.md#backups), restore one into an empty database, and let a service outside of Render ask `/ready` every few minutes. The uptime check of this repository looks at the demo only, and [can be hours late](operations.md#is-it-working).
6. New versions do not go live by themselves here. Look at them on the demo first, make a backup, then choose **Manual Deploy**.

## Render and Neon (what we use: no card needed)

1. On [Neon](https://neon.com), create a free project **in Singapore**, the region `render.yaml` uses, and copy its connection string.
2. Open [this link](https://render.com/deploy?repo=https://github.com/SahilSawal99/dellivery-ndr-rescue). Render reads `render.yaml` and asks for `DATABASE_URL` and `TMS_API_KEY`.

Render deploys a new version only after the checks on GitHub pass. The server updates its own tables when it starts.

Three free-plan limits, and how we handle them:

- **Render sleeps after 15 quiet minutes and takes a minute to wake.** The server visits itself every 10 minutes: day and night until `KEEP_AWAKE_NIGHTS_UNTIL` (11 January, the results), then from 8 am to midnight in India until `KEEP_AWAKE_UNTIL` (31 January). After a night asleep, the [uptime check](../.github/workflows/uptime.yml) or the first visitor wakes it.
- **Render gives 750 free hours a month to the whole workspace.** When they run out, Render stops every service in it until the next month. January has 744 hours, so day and night all month would leave 6 for anything else. This way it uses about 584. After 31 January the link still works, with a slow first visit.
- **Neon allows about 400 waking hours a month.** `SLEEPY_DATABASE=true` slows the background jobs when nobody is using the app.

Do not use Render's own free database: it expires after 30 days.

## The AI reader (optional)

1. On [OpenRouter](https://openrouter.ai/settings/keys), create a key for this app only, with a credit limit of a dollar or two. A reading costs about Rs 0.01.
2. In Render, open the service, then **Environment**, and add `OPENROUTER_API_KEY`. It restarts by itself.
3. `/ready` should now say `"ai_reader":"on"`. Run the live check below: it includes a message only the AI can understand.

Remove the key, or set `AI_READINGS_PER_DAY=0`, to switch it off. `AI_MODEL` chooses another model. Never put the key in a file that is committed.

## Northflank (always on, but needs a card)

1. Create a project and add a **PostgreSQL** addon.
2. Add a **combined service** from this repo. Build type: Dockerfile. Port: 8000, public. Health check: `/health`.
3. Add the settings above, with `DATABASE_URL` linked to the addon and `SLEEPY_DATABASE` set to `false`.

## Going back to an earlier version

1. In Render, open the service, then **Events**, find the last good version, and choose **Rollback**. Customers' messages wait in the database meanwhile.
2. Look at `/ready`, then run the live check.
3. Fix it on GitHub. The next version that passes the checks goes live by itself.

An earlier version **starts on the newer tables**, and the log says so. It leaves them as they are, so the next version simply goes on. This holds for versions from 24 December 2026 on. To go back **further**, to one from before the chat links, first undo the tables from a computer with the newer code:

```bash
DATABASE_URL=... alembic downgrade 0009     # deletes chat links, notes and priorities. Make a backup first
```

We tried both: the older version without this step stops with "Can't locate revision", and with it, it starts.

A rollback does not undo bookings. What the TMS has confirmed stays.

## Starting, stopping, and a slow database

- **Starting:** a missing or unsafe setting stops the server at once. The log names the setting and never its value.
- **Stopping:** the server ends the requests it has (12 seconds) and the background jobs (15 seconds), then closes the database. Whatever is cut off was saved before it was sent, so the next server finishes it with the same key.
- **The database:** 10 seconds to connect, 30 for one statement. After that the customer hears that something went wrong, and no request hangs for ever.

## Three places, kept apart

| | Database | TMS | Customers |
|---|---|---|---|
| Your computer (`development`) | SQLite file | Sandbox, your own key | Made up |
| The public site (`demo`) | Its own on Neon | Sandbox | Made up |
| Real customers (`production`) | **Its own, never the demo's** | Production | Real |

**Only the first two exist today.** What production refuses is tested, and CI starts a container with production's settings, but no production server has ever run.

## Check it

```bash
curl https://YOUR-URL/ready                       # {"status":"ready","database":"postgresql","ai_reader":"off"}
python -m evals.live_check https://YOUR-URL       # 8 conversations through the real TMS, 9 with the AI
```

In a real browser, on your own computer with a pretend TMS:

```bash
pip install -r requirements-browser.txt && playwright install chromium
pytest browser_tests
```
