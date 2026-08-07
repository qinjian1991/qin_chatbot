# Qin Chatbot

一个用于学习 LangChain、LangGraph 与 Agent 开发的聊天机器人项目。

## 当前进度

- FastAPI 后端项目结构
- 健康检查接口：`GET /health`
- OpenAI-compatible 模型配置
- LangChain `create_agent` 简单聊天接口：`POST /api/v1/chat`
- PostgreSQL Checkpointer 会话状态持久化
- SSE 流式聊天接口：`POST /api/v1/chat/stream`
- Streamlit 聊天界面和独立 API Client

## 本地运行

安装依赖：

```powershell
uv sync --dev
```

项目已在 `pyproject.toml` 中将 uv 默认软件源配置为华为云 PyPI 镜像，无需额外指定 `--index-url`。

复制环境变量示例并填写你的模型配置：

```powershell
Copy-Item .env.example .env
```

`OPENAI_BASE_URL` 可以指向任何实现 OpenAI Chat Completions 兼容接口的服务。
配置 `DATABASE_HOST`、`DATABASE_PORT`、`DATABASE_USER`、
`DATABASE_PASSWORD` 和 `DATABASE_NAME` 后，后端会在启动时连接 PostgreSQL
并自动创建 LangGraph checkpoint 表。连接池大小可通过 `DATABASE_POOL_SIZE`
和 `DATABASE_MAX_OVERFLOW` 调整。

`JWT_SECRET_KEY` 是必填项，至少使用 32 字节的随机值。可以通过以下命令生成：

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

认证接口：

- `POST /api/v1/auth/register`：注册用户
- `POST /api/v1/auth/login`：登录并取得 Bearer Token
- `GET /api/v1/auth/me`：读取当前用户

聊天会话接口：

- `POST /api/v1/chat-sessions`：创建会话
- `GET /api/v1/chat-sessions`：获取当前用户的所有未删除会话
- `DELETE /api/v1/chat-sessions/{session_id}`：删除会话
- `GET /api/v1/chat-sessions/{session_id}/messages`：分页获取历史消息

历史消息接口支持 `limit`（1～200）和 `before_id` 游标参数。聊天接口会验证
会话归属，并在模型成功响应后保存用户消息和助手消息。

除注册、登录、健康检查和 API 文档外，其他接口都需要请求头：

```text
Authorization: Bearer <access_token>
```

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
  -Headers @{Authorization="Bearer <access_token>"; "X-Session-ID"="123e4567-e89b-12d3-a456-426614174000"} `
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
