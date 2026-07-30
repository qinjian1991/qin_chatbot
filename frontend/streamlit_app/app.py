import os

import streamlit as st

from client import ChatApiClient, ChatApiError


@st.cache_resource
def get_api_client() -> ChatApiClient:
    """Create one reusable backend client for the Streamlit process."""
    return ChatApiClient(
        base_url=os.getenv("CHAT_API_BASE_URL", "http://127.0.0.1:8000"),
        timeout=float(os.getenv("CHAT_API_TIMEOUT", "60")),
    )


st.set_page_config(page_title="Qin Chatbot", page_icon="💬")
st.title("Qin Chatbot")

if "messages" not in st.session_state:
    st.session_state.messages = []

with st.sidebar:
    st.subheader("会话")
    if st.button("清空对话", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

if prompt := st.chat_input("输入消息"):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        try:
            reply = st.write_stream(get_api_client().stream_chat(prompt))
        except ChatApiError as exc:
            st.error(str(exc))
        else:
            st.session_state.messages.append(
                {"role": "assistant", "content": reply}
            )
