# Offset Assurance (web)

B2B verification tool for Australian mortgage brokers — Path A soft launch.

- Public: landing, Instrument-shaped calculator, methodology, waitlist
- Invite: CSV → items-to-verify checklist
- Billing: **disabled** (`BILLING_ENABLED=false`) until legal + guardrail gates pass

## Develop

```bash
cp .env.example .env.local
npm install
npm test
npm run dev
```

## Deploy (Vercel)

Set Root Directory to `web/`. Configure env vars from `.env.example`. Cron hits `/api/cron/guardrails` daily.

## Tests

`npm test` runs Vitest: ASIC REP 837 Appendix 1 reproduction + 20/10 guardrail adversarial suite.
