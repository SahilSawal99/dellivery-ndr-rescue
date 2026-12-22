# Deployment

One container and one PostgreSQL database. Run **one** instance only: the locks and the TMS rate limiter live in memory.

## Settings

| Variable | Value |
|---|---|
| `DATABASE_URL` | From the database. `postgres://` and `postgresql://` both work |
| `TMS_API_KEY` | From `POST /v1/sandbox/tenants` on the TMS sandbox |
| `APP_SECRET` | A long random string: `openssl rand -hex 32` |
| `OPS_PASSWORD` | `ndr-desk-demo`, the public demo login in the README |
| `OPS_USERS`, `RETENTION_DAYS` | Optional. A login for each person, and when old personal data is deleted; see [operations.md](operations.md) |
| `EVAL_HOOKS_ENABLED` | `true`, so the contest's tests can reach the hooks |
| `MESSAGE_PRICE_RS`, `DESK_MINUTE_RS`, `DESK_MINUTES_PER_CASE` | Optional. Prices for the "Cost per rescue" figure; see [cost.md](cost.md) |
| `SLEEPY_DATABASE` | `true` with Neon, `false` with a database that is always on |

## Render and Neon (what we use: no card needed)

1. On [Neon](https://neon.com), create a free project **in Singapore**, the region `render.yaml` uses, and copy its connection string.
2. Open [this link](https://render.com/deploy?repo=https://github.com/SahilSawal99/dellivery-ndr-rescue). Render reads `render.yaml` and asks for `DATABASE_URL` and `TMS_API_KEY`.

Render deploys a new version only after the checks on GitHub pass. The server updates its own tables when it starts.

Three free-plan limits, and how we handle them:

- **Render sleeps after 15 quiet minutes and takes a minute to wake.** The server visits itself every 10 minutes until `KEEP_AWAKE_UNTIL`.
- **Render gives 750 free hours a month to the whole workspace.** Staying awake only until 10 January leaves room for other services. After that the link still works, with a slow first visit.
- **Neon allows about 400 waking hours a month.** `SLEEPY_DATABASE=true` slows the background jobs when nobody is using the app.

Do not use Render's own free database: it expires after 30 days.

## Northflank (always on, but needs a card)

1. Create a project and add a **PostgreSQL** addon.
2. Add a **combined service** from this repo. Build type: Dockerfile. Port: 8000, public. Health check: `/health`.
3. Add the settings above, with `DATABASE_URL` linked to the addon and `SLEEPY_DATABASE` set to `false`.

## Check it

```bash
curl https://YOUR-URL/ready                       # {"status":"ready","database":"postgresql"}
python -m evals.live_check https://YOUR-URL       # 8 conversations through the real TMS
```
