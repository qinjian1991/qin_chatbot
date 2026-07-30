# Streamlit frontend

该界面通过独立的 `client.py` 调用 FastAPI，不直接依赖 Agent 内部代码。

在项目根目录运行：

```powershell
uv run streamlit run frontend/streamlit_app/app.py
```

后端地址默认是 `http://127.0.0.1:8000`，可通过 `CHAT_API_BASE_URL` 修改。
