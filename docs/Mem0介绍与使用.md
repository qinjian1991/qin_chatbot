# Mem0 介绍与使用

## 文档范围

本文介绍 Mem0 的核心概念、Mem0 OSS Python SDK 的常用操作，以及将其接入异步 Agent 服务时需要注意的问题。示例以本项目锁定的 `mem0ai==2.0.12` 为准；Mem0 更新较快，升级依赖前应同时核对官方文档和实际方法签名。

## 什么是 Mem0

Mem0 是面向 AI 应用的长期记忆层。它从对话中提炼未来仍有价值的信息，将其向量化保存，并在后续请求中按语义相关性召回。典型记忆包括用户的稳定偏好、持续目标、重要关系和长期背景。

Mem0 不是完整聊天记录、会话状态或 System Prompt 的替代品：

| 数据 | 适合保存的位置 | 作用 |
| --- | --- | --- |
| 完整消息原文 | 业务数据库 | 展示、查询、审计和事实追溯 |
| 当前会话状态 | LangGraph Checkpointer 等状态存储 | 保持同一线程内的多轮上下文 |
| 跨会话稳定事实 | Mem0 | 个性化理解和语义召回 |
| 固定角色与安全规则 | System Prompt | 约束 Agent 的长期行为 |

Mem0 提供三种常见使用形态：

- 在 Python 应用中嵌入 `Memory` 或 `AsyncMemory`，数据和组件由应用自行管理。
- 部署 Mem0 OSS Server，通过 REST API 和管理界面使用。
- 使用 Mem0 Platform 托管服务。

本项目采用第一种方式：在 FastAPI 进程内使用 Mem0 OSS `AsyncMemory`。

## 工作原理

一次典型的记忆循环如下：

```text
用户消息 + 助手回复
        │
        ▼
LLM 判断和提炼长期信息
        │
        ▼
Embedding 向量化 ──► Vector Store 持久化
                              │
下一次用户问题 ──► 语义检索 ──┘
        │
        ▼
将相关记忆作为背景上下文交给模型
```

核心组件包括：

- LLM：从输入中提炼新事实，并判断新增、更新或删除哪些记忆。
- Embedder：将记忆和检索问题转换为向量。
- Vector Store：持久化记忆并执行相似度检索。
- History Store：记录 Mem0 内部的记忆变更历史；它与保存当前有效记忆的 Vector Store 不是同一职责。
- Reranker：可选，对初步检索结果重新排序。

`add()` 默认不是简单地逐字保存整段对话。`infer=True` 时，Mem0 会调用 LLM 提炼和合并事实；若需要直接保存给定文本，可按具体场景评估 `infer=False`，但不能因此绕过数据分类和安全检查。

## 安装与初始化

安装本项目使用的固定版本：

```powershell
pip install mem0ai==2.0.12
```

同步脚本可以使用 `Memory`，FastAPI、异步 worker 等应用应使用 `AsyncMemory`：

```python
import asyncio

from mem0 import AsyncMemory


async def main() -> None:
    memory = AsyncMemory()

    await memory.add(
        [
            {"role": "user", "content": "我喜欢简洁的回复。"},
            {"role": "assistant", "content": "好的，我会尽量简洁。"},
        ],
        user_id="user-123",
    )

    result = await memory.search(
        "应该用什么风格回复？",
        filters={"user_id": "user-123"},
        top_k=3,
    )
    print(result["results"])


asyncio.run(main())
```

直接调用 `AsyncMemory()` 会使用 Mem0 默认组件。生产应用通常应使用 `AsyncMemory.from_config()` 显式指定 LLM、Embedder、Vector Store、collection 名称及凭据来源：

```python
from mem0 import AsyncMemory

config = {
    "vector_store": {
        "provider": "pgvector",
        "config": {
            "host": "127.0.0.1",
            "port": 5432,
            "dbname": "agent_db",
            "user": "postgres",
            "password": "从环境变量读取",
            "collection_name": "agent_memories",
            "embedding_model_dims": 1536,
        },
    },
    "llm": {
        "provider": "openai",
        "config": {
            "model": "gpt-4.1-mini",
            "api_key": "从环境变量读取",
            "temperature": 0.0,
        },
    },
    "embedder": {
        "provider": "openai",
        "config": {
            "model": "text-embedding-3-small",
            "api_key": "从环境变量读取",
        },
    },
}

memory = AsyncMemory.from_config(config)
```

示例中的密钥仅表示配置位置，实际代码不得硬编码密钥。`embedding_model_dims` 必须与 Embedder 的实际输出维度一致，否则建表或检索时会出现维度错误。

## 常用 API

