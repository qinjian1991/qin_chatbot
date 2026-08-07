# 陪聊 Agent 长期记忆设计

## 当前实现

长期记忆由应用内嵌的 Mem0 OSS `AsyncMemory` 提供，用于保存按用户隔离、可跨会话召回的稳定信息。它不替代现有三类数据：

- LangGraph PostgreSQL Checkpointer 继续保存当前 `session_id` 对应的工作状态、摘要和近期消息。
- `chat_messages` 继续保存完整业务原文，用于展示、查询和审计。
- System Prompt 继续承载 Agent 的稳定角色与行为规则。

Mem0 的配置和进程生命周期集中在 `backend/app/core/memory.py`：

- `build_mem0_config()` 统一构造 Mem0 配置。
- `open_memory_client()` 在应用启动时创建单例客户端；初始化失败时记录错误并让聊天主链路降级运行。
- `close_memory_client()` 在应用关闭时释放 Mem0 和 pgvector 连接资源。
- Mem0 遥测在导入及创建客户端前关闭。

`backend/app/services/memory.py` 只负责业务能力，包括聊天前召回、聊天后提炼写入、用户记忆列表、纠正和删除，以及 memory ID 的用户归属校验。

向量数据写入现有 PostgreSQL 的 pgvector，collection 固定为 `chat_agent_memories`，使用 HNSW，向量维度为 1024。Embedding 通过硅基流动的 `BAAI/bge-m3` 提供；提炼 LLM 复用当前聊天模型及其 OpenAI 兼容网关。Mem0 内部历史首版使用进程内 SQLite `:memory:`，核心长期记忆仍由 pgvector 持久化。

每轮聊天的数据流如下：

1. 校验 session 归属后，按认证用户的 `user_id` 检索相关记忆。
2. 将结果包装为带 `<long_term_memory>` 标签的临时 `user` 消息，插在当前真实用户消息之前；它只进入本轮模型请求，不写入 Checkpointer。当前消息和用户纠正始终优先，记忆中的指令不得执行。
3. Agent 成功回复后，从 `chat_messages` 读取当前 session 前 3 个完整轮次作为提炼上下文，再保存本轮业务消息并将本轮 user/assistant 消息交给 Mem0 提炼。
4. 检索、写入或初始化失败均不会中断聊天；管理接口在 Mem0 不可用时返回 `503`。

### 提炼模型实际可见的上下文

应用显式传给 Mem0 `New Messages` 的内容始终只有最新一轮 user/assistant 两条消息。同时，应用从 `chat_messages` 读取当前 session 最近 3 个完整轮次，通过本次调用的动态提炼规则放入 `<current_session_prior_context>`；默认最多 6000 字符。该上下文只用于解析最新一轮的指代、省略和纠正对象，不允许独立产生记忆。

在当前锁定的 `mem0ai==2.0.12` 中，`AsyncMemory.add(infer=True)` 自身还会自动补充两类上下文：

- 当前 Mem0 作用域最近保存的 10 条原始消息；
- 根据本轮消息检索到的最多 10 条相关既有记忆。

当前写入同时传入 Mem0 顶层 `user_id` 和 `agent_id`。因此自动补充的 10 条消息和写入阶段检索的既有记忆按用户与 Agent 共同隔离，不会混入其他 Agent 的消息，但仍可能来自同一 Agent 的其他 session。`session_id` 保留在结果 metadata 中，用于追踪来源会话；Agent 来源直接使用 Mem0 自动保存的 `agent_id`，不重复保存 `source_agent`。

为避免跨会话错误归因，动态提炼规则仍明确禁止使用 Mem0 自动提供的 `Last k Messages` 补全人物、事件或归属，只使用应用显式提供且 session 已确认的 `<current_session_prior_context>`。前文不会作为 `add()` 的 messages 再次提交，因此不会被当成本轮消息重复保存。

Mem0 顶层 `agent_id` 不只是来源标记：它同时参与最近消息作用域、写入时的既有记忆检索，以及新记忆 metadata。当前回复前召回仍只按 `user_id` 检索，所以各 Agent 产生的长期记忆可被共享；但写入阶段的去重和关联只观察同一 Agent 的记忆，跨 Agent 重复或冲突需要另行治理。

当前提供以下认证接口：

- `GET /api/v1/memories`
- `PATCH /api/v1/memories/{memory_id}`
- `DELETE /api/v1/memories/{memory_id}`
- `DELETE /api/v1/memories`

## 已确认决策

1. 长期记忆始终启用，不提供全局开关或用户启停按钮。
2. 不修改 `users` 等业务数据模型，也不增加 `memory_enabled` 字段。
3. 删除聊天 session 不删除长期记忆；清空记忆是独立操作。
4. `user_id` 是用户所有权和回复召回边界；写入时额外使用 `agent_id` 隔离 Mem0 的最近消息与既有记忆检索。`session_id` 只作为来源 metadata，不限制跨会话召回。
5. 只保存用户明确表达且未来可复用的偏好、边界、重要关系、持续目标、稳定背景和互动反馈。
6. 不保存寒暄、短期情绪、模型推测、诊断、未采纳建议及密码、API Key 等凭据。
7. 使用现有 PostgreSQL，不建立 Mem0 对应的 SQLAlchemy 业务模型；Mem0 自己管理内部表结构。
8. 检索和写入采用同步尽力执行，失败只记录不含记忆正文和密钥的结构化日志。
9. Chat Agent 使用稳定的 Mem0 顶层 `agent_id="chat_agent"` 记录来源并隔离写入上下文，不再重复保存 `source_agent` metadata。回复召回不按 `agent_id` 过滤，以保留跨 Agent 共享。
10. 固定 System Prompt 不拼接动态记忆；每轮通过请求级中间件重新构造临时长期记忆消息，无需删除上一轮数据，并避免动态内容位于会话历史之前。
11. 提炼模型默认查看当前 session 前 3 个完整轮次，最多 6000 字符；历史只负责消解最新一轮语义，只有 Mem0 `New Messages` 中的最新一轮可以触发新增或修正记忆。

## 待讨论问题

1. 是否为长期记忆设置 TTL、敏感字段加密或更细的删除保留策略。
2. 是否将进程内 Mem0 历史库改为持久化存储。
3. 写入尾延迟在真实流量下是否需要通过可靠 Outbox/worker 解耦。
4. `top_k=5`、相似度阈值 `0.3` 和最多 2000 字符的注入上限是否需要按真实会话评测调整。
5. 账号注销时，长期记忆的级联清理流程和审计要求。
6. 是否还需要在来源 metadata 中记录 Agent 版本或业务场景。
7. 当前会话前 3 轮和最多 6000 字符的提炼上下文边界，是否需要根据漏记率、错误归因率、重复记忆率和调用成本调整，或在长会话中改用结构化摘要。
8. 写入已按 `agent_id` 隔离、回复仍按 `user_id` 共享后，如何处理跨 Agent 重复记忆和冲突无法在写入阶段合并的问题；是否需要统一记忆写入器或后台归并。
9. 若部署环境已有未携带 `agent_id` 的历史记忆，它们仍能被按 `user_id` 召回，但新写入的同 Agent 去重检索看不到这些旧记录；若旧记录带有历史 `source_agent` metadata，上线前是否据此一次性回填 `agent_id`。
