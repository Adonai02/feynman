-- Side chats can have several threads per session; the rail lists them.

ALTER TABLE sidechat_messages ADD COLUMN thread INTEGER NOT NULL DEFAULT 1;

CREATE INDEX idx_sidechat_thread ON sidechat_messages(session_id, thread, id);
