# LangChain 上下文压缩工具参考

> 文档定位：基于项目当前环境，整理 LangChain/LangGraph 能用于上下文压缩的工具、行为差异和最小示例。策略层设计见 [上下文压缩策略总结](./上下文压缩策略总结.md)。
>
> 版本基线：LangChain `1.3.14`、LangGraph `1.2.10`。API 可能随依赖升级变化，实施前应重新核对安装版本。

## 当前实现

当前陪聊 Agent 使用 `create_agent`、System Prompt 和 PostgreSQL Checkpointer，`tools=[]`，并接入自定义 `ConversationSummaryMiddleware`。

这意味着：

- Checkpointer 自身不会主动控制状态大小，但会保存中间件返回的“摘要 + 近期原文”消息状态。
- 业务表 `chat_messages` 保存完整消息，但它不是模型上下文压缩工具。
- 中间件使用 LangChain middleware hook、`count_tokens_approximately`、`RemoveMessage` 和 `REMOVE_ALL_MESSAGES` 完成第一层压缩。
- 默认达到约 `5000` 个近似 token 时触发，近期原文目标预算为 `1800`；这两个值可以通过环境变量调整。
- 摘要压缩作为会话 Agent 的必选基础能力始终装配，不提供关闭开关。

项目依赖范围允许 LangChain 1.x；本文所有签名和行为以本地实际安装版本为准，而不是泛指所有历史版本。

## 已确认决策

以下是第一版已经落实的工具选型结论；其他工具仍只作为后续参考：

1. 第一版使用自定义 `ConversationSummaryMiddleware`，保留与 `SummarizationMiddleware` 相同的核心模式：token 触发、总结旧历史、保留近期原文。
2. 触发条件优先使用绝对 token 数；项目支持自定义模型和 `base_url`，模型 profile 不一定完整，暂不依赖 fraction。
3. `chat_messages` 继续作为完整会话档案；是否压缩只影响 Agent 工作状态。
4. 内置总结失败的行为不满足“失败时保持原状态”的要求，因此当前自定义实现只在总结成功且非空后返回替换更新。
5. `ContextEditingMiddleware` 当前不是优先项，因为它主要清理工具调用结果，而当前 Agent 没有工具。
6. Checkpointer、Store 和旧版 `Conversation*Memory` 不归类为当前的压缩实现。

## 一、工具总览

| 工具 | 主要用途 | 触发方式 | 是否持久修改 Agent 消息状态 | 当前项目相关性 |
| --- | --- | --- | --- | --- |
| `SummarizationMiddleware` | 将旧消息总结为摘要，保留近期消息 | token、消息数、上下文比例或组合条件 | 是；返回消息删除与替换更新，经 Checkpointer 保存 | 高，但需定制摘要和失败保护 |
| `ContextEditingMiddleware` | 在模型调用前编辑请求上下文 | 由具体 `ContextEdit` 决定 | 本版本内置实现不写回持久状态 | 当前低，未来工具增多后有用 |
| `ClearToolUsesEdit` | 清理较旧的工具输入与结果 | token 阈值 | 否，仅改变当次模型请求中的副本 | 当前无直接收益，`tools=[]` |
| `trim_messages` | 按 token 或消息边界截取窗口 | 调用方主动调用 | 工具本身不会；取决于调用方是否写回 state | 高，可用于近期窗口和简单第一步 |
| `filter_messages` | 按类型、名称、ID 或工具调用筛选消息 | 调用方主动调用 | 否 | 中，适合删除明确噪声 |
| `merge_message_runs` | 合并连续同类型消息 | 调用方主动调用 | 否 | 低到中，属于规范化而非语义压缩 |
| `count_tokens_approximately` | 估算消息、图片和工具 schema 的 token | 调用方主动调用 | 否 | 高，可作为触发器，但需中文校准 |
| `RemoveMessage` / `REMOVE_ALL_MESSAGES` | 在 LangGraph 消息状态中删除指定消息或全部消息 | 作为 state update 返回 | 是，前提是 state 使用 `add_messages` reducer | 高，是自定义持久压缩的底层能力 |
| `before_model` / `wrap_model_call` | 自定义触发、裁剪、总结、回退和观测 | 每次模型调用前或调用包装阶段 | 可持久也可临时，取决于返回 state update 还是覆盖 request | 高；当前通过异步 `before_model` hook 实现 |