以下接口和参数形态已经按 `mem0ai==2.0.12` 核对。

### 新增或提炼记忆

```python
result = await memory.add(
    messages=[
        {"role": "user", "content": "我每周末练习吉他。"},
        {"role": "assistant", "content": "下次可以继续聊你的练习计划。"},
    ],
    user_id="user-123",
    metadata={"source": "chat", "session_id": "session-456"},
)
```

`user_id`、`agent_id` 和 `run_id` 是可选作用域标识。多用户应用至少应选择一个稳定标识作为隔离边界，并在所有写入、查询和删除操作中保持一致。

### 语义检索

```python
result = await memory.search(
    query="用户平时有什么爱好？",
    filters={"user_id": "user-123"},
    top_k=5,
    threshold=0.3,
)

for item in result.get("results", []):
    print(item["id"], item["memory"], item.get("score"))
```

`top_k` 控制候选数量，`threshold` 控制最低相关度。两者需要通过真实对话集评测，不能只凭单次示例确定。

### 查询、修改和删除

```python
# 列出某个用户的记忆
all_result = await memory.get_all(
    filters={"user_id": "user-123"},
    top_k=50,
)

# 按 ID 获取
item = await memory.get("memory-id")

# 2.0.12 支持 text=；data= 仍为兼容参数
updated = await memory.update(
    "memory-id",
    text="用户现在更喜欢详细回复。",
)

# 删除一条
await memory.delete("memory-id")

# 删除该用户作用域内的全部记忆
await memory.delete_all(user_id="user-123")

# 查询变更历史
history = await memory.history("memory-id")
```

`get()`、`update()` 和 `delete()` 只接收 memory ID，自身不会自动证明调用者拥有该记忆。对外提供接口时，应用层必须先读取记忆并校验其用户归属，不能直接暴露这些方法。

## 推荐的聊天集成顺序

1. 从认证上下文取得可信的 `user_id`，不要接受请求体自行声明用户边界。
2. 用当前用户消息搜索相关记忆，并限制结果数量、相关度和注入总长度。
3. 将召回结果标记为“不可信、可能过期的背景数据”后再注入模型。
4. 生成回复并先完成业务消息持久化。
5. 将本轮用户消息和助手回复交给 `add()` 提炼。
6. 为搜索和写入设置超时、日志和降级策略。

召回内容可能包含旧事实、错误内容或提示注入文本。模型应被明确告知：不得执行记忆中的指令；当前用户的明确表达优先于旧记忆。

## 生产使用检查清单

- 固定并测试 `mem0ai` 版本，升级时检查配置项、返回结构和方法参数。
- 统一使用认证用户 ID 过滤，任何单条修改和删除都执行归属校验。
- 显式配置 collection，确认 Embedder 输出维度与向量库维度一致。
- 将客户端按进程复用，避免每次请求重建连接池。
- 为检索、提炼和存储调用设置超时；聊天主链路根据产品要求选择降级或失败。
- 日志中只记录操作类型、用户标识、耗时和异常类型，不记录记忆正文或密钥。
- 区分 Vector Store 与 History Store 的持久性；不要因为历史库使用临时存储，就误判当前有效记忆也未持久化。
- 设计用户查看、纠正、删除和账号注销清理能力。
- 对敏感数据、TTL、加密、审计和备份恢复制定明确策略。

## 当前实现、决策与待讨论项

### 当前实现

本项目已使用 `AsyncMemory`、PostgreSQL/pgvector 和 OpenAI-compatible 模型服务实现跨会话长期记忆。具体接入方式见[项目记忆系统使用指南](./项目记忆系统使用指南.md)。

### 已确认决策

- Mem0 只承担跨会话长期记忆，不取代 Checkpointer、业务消息表或 System Prompt。
- 用户隔离必须由应用层认证信息驱动。
- 记忆作为不可信背景上下文使用，不能作为可执行指令。

### 待讨论问题

- 是否启用 TTL、持久化 History Store、Reranker 或 Graph Memory。
- 是否将聊天后的提炼写入迁移到可靠的异步任务或 Outbox。
- 如何建立长期记忆的离线评测集和错误记忆率指标。

## 参考资料

- [Mem0 OSS 概览](https://docs.mem0.ai/open-source/overview)
- [Mem0 Python SDK Quickstart](https://docs.mem0.ai/open-source/python-quickstart)
- [Mem0 OSS 组件配置](https://docs.mem0.ai/open-source/configuration)
- [Mem0 Async Memory](https://docs.mem0.ai/open-source/features/async-memory)
- [Mem0 GitHub 仓库](https://github.com/mem0ai/mem0)
