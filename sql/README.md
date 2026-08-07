# SQL schemas

`qin_chatbot.sql` contains the PostgreSQL business schema for:

- application users;
- user-owned chat sessions;
- complete chat message history.

The schema enables pgvector for Mem0. Mem0 owns and lazily initializes its
`chat_agent_memories` vector collection; it is intentionally not represented
as an application SQLAlchemy model.

The application must generate UUIDs before inserts. Passwords and session
tokens must be stored as hashes; plaintext credentials must never be stored.

LangGraph checkpoint tables are not defined here. They are runtime state tables
owned and initialized by `AsyncPostgresSaver.setup()`.

Apply the schema to an existing empty database with:

```powershell
psql -v ON_ERROR_STOP=1 -d qin_chatbot -f sql/qin_chatbot.sql
```

Enable pgvector in an existing database before starting Mem0 with:

```powershell
psql -v ON_ERROR_STOP=1 -d qin_chatbot -f sql/enable_pgvector.sql
```
