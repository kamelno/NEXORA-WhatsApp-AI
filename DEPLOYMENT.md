# NEXORA Vercel + Neon Deployment Preparation

## Status

**Not deployed.** This repository is prepared for Vercel Hobby plus a Neon Free PostgreSQL database, but no public URL or hosted database has been created.

## Hosting configuration

- Platform: Vercel Hobby
- Repository: `kamelno/NEXORA-WhatsApp-AI`
- Production branch: `phase-2/nexora-live-demo`
- Vercel root directory: `backend`
- Python entry point: `app/main.py`
- Static bundle: `static/**`
- Database: Neon Free PostgreSQL

Deploy only after selecting the free Hobby and Neon Free tiers and reviewing their current limits in the account UI. Stop if any paid resource or usage overage would be required.

The backend is configured as a serverless Python function by `backend/vercel.json`. The configuration includes `static/**` so `app/main.py` can read `static/index.html` and serve static assets at runtime.

## Neon database setup

Create a database only inside a Neon Free project. Use a Pooled connection string for `DATABASE_URL` when Neon provides it. The application normalizes these URL forms:

- `postgres://...` becomes `postgresql+psycopg://...`
- `postgresql://...` becomes `postgresql+psycopg://...`
- Existing `postgresql+psycopg://...` URLs are preserved

The PostgreSQL engine uses SQLAlchemy `NullPool` and `pool_pre_ping=True`, which is appropriate for serverless/Vercel connections. SQLite remains unchanged for local development and tests.

## Vercel environment variables

Set these in Vercel project settings for the production environment. Never commit a real value.

| Variable | Required demo value |
|---|---|
| `ENVIRONMENT` | `production` |
| `DATABASE_URL` | Neon pooled PostgreSQL connection string |
| `DASHBOARD_PASSWORD` | Strong private value; Basic-auth username is `admin` |
| `AI_PROVIDER` | `gemini` when configuring Gemini; `mock` only for an explicitly labeled offline demo |
| `GEMINI_API_KEY` | Required when `AI_PROVIDER=gemini`; add through Vercel Environment Variables without committing it |
| `GEMINI_MODEL` | Optional model identifier; defaults to `gemini-2.5-flash` |
| `APP_NAME` | Optional; defaults to `NEXORA WhatsApp AI` |
| `BUSINESS_NAME` | Optional demo-business name |
| `BUSINESS_DESCRIPTION` | Optional demo-business description |
| `BUSINESS_HOURS` | Optional hours text |
| `BUSINESS_TIMEZONE` | IANA timezone used for relative booking dates; defaults to `Africa/Cairo` |
| `BUSINESS_PHONE` | Optional placeholder or demo phone |
| `BUSINESS_ADDRESS` | Optional placeholder or demo address |
| `CURRENCY` | Optional; defaults to `EGP` |

Leave external integrations unset for the free mock demo:

| Variable | Demo setting |
|---|---|
| `AI_PROVIDER` | Set to `mock` only when intentionally running the labeled deterministic demo |
| `GEMINI_API_KEY` | Do not provide when explicitly using `AI_PROVIDER=mock`; Gemini is then not active |
| `AI_API_KEY` | Leave unset |
| `WHATSAPP_VERIFY_TOKEN` | Leave unset or use a random temporary value |
| `WHATSAPP_ACCESS_TOKEN` | Leave unset; outbound WhatsApp is disabled |
| `WHATSAPP_PHONE_NUMBER_ID` | Leave unset |
| `WHATSAPP_APP_SECRET` | Leave unset |
| `N8N_WEBHOOK_URL` | Leave unset |
| `GOOGLE_SHEETS_WEBHOOK_URL` | Leave unset |

If `AI_PROVIDER=gemini` and the key is missing, chat returns a clear service-configuration error; it does not silently fall back to mock. Do not set `ENVIRONMENT=development` on a public deployment. Do not enable real WhatsApp sending or n8n webhook delivery until credentials and external integrations are explicitly approved and tested.

## Temporary and free-tier limits

- Vercel Hobby and Neon Free services may suspend, sleep, pause, or limit compute and database usage.
- Vercel serverless functions have execution and cold-start limits and may not retain data in local SQLite files.
- Neon Free has temporary storage, compute, and project limits that can change. Monitor usage and stop before a paid plan or overage is required.
- SQLite is suitable only for local development and tests. The public demo must use Neon PostgreSQL.
- `/tmp` storage on Vercel is ephemeral and must not hold the primary database or real customer records.
- Neon and Vercel may impose connection, branch, retention, region, and background-process limits.

Only public, non-sensitive demo data should be stored in the temporary database.

## Verification before publication

Do not publish or call the service live until these checks pass:

1. `GET /health` returns HTTP 200.
2. The dashboard requires the configured Basic-auth credentials.
3. `GET /docs` loads from the HTTPS deployment.
4. `GET /static/index.html` or a static asset required by the dashboard loads successfully.
5. A mock chat order request returns an HTTP 200 response and saved record.
6. Dashboard overview data shows the created demo record.
7. No real WhatsApp, Gemini, n8n, or Google Sheets request occurs.

Do not add a QR code or public demo URL until external verification is complete.
