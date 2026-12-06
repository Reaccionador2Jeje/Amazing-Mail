CREATE TABLE IF NOT EXISTS mailboxes (
 id BIGSERIAL PRIMARY KEY,
 account_sub TEXT NOT NULL UNIQUE,
 address TEXT NOT NULL UNIQUE,
 display_name TEXT NOT NULL DEFAULT '',
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS messages (
 id BIGSERIAL PRIMARY KEY,
 mailbox_id BIGINT NOT NULL REFERENCES mailboxes(id) ON DELETE CASCADE,
 direction TEXT NOT NULL CHECK(direction IN ('inbound','outbound')),
 message_id TEXT,
 sender TEXT NOT NULL,
 recipients TEXT[] NOT NULL DEFAULT '{}',
 subject TEXT NOT NULL DEFAULT '',
 text_body TEXT NOT NULL DEFAULT '',
 html_body TEXT NOT NULL DEFAULT '',
 raw_message TEXT NOT NULL DEFAULT '',
 status TEXT NOT NULL DEFAULT 'received',
 received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 read_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS messages_mailbox_date_idx ON messages(mailbox_id,received_at DESC);
CREATE TABLE IF NOT EXISTS outbound_queue (
 id BIGSERIAL PRIMARY KEY,
 message_id BIGINT NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
 status TEXT NOT NULL DEFAULT 'queued',
 attempts INTEGER NOT NULL DEFAULT 0,
 last_error TEXT,
 queued_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
