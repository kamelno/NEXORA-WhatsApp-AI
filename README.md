# NEXORA WhatsApp AI

A FastAPI MVP for business messaging workflows: it handles chat, captures lead/order/booking records, and can connect inbound WhatsApp messages and record-created events to external services.

> **Status:** runnable MVP, not a production-ready multi-tenant service. The repository includes an optional Meta WhatsApp Cloud API webhook, a demo dashboard, SQLite persistence, and an n8n workflow template. The n8n workflow is inactive by default and requires Google Sheets setup.

## What it does

- Provides a browser dashboard and demo chat through FastAPI.
- Stores conversations, messages, leads, orders, bookings, and processed WhatsApp message IDs in SQLite locally or PostgreSQL when deployed.
- Handles incoming text-message webhooks from Meta, checks the configured signature in production, and sends a reply when WhatsApp credentials are configured.
- Uses Gemini structured responses when `AI_PROVIDER=gemini` and `GEMINI_API_KEY` is configured. Missing keys and provider failures return explicit errors; Gemini mode does not silently switch to mock. Deterministic replies are available only when `AI_PROVIDER=mock` is explicitly selected.
- Preserves conversation messages in the configured database. An active booking is tracked in the conversation status and gathers a name, date, and time across turns; relative dates use `BUSINESS_TIMEZONE`.
- Saves a completed request in the existing `orders_bookings` table before replying. This is a demo request only; it does not check availability or create an external reservation.
- Sends newly created records to an optional n8n webhook. The included workflow normalizes the event and appends it to Google Sheets after credentials and a spreadsheet ID are supplied.
- Requires HTTP Basic authentication for the dashboard and chat API outside development mode.

## Workflow

```mermaid
flowchart LR
    U[Demo client or WhatsApp customer] -->|/api/chat or Meta webhook| API[FastAPI]
    API --> AI[Gemini or explicitly selected mock]
    AI --> DB[(SQLite locally or PostgreSQL in deployment)]
    API -->|WhatsApp reply when configured| META[Meta Cloud API]
    DB -->|New lead, order, or booking| N8N[n8n webhook]
    N8N -->|Configured workflow| SHEETS[Google Sheets]
```

**WhatsApp trigger and data flow:** Meta sends a webhook event to `/webhooks/whatsapp`. The API validates the request signature when an app secret is configured, skips duplicate message IDs, processes text messages with the assistant, saves the conversation and any complete record, and sends a reply if the access token and phone-number ID are configured. Processing errors are returned as non-success responses so Meta can retry; a failed outbound send is logged. Non-text and status events are acknowledged without processing.

**Failure boundaries:** AI-provider errors in the chat path return an API error. n8n delivery is best-effort after the database commit; failures are logged and do not undo the saved record. Configure production credentials, HTTPS, and Meta webhook settings before connecting a live number.

## Technology

Python 3.10+, FastAPI, SQLAlchemy, SQLite, Pydantic Settings, HTTPX, optional Gemini API integration, Docker Compose, n8n, and Google Sheets.

## Run locally

Prerequisites: Docker Compose, or Python 3.10+ for running the API without Docker.

```bash
cp backend/.env.example backend/.env
docker compose up --build
```

Open:

- Dashboard: <http://localhost:8000>
- API documentation: <http://localhost:8000/docs>
- Health endpoint: <http://localhost:8000/health>
- n8n: <http://localhost:5678>

For a Python-only API run:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

## Configuration

Copy `backend/.env.example` to `backend/.env`. The sample defaults are for local development. Set `ENVIRONMENT=production` and a strong `DASHBOARD_PASSWORD` before exposing the service.

| Variable | Purpose |
|---|---|
| `ENVIRONMENT` | Development mode permits dashboard access without a password; use `production` for deployment. |
| `DASHBOARD_PASSWORD` | Password for the `admin` dashboard/API user outside development. |
| `DATABASE_URL` | SQLAlchemy database URL; Compose uses a SQLite file in the mounted `data/` directory. |
| `AI_PROVIDER` | `gemini` (default) or explicit `mock` demo mode. |
| `GEMINI_API_KEY` | Required in Gemini mode; keep it server-side. |
| `GEMINI_MODEL` | Optional model ID; defaults to `gemini-2.5-flash`. |
| `BUSINESS_TIMEZONE` | IANA timezone for relative booking dates; defaults to `Africa/Cairo`. |
| `WHATSAPP_VERIFY_TOKEN` | Meta webhook subscription verification token. |
| `WHATSAPP_APP_SECRET` | Used to verify Meta request signatures in production. |
| `WHATSAPP_ACCESS_TOKEN` | Enables outbound WhatsApp replies. |
| `WHATSAPP_PHONE_NUMBER_ID` | Meta phone-number ID for outbound replies. |
| `N8N_WEBHOOK_URL` | Optional n8n endpoint receiving newly created records. |

Business profile, currency, CORS, and Graph API version variables are also documented in the example file. Do not commit `.env` files or real credentials.

## n8n setup

1. Start the Compose stack and open n8n.
2. Import [`automation/n8n-workflows/whatsapp-inbound-demo.json`](automation/n8n-workflows/whatsapp-inbound-demo.json).
3. Configure its Google Sheets credential, spreadsheet ID, and `Orders` sheet.
4. Set `N8N_WEBHOOK_URL` to the active workflow's production webhook URL in `backend/.env`, then restart the API.
5. Activate the workflow only after configuration and test it with a newly saved record.

The workflow is inactive in the exported JSON and contains a spreadsheet-ID placeholder.

## Tests

```bash
cd backend
pip install -r requirements.txt
pytest -q
```

Tests cover health/dashboard access, authentication, conversation persistence, Arabic and English multi-turn bookings, Gemini errors and structured output, duplicate prevention, and database-before-confirmation behavior. Test runs use an isolated temporary SQLite database.

## Deployment

See [DEPLOYMENT.md](DEPLOYMENT.md) for Vercel and Neon setup notes. **No public demo is deployed yet.**

## Project structure

```text
.
├── automation/n8n-workflows/  # n8n workflow export and setup notes
├── backend/
│   ├── app/                   # API, AI adapter, persistence and schemas
│   ├── static/                # Dashboard
│   └── tests/
├── docs/                      # Architecture and launch security notes
└── docker-compose.yml
```

## Limitations and next steps

- Align the unused provider settings with the implemented Gemini/mock provider selection.
- Configure and test the inactive Google Sheets workflow before use.
- Add production-grade access control, tenant isolation, rate limiting, monitoring, backups, and privacy/retention controls.
- Validate Meta opt-in, message-window, HTTPS, and deployment requirements before enabling outbound messaging.
- Keep medical, financial, or other high-impact decisions with qualified staff; this MVP is not a decision system.