判断“是否持久”的关键不在于有没有调用裁剪函数，而在于结果进入哪里：

- 仅覆盖 `ModelRequest.messages`：只影响当前模型调用，是临时上下文变换。
- 返回 `{"messages": ...}` 作为 Agent state update：修改线程状态，可由 Checkpointer 持久化。
- 只修改 `chat_messages`：属于业务数据操作，不等同于 Agent 状态压缩；本方案不这样做。

### 当前项目采用的工具组合

当前实现位于 `backend/app/agents/chat_agent/middleware/context_compression.py`，组合关系如下：

```text
AgentMiddleware.abefore_model
    ├─ count_tokens_approximately：判断是否达到软阈值
    ├─ HumanMessage 边界：保留近期完整对话轮次
    ├─ Jinja2 摘要 System Prompt：定义需要保留和禁止推断的信息
    ├─ 旧消息 + 只读近期上下文：生成经过校正的陪聊摘要
    ├─ BaseChatModel.ainvoke：执行摘要调用
    └─ RemoveMessage(REMOVE_ALL_MESSAGES)：写入摘要和近期原文
```

总结调用带有 `lc_source=companion_summary` 元数据；流式 Chat Agent 会过滤这类内部事件。异常和空摘要都会返回 `None`，不修改当前 state。近期上下文只进入摘要调用作为校正依据，状态替换后仍保留原文，不会被摘要替代。

摘要 System Prompt 独立保存在 `prompts/context_summary_system_prompt.jinja2`，通过 `render_context_summary_system_prompt()` 渲染后注入中间件。这样调整摘要内容不需要修改压缩控制流。

`ConversationSummaryMiddleware(model)` 在内部渲染摘要 Prompt 并读取压缩阈值；调用方不拼装这些业务配置。Chat Agent 只通过中间件列表声明是否启用它。

当前模板采用“Role、Downstream Agent、Objective、Selection Policy、Truth Boundaries、Output Structure、Output Contract”的组织方式。它面向陪聊连续性选择信息，但通过事实/感受/担忧/推测分离和固定输出结构控制失真。

## 二、`SummarizationMiddleware`

### 能做什么

`SummarizationMiddleware` 在模型调用前检查消息规模。达到条件时，它总结较旧消息，用一条摘要消息替换旧历史，并保留由 `keep` 指定的近期消息。

当前版本的简化签名：

```text
SummarizationMiddleware(
    model,
    *,
    trigger=None,
    keep=("messages", 20),
    token_counter=count_tokens_approximately,
    summary_prompt=DEFAULT_SUMMARY_PROMPT,
    trim_tokens_to_summarize=4000,
)
```

`trigger` 与 `keep` 支持：

- `("tokens", 12000)`：达到绝对 token 数。
- `("messages", 100)`：达到消息数量。
- `("fraction", 0.8)`：达到模型最大输入窗口的一定比例。
- `{"tokens": 12000, "messages": 40}`：同一个字典中的条件是 AND。
- `[('tokens', 12000), ('messages', 100)]`：列表中的条件是 OR。

上面的数值只是 API 示意，不是本项目已确认配置。

### 最小示例

```python
from langchain.agents import create_agent
from langchain.agents.middleware import SummarizationMiddleware

summary_prompt = """你负责压缩陪聊会话的旧历史。
只记录用户明确表达的事实、重要人物与关系、情绪变化、当前需要、
偏好与边界、已尝试事项及反馈、未完话题和明确标记的不确定项。
不要诊断用户，不要把推测写成事实。

待总结消息：
{messages}
"""

agent = create_agent(
    model=chat_model,
    tools=[],
    system_prompt=system_prompt,
    checkpointer=checkpointer,
    middleware=[
        SummarizationMiddleware(
            model=summary_model,
            trigger=("tokens", COMPRESSION_TRIGGER_TOKENS),
            keep=("tokens", RECENT_CONTEXT_TOKENS),
            summary_prompt=summary_prompt,
        )
    ],
)
```

