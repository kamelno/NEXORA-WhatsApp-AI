# NEXORA AI — WhatsApp Support & Order Bot

Generic-business MVP starter with a web dashboard, demo chat, FastAPI backend, provider-agnostic AI adapter, SQLite records, n8n event workflow and a scaffold for the official WhatsApp Cloud API.

## Run locally (Docker)

1. Copy `backend/.env.example` to `backend/.env`.
2. Keep `AI_PROVIDER=mock` for a no-key demo, then run:

```bash
docker compose up --build
```

3. Open:
- Dashboard + Demo Chat: http://localhost:8000
- API health: http://localhost:8000/health
- Interactive API docs: http://localhost:8000/docs
- n8n: http://localhost:5678

## Run locally (Python)

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Open http://localhost:8000.

## Dashboard login and mock demo

Set `DASHBOARD_PASSWORD` (user: `admin`). It is required unless `ENVIRONMENT=development`; set it before exposing the app. In mock mode, try `اطلب 2 برجر` or `احجز كشف يوم الأحد 5`.

## Configure an AI provider

Set `AI_PROVIDER=openai` and `AI_API_KEY=...`, or `AI_PROVIDER=anthropic` and `AI_API_KEY=...`. The `mock` provider supports a deterministic demo without external API credentials. Never commit API keys.

## Configure n8n

1. Open n8n at http://localhost:5678.
2. Import `automation/n8n-workflows/whatsapp-inbound-demo.json`.
3. Open `Append to Google Sheets`, add your Google credential and spreadsheet ID. The `Orders` tab needs this header row: record_id, record_type, customer_name, phone, item_or_service, quantity, requested_datetime, created_at.
4. Set `N8N_WEBHOOK_URL` in `backend/.env` to the production webhook URL from n8n.
5. Restart the API and test with a new order/booking.

## WhatsApp Cloud API

Configure the Meta app webhook URL as `https://YOUR_DOMAIN/webhooks/whatsapp` and verify token to match `WHATSAPP_VERIFY_TOKEN`. Subscribe to the `messages` webhook field. Set the access token, phone number ID and app secret. Deploy behind HTTPS before connecting. The local demo does not send real WhatsApp messages.

## MVP limitations

This is a runnable foundation, not a production-ready multi-tenant SaaS. Authentication, tenant isolation, full order confirmation/business rules, idempotency, observability, backups, a real Google Sheets node configuration and production deployment must be completed before onboarding paying customers. For clinics, keep medical decisions with qualified staff and configure escalation rules.
