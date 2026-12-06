# Amazing Mail — AtDev

Amazing Mail is AtDev's independent webmail application, authenticated through AtDev Accounts.

## Cloudflare architecture

- **Runtime:** Python Workers + FastAPI (ASGI).
- **Database:** dedicated Cloudflare D1 database, separate from Amazing Search.
- **Frontend:** Workers Static Assets served by the same Worker.
- **Identity:** AtDev Accounts OIDC using Authorization Code + PKCE in the browser.

The dedicated D1 database is `amazing-mail-db`. Its schema is in `schema.sql`.

## Develop and deploy

Requires Python 3.13+, Node.js, and uv.

```bash
uv sync --group dev
uv run pywrangler dev
uv run pywrangler deploy
```

Cloudflare configuration is in `wrangler.jsonc`. The production Worker URL is expected to be:

`https://amazing-mail.cristopheriguaran-7.workers.dev`

## AtDev Accounts

Set `OIDC_CLIENT_ID` to the public OAuth client registered in AtDev Accounts and retain the exact callback URI in `OIDC_REDIRECT_URI`. Register:

`https://amazing-mail.cristopheriguaran-7.workers.dev/`

Allow that exact origin in AtDev Accounts CORS. Scopes requested are `openid profile email`. Never put a client secret in browser code.

Until OAuth client registration is completed, the login button reports that configuration is missing.

## Mail transport limitations

The Worker provides authenticated mailbox provisioning, inbox listing, message reading, and an outbound queue. **It does not yet send messages to external mail servers or receive public SMTP mail.** Cloudflare Workers handle HTTP requests; the traditional SMTP listener from the earlier prototype has been removed from the Worker runtime. A public email domain with MX records and a dedicated mail transport are still required before addresses can exchange mail with Gmail, Outlook, or other providers.

The current `mail.atdev.local` mailbox suffix is an internal placeholder, not a publicly deliverable email domain. The outbound queue stores messages but does not deliver them. Do not advertise this as a production email provider yet.