`COMPRESSION_TRIGGER_TOKENS` 和 `RECENT_CONTEXT_TOKENS` 应由配置和真实会话评测确定，不应直接复制示例数字。

### 当前版本的重要行为

达到阈值后，中间件会返回类似以下 state update：

```python
{
    "messages": [
        RemoveMessage(id=REMOVE_ALL_MESSAGES),
        summary_message,
        *preserved_messages,
    ]
}
```

因此它不是只对这一轮临时裁剪，而是会替换 Agent 的消息状态；启用 Checkpointer 后，新状态会进入该线程的后续轮次。

还需要注意：

- 摘要被包装成 `HumanMessage`，正文前会加英文提示 `Here is a summary of the conversation to date:`，并带有 `lc_source="summarization"` 元数据。
- 默认摘要 Prompt 使用 `SESSION INTENT`、`SUMMARY`、`ARTIFACTS`、`NEXT STEPS` 等任务执行型字段，不适合直接表示陪聊关系和情绪脉络。
- `trim_tokens_to_summarize` 默认是 4000。待总结旧历史如果更长，传给总结模型的内容自身还会先被裁剪，可能在总结前就遗漏更早的信息。
- 当前版本捕获总结异常后，会返回形如 `Error generating summary: ...` 的文本，后续仍可能把它作为摘要写入替换状态。这与本项目期望的“失败时不修改原状态”不一致。
- Fraction 需要知道模型的最大输入 token。自定义模型地址或未识别模型可能缺少可靠 profile，应先使用绝对 token 阈值。

结论：内置中间件适合快速验证总体机制，但不能不加评测和保护就直接用于生产陪聊会话。

## 三、`trim_messages`

`trim_messages` 是纯消息处理函数，用于保留开头或结尾的一段消息。它支持按 token 预算工作，并尽量维持合法的消息序列。

当前版本的主要参数：

```text
trim_messages(
    messages,
    *,
    max_tokens,
    token_counter,
    strategy="last",
    allow_partial=False,
    end_on=None,
    start_on=None,
    include_system=False,
    text_splitter=None,
)
```

### 最小示例：构造临时近期窗口

```python
from langchain_core.messages import trim_messages

recent_messages = trim_messages(
    messages,
    max_tokens=RECENT_CONTEXT_TOKENS,
    token_counter="approximate",
    strategy="last",
    allow_partial=False,
    start_on="human",
)
```

这个调用只返回一个新列表，不会自动更新 Checkpointer。可以在 `wrap_model_call` 中仅把它交给当前模型，形成临时窗口；也可以配合 `RemoveMessage` 把结果写回 state。两种方式的持久化语义不同，实施时必须明确选择。

陪聊场景通常建议 `allow_partial=False`，避免从一条用户消息中间截断。工具型 Agent 还需要保证 AI tool call 与对应 ToolMessage 不被拆开；当前陪聊 Agent 没有工具，约束较简单。

## 四、筛选、合并和 token 统计

### `filter_messages`

可以按照消息类型、名称、ID 或工具调用进行包含/排除。例如过滤系统生成的特定噪声消息：

```python
from langchain_core.messages import filter_messages

filtered = filter_messages(
    messages,
    exclude_names=["debug_context"],
)
```

它不判断语义价值。若没有稳定、可解释的筛选标签，不应依靠它猜测哪些陪聊内容不重要。

### `merge_message_runs`

它把连续的同类型消息合并，可减少消息包装开销并规范化输入，但不会真正理解或总结内容。对由流式输入、消息迁移或人工拼接产生的连续同角色消息较有用。

```python
from langchain_core.messages import merge_message_runs

normalized = merge_message_runs(messages, chunk_separator="\n")
```

### `count_tokens_approximately`

它根据字符数、每条消息额外开销、图片和可选工具 schema 估算 token，可用于低成本触发判断：

```python
from langchain_core.messages.utils import count_tokens_approximately

estimated_tokens = count_tokens_approximately(messages)
```

默认估算参数包含 `chars_per_token=4.0`。中文字符和不同模型 tokenizer 的对应关系可能与该默认假设不同，所以需要拿真实中文会话与目标模型 tokenizer 或供应商计数结果做校准。重点是留出安全余量，而不是把近似值当作精确计费数据。

