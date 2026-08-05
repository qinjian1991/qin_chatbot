import os

import streamlit as st

from client import ChatApiClient, ChatApiError
from session_selector import stabilize_session_order

CLIENT_API_VERSION = 4


@st.cache_resource
def get_api_client(api_version: int) -> ChatApiClient:
    """Create one reusable backend client for the Streamlit process."""
    del api_version
    return ChatApiClient(
        base_url=os.getenv("CHAT_API_BASE_URL", "http://127.0.0.1:8000"),
        timeout=float(os.getenv("CHAT_API_TIMEOUT", "60")),
    )


st.set_page_config(page_title="Qin Chatbot", page_icon="💬")
st.title("Qin Chatbot")

if "messages" not in st.session_state:
    st.session_state.messages = []
if "session_id" not in st.session_state:
    st.session_state.session_id = None
if "access_token" not in st.session_state:
    st.session_state.access_token = None
if "session_order" not in st.session_state:
    st.session_state.session_order = []
if "session_selector" not in st.session_state:
    st.session_state.session_selector = None
if "session_switch_error" not in st.session_state:
    st.session_state.session_switch_error = None


def switch_chat_session(api_client: ChatApiClient) -> None:
    """Load another session only after an explicit selectbox change."""
    selected_session_id = st.session_state.session_selector
    if (
        selected_session_id is None
        or selected_session_id == st.session_state.session_id
    ):
        return

    try:
        messages = api_client.get_chat_history(
            selected_session_id,
            st.session_state.access_token,
        )
    except ChatApiError as exc:
        st.session_state.session_selector = st.session_state.session_id
        st.session_state.session_switch_error = str(exc)
        return

    st.session_state.session_id = selected_session_id
    st.session_state.messages = messages

if st.session_state.access_token is None:
    login_tab, register_tab = st.tabs(["登录", "注册"])
    with login_tab:
        with st.form("login_form"):
            username = st.text_input("用户名")
            password = st.text_input("密码", type="password")
            if st.form_submit_button("登录", use_container_width=True):
                try:
                    st.session_state.access_token = get_api_client(
                        CLIENT_API_VERSION
                    ).login(username, password)
                except ChatApiError as exc:
                    st.error(str(exc))
                else:
                    st.rerun()

    with register_tab:
        with st.form("register_form"):
            new_username = st.text_input("用户名", key="register_username")
            email = st.text_input("邮箱（可选）")
            new_password = st.text_input(
                "密码（至少 8 位）",
                type="password",
                key="register_password",
            )
            if st.form_submit_button("注册", use_container_width=True):
                try:
                    get_api_client(CLIENT_API_VERSION).register(
                        new_username,
                        new_password,
                        email or None,
                    )
                except ChatApiError as exc:
                    st.error(str(exc))
                else:
                    st.success("注册成功，请切换到登录页。")
    st.stop()

with st.sidebar:
    st.subheader("会话")
    api_client = get_api_client(CLIENT_API_VERSION)
    if st.session_state.session_switch_error is not None:
        st.error(st.session_state.session_switch_error)
        st.session_state.session_switch_error = None
    try:
        sessions = api_client.list_chat_sessions(st.session_state.access_token)
    except ChatApiError as exc:
        st.error(str(exc))
        sessions = []

    if not sessions:
        try:
            sessions = [
                api_client.create_chat_session(st.session_state.access_token)
            ]
        except ChatApiError as exc:
            st.error(str(exc))

    if sessions:
        sessions = stabilize_session_order(
            sessions,
            st.session_state.session_order,
        )
        session_ids = [str(item["id"]) for item in sessions]
        st.session_state.session_order = session_ids
        if st.session_state.session_id not in session_ids:
            st.session_state.session_id = session_ids[0]
            st.session_state.messages = api_client.get_chat_history(
                session_ids[0],
                st.session_state.access_token,
            )
        if st.session_state.session_selector != st.session_state.session_id:
            st.session_state.session_selector = st.session_state.session_id
        st.selectbox(
            "选择会话",
            session_ids,
            key="session_selector",
            format_func=lambda value: next(
                (
                    item.get("title") or "新会话"
                    for item in sessions
                    if str(item["id"]) == value
                ),
                "新会话",
            ),
            on_change=switch_chat_session,
            args=(api_client,),
        )

    if st.button("新建会话", use_container_width=True):
        try:
            created = api_client.create_chat_session(
                st.session_state.access_token
            )
        except ChatApiError as exc:
            st.error(str(exc))
        else:
            st.session_state.session_id = str(created["id"])
            st.session_state.messages = []
            st.rerun()
    if st.button(
        "删除当前会话",
        use_container_width=True,
        disabled=st.session_state.session_id is None,
    ):
        try:
            api_client.delete_chat_session(
                st.session_state.session_id,
                st.session_state.access_token,
            )
        except ChatApiError as exc:
            st.error(str(exc))
        else:
            st.session_state.session_id = None
            st.session_state.messages = []
            st.rerun()
    if st.button("退出登录", use_container_width=True):
        st.session_state.access_token = None
        st.session_state.messages = []
        st.session_state.session_id = None
        st.rerun()

if st.session_state.session_id is None:
    st.warning("暂时没有可用的聊天会话。")
    st.stop()

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

if prompt := st.chat_input("输入消息"):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        try:
            reply = st.write_stream(
                get_api_client(CLIENT_API_VERSION).stream_chat(
                    prompt,
                    st.session_state.session_id,
                    st.session_state.access_token,
                )
            )
        except ChatApiError as exc:
            st.error(str(exc))
        else:
            st.session_state.messages.append(
                {"role": "assistant", "content": reply}
            )
