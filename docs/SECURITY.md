# Security and launch checklist

Before production:
1. Put the API behind HTTPS and a reverse proxy.
2. Set `ENVIRONMENT=production`, a strong webhook verify token, Meta app secret and long-lived access token.
3. Keep all secrets in the deployment secret manager; never commit `.env`.
4. Add authentication, role-based access, tenant isolation, rate limiting and audit logs to the dashboard/API.
5. Verify Meta webhook signatures (required when app secret is configured).
6. Add consent, retention and deletion procedures for customer personal data; collect only necessary fields.
7. Do not use the bot for diagnosis or emergency medical advice. For clinics, route medical questions to qualified staff.
8. Validate webhook duplicate handling against Meta retries and persist idempotency state reliably in production.
9. Confirm WhatsApp opt-in and template/message-window rules with Meta before outbound campaigns.
10. Test failure paths, human handoff, backups and restore.