## 五、`ContextEditingMiddleware` 与 `ClearToolUsesEdit`

`ContextEditingMiddleware` 是一个可组合的上下文编辑框架。当前内置的 `ClearToolUsesEdit` 在 token 达到阈值时清理较旧工具调用的参数或结果，同时保留最近若干次工具使用。

```python
from langchain.agents.middleware import (
    ClearToolUsesEdit,
    ContextEditingMiddleware,
)

context_editing = ContextEditingMiddleware(
    edits=[
        ClearToolUsesEdit(
            trigger=100_000,
            keep=3,
            clear_tool_inputs=False,
            placeholder="[已清理旧工具结果]",
        )
    ],
    token_count_method="approximate",
)
```

在当前安装版本中，这类编辑应用于模型请求消息的副本，不返回持久 state update，因此不会直接改写 Checkpointer 中的原消息。它适合减少单轮模型输入中的工具结果体积。

当前陪聊 Agent 的 `tools=[]`，没有旧工具结果可清理，所以不应为了“已经使用压缩工具”而引入它。未来增加搜索、日历或长文档工具后，再评估这层能力。

## 六、`RemoveMessage` 与 `REMOVE_ALL_MESSAGES`

LangGraph 的消息 state 通常使用 `add_messages` reducer。由于这个 reducer 默认是追加/合并语义，要删除历史需要返回 `RemoveMessage`：

```python
from langchain.messages import RemoveMessage
from langgraph.graph.message import REMOVE_ALL_MESSAGES

state_update = {
    "messages": [
        RemoveMessage(id=REMOVE_ALL_MESSAGES),
        *replacement_messages,
    ]
}
```

也可以传入某条消息的实际 ID，只删除指定消息。`REMOVE_ALL_MESSAGES` 的当前值是内部哨兵字符串 `"__remove_all__"`，调用方应使用常量，不应硬编码该字符串。

这是一项底层状态操作，不负责选择该删什么，也不验证替换摘要是否正确。错误使用可能永久改变该线程后续看到的工作状态，因此必须先生成并校验替换内容，再返回删除更新。

## 七、自定义中间件

内置工具无法表达陪聊摘要结构、失败时不写回、业务指标等要求时，可以使用 `before_model` 或 `wrap_model_call`。

- `before_model` 可以返回 state update，适合持久压缩。
- `wrap_model_call` 可以用 `request.override(messages=...)` 临时改变本次输入，适合窗口裁剪、动态选模或请求级观测。
- 自定义逻辑必须明确自己是在改“当前请求”还是“持久线程状态”。

### 最小示例：失败时不替换状态

以下代码只展示关键控制流，不是可直接提交的完整实现：

```python
from langchain.agents.middleware import before_model
from langchain_core.messages import HumanMessage, RemoveMessage
from langchain_core.messages.utils import count_tokens_approximately
from langgraph.graph.message import REMOVE_ALL_MESSAGES


@before_model
def compress_safely(state, runtime):
    messages = state["messages"]
    if count_tokens_approximately(messages) < COMPRESSION_TRIGGER_TOKENS:
        return None

    old_messages, recent_messages = split_for_summary(
        messages,
        keep_tokens=RECENT_CONTEXT_TOKENS,
    )

    try:
        summary = create_companion_summary(summary_model, old_messages)
        validate_companion_summary(summary)
    except Exception:
        record_compression_failure(runtime)
        return None  # 保持原消息状态，不写入错误摘要

    record_compression_success(messages, summary, recent_messages)
    return {
        "messages": [
            RemoveMessage(id=REMOVE_ALL_MESSAGES),
            HumanMessage(
                content=f"【此前会话摘要】\n{summary}",
                additional_kwargs={"source": "companion_summary"},
            ),
            *recent_messages,
        ]
    }
```

这里的 `split_for_summary`、`create_companion_summary`、校验和观测函数需要在实现阶段定义。示例的重点是顺序：先生成、再校验、最后才返回删除与替换更新。任何异常都返回 `None`，避免把可用历史覆盖掉。

