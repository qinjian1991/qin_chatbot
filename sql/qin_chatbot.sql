BEGIN;

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE users (
    id serial PRIMARY KEY,
    email TEXT UNIQUE,
    username VARCHAR(64) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    last_login_at TIMESTAMPTZ,
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (
        (is_deleted = FALSE AND deleted_at IS NULL)
        OR (is_deleted = TRUE AND deleted_at IS NOT NULL)
    )
);

-- Chat sessions. The id is also used as LangGraph's thread_id after
-- ownership has been checked by the application.
CREATE TABLE chat_sessions (
    id UUID PRIMARY KEY,
    user_id INT NOT NULL
        REFERENCES users (id) ON DELETE CASCADE,
    title VARCHAR(255),
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (
        (is_deleted = FALSE AND deleted_at IS NULL)
        OR (is_deleted = TRUE AND deleted_at IS NOT NULL)
    )
);

CREATE INDEX chat_sessions_user_updated_idx
    ON chat_sessions (user_id, updated_at DESC)
    WHERE is_deleted = FALSE;

-- Immutable business-level message history. LangGraph checkpoints are runtime
-- state and are intentionally not used as the source of truth for this table.
CREATE TABLE chat_messages (
    id serial PRIMARY KEY,
    session_id UUID NOT NULL
        REFERENCES chat_sessions (id) ON DELETE CASCADE,
    role VARCHAR(16) NOT NULL
        CHECK (role IN ('system', 'user', 'assistant', 'tool')),
    content TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX chat_messages_session_order_idx
    ON chat_messages (session_id, id);

COMMIT;
