CREATE TABLE IF NOT EXISTS mailboxes (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 account_sub TEXT NOT NULL UNIQUE,
 address TEXT NOT NULL UNIQUE COLLATE NOCASE,
 display_name TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS messages (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 mailbox_id INTEGER NOT NULL REFERENCES mailboxes(id) ON DELETE CASCADE,
 direction TEXT NOT NULL CHECK(direction IN ('inbound','outbound')),
 message_id TEXT,
 sender TEXT NOT NULL,
 recipients TEXT NOT NULL DEFAULT '[]',
 subject TEXT NOT NULL DEFAULT '',
 text_body TEXT NOT NULL DEFAULT '',
 html_body TEXT NOT NULL DEFAULT '',
 raw_message TEXT NOT NULL DEFAULT '',
 status TEXT NOT NULL DEFAULT 'received',
 received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 read_at TEXT
);
CREATE INDEX IF NOT EXISTS messages_mailbox_date_idx ON messages(mailbox_id,received_at DESC);
CREATE TABLE IF NOT EXISTS outbound_queue (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
 status TEXT NOT NULL DEFAULT 'queued',
 attempts INTEGER NOT NULL DEFAULT 0,
 last_error TEXT,
 queued_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS contacts (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 mailbox_id INTEGER NOT NULL REFERENCES mailboxes(id) ON DELETE CASCADE,
 contact_mailbox_id INTEGER NOT NULL REFERENCES mailboxes(id) ON DELETE CASCADE,
 nickname TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(mailbox_id,contact_mailbox_id),
 CHECK(mailbox_id <> contact_mailbox_id)
);
CREATE INDEX IF NOT EXISTS contacts_owner_idx ON contacts(mailbox_id);