还需要考虑并发：同一 `thread_id` 如果同时收到多个请求，两个压缩操作可能基于不同版本的消息状态。实现时需要沿用 Checkpointer/服务层已有的会话串行或并发控制，不应仅依赖摘要 Prompt 解决状态竞争。

## 八、不应混淆的能力

### Checkpointer

Checkpointer 让同一线程在多次调用间保留 state，属于短期状态持久化。它不会自动总结、裁剪或限制上下文；压缩产生的新 state 可以由它保存。

### Store

LangGraph Store 用于跨线程、跨会话的长期数据保存。它可以承载长期记忆，但“把什么写入长期记忆”与“怎样缩短当前线程上下文”是两个不同决策。

### `Conversation*Memory`

旧资料常见 `ConversationBufferWindowMemory`、`ConversationTokenBufferMemory`、`ConversationSummaryMemory` 和 `ConversationSummaryBufferMemory`。它们属于较早的 LangChain memory 抽象，在本项目当前安装环境中不是 `create_agent` 的推荐集成路径，也没有从当前包中找到这些类。新实现应优先使用 Agent middleware、LangGraph state 和 Checkpointer，不按旧教程引入一套并行状态模型。

### Provider tool search 与 PII middleware

Provider tool search 可以减少一次请求携带的工具 schema；PII middleware 用于脱敏。它们都可能减少或改变输入内容，但目标分别是工具发现和隐私保护，不应当作一般会话压缩策略。

## 九、如何选择

```text
只需限制近期消息长度？
    └─ trim_messages

需要保留旧历史语义？
    └─ SummarizationMiddleware
       └─ 陪聊摘要、严格失败回退或独立 state 字段要求较高时：自定义 middleware

主要问题是旧工具结果太大？
    └─ ContextEditingMiddleware + ClearToolUsesEdit

只需删除明确类型或 ID 的噪声？
    └─ filter_messages / RemoveMessage

需要跨会话长期记忆？
    └─ 单独设计 Store/业务记忆，不把它等同于压缩
```

对当前陪聊 Agent，目前进展和下一步顺序是：

1. 已定义陪聊摘要规则并接入自定义 middleware 与 Checkpointer。
2. 已实现 token 触发、完整轮次保留、失败回退和流式事件过滤。
3. 下一步使用真实中文长会话校准 token 估算、`5000` 触发值和 `1800` 保留值。
4. 评测多次重复摘要后的事实漂移、连续性和额外首 token 延迟。
5. 只有出现明确需求后，再添加工具结果清理、语义筛选或长期记忆等其他层。

## 十、官方参考

- [LangChain：Short-term memory](https://docs.langchain.com/oss/python/langchain/short-term-memory)
- [LangChain：Built-in middleware](https://docs.langchain.com/oss/python/langchain/middleware/built-in)
- [LangChain：Context engineering](https://docs.langchain.com/oss/python/langchain/context-engineering)
- [LangChain：Custom middleware](https://docs.langchain.com/oss/python/langchain/middleware/custom)
- [LangGraph：Add and manage memory](https://docs.langchain.com/oss/python/langgraph/add-memory)

这些链接说明通用能力；本文关于默认值、异常处理和是否写回 state 的判断，额外以本项目安装版本的函数签名和源码行为为准。

## 待讨论问题

1. 当前自定义实现是否长期保留，还是在 LangChain 内置失败行为变化后收敛回 `SummarizationMiddleware`。
2. 当前摘要作为一条带来源标记的 `HumanMessage` 放入 `messages`；未来是否扩展 Agent state，单独保存结构化摘要。
3. 主模型与总结模型是否共用实例；如果分开，如何选择成本、速度和质量平衡。
4. token 计数使用近似函数、模型 tokenizer 还是供应商返回的 usage 数据。
5. 当前自定义实现不预裁剪待总结旧消息；模型或软预算变化后是否需要增加独立的总结输入上限。
6. 当前只做非空检查；后续摘要验证采用结构校验、事实回放还是第二模型检查。
7. 压缩事件需要记录哪些指标，是否需要保存摘要版本与被替换消息范围。
8. LangChain 升级后如何对中间件的默认 Prompt、异常处理和状态更新行为做回归检查。
