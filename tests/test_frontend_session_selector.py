from frontend.streamlit_app.session_selector import stabilize_session_order


def _session(session_id: str) -> dict[str, str]:
    return {"id": session_id, "title": session_id}


def test_stabilize_session_order_ignores_backend_activity_reordering() -> None:
    sessions = [_session("third"), _session("first"), _session("second")]

    ordered = stabilize_session_order(
        sessions,
        previous_session_ids=["first", "second", "third"],
    )

    assert [session["id"] for session in ordered] == [
        "first",
        "second",
        "third",
    ]


def test_stabilize_session_order_puts_new_sessions_first() -> None:
    sessions = [_session("new"), _session("second"), _session("first")]

    ordered = stabilize_session_order(
        sessions,
        previous_session_ids=["first", "second"],
    )

    assert [session["id"] for session in ordered] == [
        "new",
        "first",
        "second",
    ]


def test_stabilize_session_order_drops_deleted_sessions() -> None:
    ordered = stabilize_session_order(
        [_session("second")],
        previous_session_ids=["first", "second"],
    )

    assert [session["id"] for session in ordered] == ["second"]
