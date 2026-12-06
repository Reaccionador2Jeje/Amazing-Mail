# Amazing Mail — AtDev

Amazing Mail is the AtDev email service foundation. It is designed around AtDev Accounts identity and mailboxes hosted under a domain controlled by AtDev.

## Components

- `app/server.py`: FastAPI mailbox API plus an SMTP ingress listener.
- `schema.sql`: PostgreSQL mailboxes, messages, and outbound queue.
- `web/`: responsive webmail interface.

## Run locally

1. Create a PostgreSQL database and set `DATABASE_URL`.
2. Set `MAIL_DOMAIN` to a domain you control (for local testing, use a reserved test domain).
3. Install dependencies: `pip install -r requirements.txt`.
4. Start: `uvicorn app.server:app --host 0.0.0.0 --port 8080`.
5. SMTP ingress listens on `SMTP_HOST:SMTP_PORT` (defaults to 0.0.0.0:2525).

Required configuration: `DATABASE_URL`, `MAIL_DOMAIN`. Optional: `ACCOUNTS_ISSUER`, `ALLOWED_ORIGINS`, `SMTP_HOST`, `SMTP_PORT`.

## Important deployment requirements

Do not expose the development SMTP listener directly to the public Internet. Before accepting real mail, configure TLS/STARTTLS, port 25 ingress, MX and A/AAAA records, SPF, DKIM, DMARC, reverse DNS, rate limits, spam/abuse controls, message-size limits, backups, and monitoring. Verify domain ownership and deliverability first.

The current API validates bearer tokens through AtDev Accounts userinfo and provisions a mailbox from the account's preferred username. The browser now implements Authorization Code + PKCE (S256). Configure `OIDC_CLIENT_ID` and `OIDC_REDIRECT_URI` in the service environment. Register that exact redirect URI on a **public** AtDev Accounts OAuth client with scopes `openid profile email`, and add the deployed Amazing Mail origin to AtDev Accounts `ALLOWED_ORIGINS` so the browser can reach the token endpoint. Never put client secrets in browser code.

## Current milestone / limitations

Mailbox provisioning, inbox listing, message reading, SMTP inbound storage, and an authenticated outbound queue API are implemented. **Outbound delivery is not implemented yet**: queued messages are stored but are not sent to recipient MX servers. IMAP, attachments, search, spam filtering, TLS SMTP, and production DNS/deliverability setup are also pending. Do not advertise this as production-ready email until those pieces are complete.
