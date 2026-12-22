# Deployment

One container and one PostgreSQL database. Run **one** instance only: the locks and the TMS rate limiter live in memory.

## Settings

| Variable | Value |
|---|---|
| `DATABASE_URL` | From the database. `postgres://` and `postgresql://` both work |
| `TMS_API_KEY` | From `POST /v1/sandbox/tenants` on the TMS sandbox |
| `APP_SECRET` | A long random string: `openssl rand -hex 32` |
| `OPS_PASSWORD` | `ndr-desk-demo`, the public demo login in the README |
| `EVAL_HOOKS_ENABLED` | `true`, so the contest's tests can reach the hooks |
| `SLEEPY_DATABASE` | `true` with Neon, `false` with a database that is always on |

## Option A: Northflank (stays awake)

1. Create a project, then add a **PostgreSQL** addon.
2. Add a **combined service** from this GitHub repo. Build type: Dockerfile. Port: 8000, public.
3. Add the settings above, linking `DATABASE_URL` to the addon. Set the health check to `/health`.

Needs a payment card. The free plan covers 2 services and 1 database.

## Option B: Render and Neon (no card for Neon, but it sleeps)

1. Create a free project on Neon and copy its connection string.
2. On Render: **New, Blueprint**, choose this repo. It reads `render.yaml`. Paste `DATABASE_URL` and `TMS_API_KEY`.

A free Render service sleeps after 15 idle minutes and takes about a minute to wake. Render's 750 free hours a month are shared by every free service in the workspace, so two services kept awake would use them up and both would be suspended. Do not use Render's free database: it expires after 30 days.

## Check it

```bash
curl https://YOUR-URL/ready                       # {"status":"ready","database":"postgresql"}
python -m evals.live_check https://YOUR-URL       # 8 conversations through the real TMS
```
