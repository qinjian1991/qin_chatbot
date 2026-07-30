# Qin Chatbot

一个用于学习 LangChain、LangGraph 与 Agent 开发的聊天机器人项目。

## 当前进度

- FastAPI 后端项目结构
- 健康检查接口：`GET /health`
- OpenAI-compatible 模型配置
- LangChain `create_agent` 简单聊天接口：`POST /api/v1/chat`
- SSE 流式聊天接口：`POST /api/v1/chat/stream`
- Streamlit 聊天界面和独立 API Client

## 本地运行

安装依赖：

```powershell
uv sync --dev
```

项目已在 `pyproject.toml` 中将 uv 默认软件源配置为阿里云 PyPI 镜像，无需额外指定 `--index-url`。

复制环境变量示例并填写你的模型配置：

```powershell
Copy-Item .env.example .env
```

`OPENAI_BASE_URL` 可以指向任何实现 OpenAI Chat Completions 兼容接口的服务。

启动后端：

```powershell
uv run fastapi dev backend/app/main.py
```

另开一个终端启动前端：

```powershell
uv run streamlit run frontend/streamlit_app/app.py
```

访问：

- 健康检查：http://127.0.0.1:8000/health
- API 文档：http://127.0.0.1:8000/docs

聊天请求示例：

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8000/api/v1/chat `
  -ContentType 'application/json' `
  -Body '{"message":"你好，请介绍一下你自己"}'
```

运行测试：

```powershell
uv run pytest
```

## 目录结构

```text
backend/app/
├── agents/
│   └── chat_agent/ # 可扩展的聊天 Agent Python 包
├── api/          # HTTP 路由
├── core/         # 配置、日志等基础设施
└── main.py       # FastAPI 应用入口
frontend/
└── streamlit_app/ # Streamlit 页面与后端 API Client
tests/             # 自动化测试
```
