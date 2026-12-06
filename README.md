# Amazing Mail — AtDev

Amazing Mail is AtDev's own mail system. It is not a Gmail, Hotmail, or Outlook account. Users authenticate with AtDev Accounts, while their mailbox and messages belong to Amazing Mail.

## Native Amazing Mail addresses

Every AtDev account with a valid username automatically receives a mailbox in this internal namespace:

`username@amazing.local`

The `.local` suffix is intentionally private to the AtDev development environment. It is **not a public Internet email domain** and cannot receive mail from Gmail, Outlook, or other external providers.

## Current capabilities

- Automatic mailbox provisioning from AtDev Accounts.
- Independent inbox and sent folders.
- Internal message delivery between existing Amazing Mail mailboxes.
- Automatic contact creation when two mailboxes exchange a message.
- Cloudflare D1 storage, isolated from Amazing Search.
- Cloudflare Python Worker + FastAPI and static frontend.
- OAuth Authorization Code + PKCE.

## Deploy

The Worker is configured in `wrangler.jsonc` and deployed by the central AtDev Accounts workflow:

`https://amazing-mail.cristopheriguaran-7.workers.dev`

D1 database: `amazing-mail-db`.

## Public email is a separate milestone

To deliver messages to arbitrary Internet email addresses, AtDev will eventually need a domain it controls, DNS MX records, SPF, DKIM, DMARC, and an external mail transport. Cloudflare's `workers.dev` hostname is hosting, not an email domain.

Until that infrastructure exists, the API rejects external recipients instead of pretending that messages were delivered. No SMTP listener or external delivery is claimed.
