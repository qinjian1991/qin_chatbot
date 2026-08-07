# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Qin Chatbot — a conversational AI project for learning LangChain/LangGraph agent development. The product is a Chinese-language companion chatbot with a gentle, mature personality focused on emotional support and problem clarification.

## Commands

```powershell
# Install dependencies
uv sync --dev

# Copy and configure environment
Copy-Item .env.example .env

# Run backend (FastAPI)
uv run fastapi dev backend/app/main.py

# Run frontend (Streamlit)
uv run streamlit run frontend/streamlit_app/app.py

# Run all tests
uv run pytest

# Run a single test file
uv run pytest tests/test_chat.py

# Run a specific test
uv run pytest tests/test_chat.py::test_chat

# Apply database schema (requires PostgreSQL)
psql -v ON_ERROR_STOP=1 -d qin_chatbot -f sql/qin_chatbot.sql
```

Generate a `JWT_SECRET_KEY`:
```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

## Architecture

### Layered Backend (FastAPI)

```
HTTP request → Middleware (auth + session) → Route → Service → Model/Agent
```

**Middleware** (ASGI, order matters):
1. `SessionIdMiddleware` — extracts `X-Session-ID` header into `request.state.session_id` (no validation, routes decide if required)
2. `JWTAuthenticationMiddleware` — validates Bearer tokens on all paths except `/health`, `/docs`, `/redoc`, `/openapi.json`, `/api/v1/auth/register`, `/api/v1/auth/login`; injects `request.state.user_id`

**Routes** → **Services** → **Models** pattern:
- `backend/app/api/routes/` — HTTP handlers, thin: parse request → call service → return response
- `backend/app/api/dependencies.py` — FastAPI dependencies extracting `user_id` and `session_id` from request state
- `backend/app/services/` — business logic (auth, chat, chat_sessions), async, receive `AsyncSession` from DI
- `backend/app/models/` — SQLAlchemy ORM models: `User`, `ChatSession`, `ChatMessage`
- `backend/app/schemas/` — Pydantic request/response schemas

### Dual Database Persistence

The project uses **two separate PostgreSQL storage systems** on the same database:

| System | Library | Tables | Purpose |
|--------|---------|--------|---------|
| Business data | SQLAlchemy (async) | `users`, `chat_sessions`, `chat_messages` | App data: users, sessions, message history for API |
| Agent state | LangGraph Checkpointer | Auto-managed by `AsyncPostgresSaver.setup()` | Agent conversation state for multi-turn model context |

- Each system has its own connection pool; both share the same database credentials
- Deleting a session soft-deletes the business row and calls `checkpointer.adelete_thread(session_id)`
- The two systems are **not** transactionally coordinated — there are open questions about which is the source of truth

### Chat Agent (`backend/app/agents/chat_agent/`)

- `agent.py` — `ChatAgent` class wraps `langchain.agents.create_agent` with `ChatOpenAI` model + PostgreSQL checkpointer; singleton via `@lru_cache` on `get_chat_agent()`
- `messages.py` — helpers to extract text from LangChain message objects (handles both string and list-of-blocks content formats)
- `prompts/` — the main prompt is a single Markdown/Jinja template loaded from `system_prompt.md`; the context-summary prompt remains a separate Jinja2 template because it serves a different LLM call. `render_system_prompt()` supports keyword arguments for future dynamic context injection (currently called with no args, so the prompt is static for the process lifetime)

### Auth & Security

- Passwords hashed with **Argon2** via `pwdlib`; dummy-hash timing defense on login for non-existent users
- JWT access tokens (HS256), short-lived (default 30 min); `sub` = user ID, `type` = "access"
- Soft-delete pattern on users and sessions (never hard-delete, check `is_deleted` on every query)

### Frontend (Streamlit)

- `frontend/streamlit_app/client.py` — `ChatApiClient`: synchronous httpx wrapper for all backend endpoints, including SSE streaming via `iter_lines()`
- `frontend/streamlit_app/app.py` — session state manages `access_token`, `session_id`, `messages`; login/register tabs when unauthenticated; sidebar session list with create/delete; chat input with `st.write_stream`

### Configuration

`backend/app/core/config.py` — `Settings` class via `pydantic-settings`, reads `.env`. Notable: `.env` values take precedence over OS environment variables (custom `settings_customise_sources`). All secrets use `SecretStr`; `JWT_SECRET_KEY` has `min_length=32`.

## Testing

Tests use `FastAPI TestClient` with `app.dependency_overrides` to inject fake DB sessions and fake agents — no real database or model calls. The `conftest.py` patches `_active_user_exists` so auth middleware passes for user ID 1.

- `tests/test_chat.py` — chat/stream endpoints, SSE parsing, header validation
- `tests/test_auth.py` — register, login, token validation, protected endpoint rejection
- `tests/test_chat_sessions.py` — CRUD for sessions and message history
- `tests/test_frontend_client.py` — `ChatApiClient` using `httpx.MockTransport`
- `tests/test_models.py` — DB model constraints (likely)
- `tests/test_prompts.py` — prompt rendering (likely)

## Project Conventions (from AGENTS.md)

- Architecture decisions and context-engineering discussions for the Chat Agent should be recorded in `docs/` as Markdown
- When discussions produce new conclusions, trade-offs, or TODOs, update the relevant topic document rather than keeping them only in chat history
- Documents are in Chinese, and must distinguish "current implementation", "confirmed decisions", and "open questions"

## Key Design Decisions

- **Dual persistence**: LangGraph checkpointer for agent state + SQLAlchemy for business data. The source-of-truth and consistency questions are not yet resolved.
- **Context management is not yet implemented**: No token budget, sliding window, summarization, or long-term memory. The system prompt is static for the process lifetime. This is the next major area of work.
- **Session isolation**: Each chat uses `X-Session-ID` header mapped to LangGraph `thread_id`; middleware only extracts — validation is opt-in per route.
- **The companion personality** is controlled entirely through the Jinja2 system prompt. See `docs/陪聊Agent-System-Prompt控制面设计.md` for the control-plane design, maintenance boundaries, and open questions.

## Doc Topic Map

| Document | Topic |
|----------|-------|
| `docs/System-Prompt通用设计方法.md` | General System Prompt organization, common prompt elements, maintenance, and debugging principles |
| `docs/陪聊Agent-System-Prompt控制面设计.md` | System Prompt control planes, assembly order, maintenance boundaries, debugging, and evaluation principles |
| `sql/README.md` | Business schema application instructions |
