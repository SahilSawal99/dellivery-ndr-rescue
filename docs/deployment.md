# Deployment

One container and one PostgreSQL database. More containers can run beside it with the same settings: the locks and limits are in the database.

## Settings

| Variable | Value |
|---|---|
| `DATABASE_URL` | From the database. `postgres://` and `postgresql://` both work |
| `TMS_API_KEY` | From `POST /v1/sandbox/tenants` on the TMS sandbox |
| `APP_SECRET` | A long random string: `openssl rand -hex 32` |
| `OPS_PASSWORD` | `ndr-desk-demo`, the public demo login in the README |
| `OPS_USERS`, `RETENTION_DAYS` | Optional. A login for each person, and when old personal data is deleted; see [operations.md](operations.md) |
| `CREDENTIAL_KEYS` | Optional for a demo, needed for real customers: locks the stored TMS keys. See [operations.md](operations.md#the-keys-that-lock-the-tms-keys) |
| `TMS_WEBHOOK_SECRET` | Only when the TMS can sign its webhooks |
| `DESK_SLA_MINUTES`, `SAMPLE_DATA` | Optional. When a waiting case is late, and the made-up customers of the demo |
| `EVAL_HOOKS_ENABLED` | `true`, so the contest's tests can reach the hooks |
| `MESSAGE_PRICE_RS`, `DESK_MINUTE_RS`, `DESK_MINUTES_PER_CASE` | Optional. Prices for the "Cost per rescue" figure; see [cost.md](cost.md) |
| `SLEEPY_DATABASE` | `true` with Neon, `false` with a database that is always on |
| `WHATSAPP_...` | Optional: WhatsApp beside the web chat. All steps: [whatsapp.md](whatsapp.md) |
| `ALERT_URL` | Optional: tells the team's chat what is wrong. See [operations.md](operations.md#alerts-in-the-teams-chat) |
| `OPENROUTER_API_KEY` | Optional: lets an AI read the messages our rules cannot. See below |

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

## Check it

```bash
curl https://YOUR-URL/ready                       # {"status":"ready","database":"postgresql","ai_reader":"off"}
python -m evals.live_check https://YOUR-URL       # 8 conversations through the real TMS, 9 with the AI
```
