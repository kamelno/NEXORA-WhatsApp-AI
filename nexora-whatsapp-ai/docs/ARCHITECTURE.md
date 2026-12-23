# Architecture

- FastAPI: API, business rules, WhatsApp webhook, provider adapter.
- AI adapter: `AI_PROVIDER=mock|openai|anthropic`; provider choice does not alter the chat API.
- SQLite: local MVP persistence for conversations, messages, leads and orders/bookings.
- n8n: optional event automation. FastAPI posts a normalized event to `N8N_WEBHOOK_URL`.
- Demo dashboard: served by FastAPI at `/`; demo chat uses `/api/chat`.
- WhatsApp: Meta Cloud API webhook verification and inbound text processing are scaffolded. Production activation requires Meta app configuration, HTTPS, app secret, access token and phone-number ID.

## Generic business configuration

Use `BUSINESS_TYPE=generic` and update `BUSINESS_DESCRIPTION`, hours, phone and address. For each client, deploy a separate tenant instance for this MVP. Do not mix multiple businesses in one shared database until tenant isolation and authorization are implemented.
