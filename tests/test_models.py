from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex

from backend.app.models import Base


def test_model_metadata_matches_business_schema() -> None:
    assert set(Base.metadata.tables) == {
        "users",
        "chat_sessions",
        "chat_messages",
    }

    sessions = Base.metadata.tables["chat_sessions"]
    messages = Base.metadata.tables["chat_messages"]

    user_fk = next(iter(sessions.c.user_id.foreign_keys))
    session_fk = next(iter(messages.c.session_id.foreign_keys))

    assert user_fk.target_fullname == "users.id"
    assert (
        session_fk.target_fullname == "chat_sessions.id"
    )


def test_active_session_index_is_partial_and_ordered() -> None:
    sessions = Base.metadata.tables["chat_sessions"]
    index = next(
        item
        for item in sessions.indexes
        if item.name == "chat_sessions_user_updated_idx"
    )
    sql = str(CreateIndex(index).compile(dialect=postgresql.dialect()))

    assert "updated_at DESC" in sql
    assert "WHERE is_deleted = FALSE" in sql
