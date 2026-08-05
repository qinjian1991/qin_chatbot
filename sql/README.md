# SQL schemas

`qin_chatbot.sql` contains the PostgreSQL business schema for:

- application users;
- user-owned chat sessions;
- complete chat message history.

The application must generate UUIDs before inserts. Passwords and session
tokens must be stored as hashes; plaintext credentials must never be stored.

LangGraph checkpoint tables are not defined here. They are runtime state tables
owned and initialized by `AsyncPostgresSaver.setup()`.

Apply the schema to an existing empty database with:

```powershell
psql -v ON_ERROR_STOP=1 -d qin_chatbot -f sql/qin_chatbot.sql
```
