# Architecture

- FastAPI: API, business rules, Meta WhatsApp webhook, and dashboard.
- AI: Gemini is called when `GEMINI_API_KEY` is set; otherwise deterministic mock replies are used. Although provider-related settings exist, they are not currently wired to select OpenAI or Anthropic.
- SQLite: local MVP persistence for conversations, messages, leads and orders/bookings.
- n8n: optional event automation. FastAPI posts a normalized event to `N8N_WEBHOOK_URL`.
- Demo dashboard: served by FastAPI at `/`; demo chat uses `/api/chat`.
- WhatsApp: the API implements webhook verification, inbound text processing, message-ID duplicate suppression, and optional outbound replies. Live use requires Meta app configuration, HTTPS, app secret, access token and phone-number ID.

New complete lead, order, or booking records are committed to SQLite before an optional n8n webhook is called. Webhook delivery failures are logged and do not roll back the saved record.

## Generic business configuration

Use `BUSINESS_TYPE=generic` and update `BUSINESS_DESCRIPTION`, hours, phone and address. For each client, deploy a separate tenant instance for this MVP. Do not mix multiple businesses in one shared database until tenant isolation and authorization are implemented.
