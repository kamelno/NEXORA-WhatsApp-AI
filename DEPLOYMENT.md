# NEXORA Demo Deployment

## Status

**Not deployed.** There is no verified public URL yet. This document records a no-cost deployment target and its safe demo configuration; it is not evidence of a live service.

## Recommended target

Use a **Render Docker Web Service** for the FastAPI API and dashboard. Use only a free instance if Render offers it for the account and region at deployment time. Do not add a paid disk or paid add-ons without explicit approval.

The service can run without Gemini, Meta, Google Sheets, or n8n credentials. With no `GEMINI_API_KEY`, the assistant uses deterministic mock replies. The n8n workflow is a separate optional service and is not part of this proposed deployment.

## Render service settings

- Repository: `kamelno/NEXORA-WhatsApp-AI`
- Branch: `phase-2/nexora-live-demo`
- Runtime: Docker
- Root directory / Docker context: `backend`
- Dockerfile: `backend/Dockerfile`
- Health check path: `/health`
- Instance: free tier only, if available
- Persistent disk: none; SQLite data is disposable and must not contain real customer information

Before applying these settings, verify the current Render plan and estimated cost in the account UI. If any paid plan or add-on is required, stop and request approval.

## Environment configuration

Set values through the hosting provider's secret/environment settings, not repository files:

| Variable | Demo setting |
|---|---|
| `ENVIRONMENT` | `production` so dashboard/API Basic authentication is enforced. |
| `DATABASE_URL` | `sqlite:////tmp/nexora.db` for disposable demo data on the instance filesystem. |
| `DASHBOARD_PASSWORD` | Required; set a strong private value in the host dashboard. The Basic-auth username is `admin`. |
| `WHATSAPP_VERIFY_TOKEN` | Set a random value; do not reuse a personal or production token. |
| `GEMINI_API_KEY` | Leave unset to use deterministic mock responses. |
| `WHATSAPP_ACCESS_TOKEN` | Leave unset; no real outbound WhatsApp messages will be sent. |
| `WHATSAPP_PHONE_NUMBER_ID` | Leave unset. |
| `WHATSAPP_APP_SECRET` | Leave unset unless the Meta webhook is intentionally configured. |
| `N8N_WEBHOOK_URL` | Leave unset unless a separately secured n8n deployment is configured. |

Do not set `ENVIRONMENT=development` on a public service: that disables dashboard/API authentication when no dashboard password is configured. The current provider-selection settings do not select AI models; the implemented Gemini path is enabled only by `GEMINI_API_KEY`.

## Post-deployment verification

Do not publish or call the service live until these checks pass against its HTTPS URL:

1. `GET /health` returns HTTP 200.
2. The dashboard loads and requires the configured Basic-auth credentials.
3. `GET /docs` loads.
4. A mock chat request returns a response with `action` and a saved record for a complete order.
5. The dashboard reflects the saved record.
6. No Meta, LLM, Sheets, or n8n traffic is emitted when those integrations are unset.
7. Confirm that any entered demo data is disposable and is not real personal information.

For a public portfolio audience, distribute the demo login privately. Do not put its password in this repository or in the landing page.

## QR and landing page

Generate a QR code and add a demo link to the central portfolio landing page only after the HTTPS URL has been tested externally. No URL or QR code is currently available.
