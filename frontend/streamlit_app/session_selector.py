from typing import Any


def stabilize_session_order(
    sessions: list[dict[str, Any]],
    previous_session_ids: list[str],
) -> list[dict[str, Any]]:
    """Keep existing selectbox positions stable across backend reordering."""
    sessions_by_id = {str(session["id"]): session for session in sessions}
    previous_ids = set(previous_session_ids)

    new_sessions = [
        session
        for session in sessions
        if str(session["id"]) not in previous_ids
    ]
    existing_sessions = [
        sessions_by_id[session_id]
        for session_id in previous_session_ids
        if session_id in sessions_by_id
    ]
    return [*new_sessions, *existing_sessions]
