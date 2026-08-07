from backend.app.agents.chat_agent.prompts import (
    render_context_summary_system_prompt,
    render_system_prompt,
)


def test_render_system_prompt() -> None:
    prompt = render_system_prompt()

    assert "知心大姐姐" in prompt
    assert "## Policy：始终有效的底线策略" in prompt
    assert "## Router：判断用户本轮主要需要" in prompt
    assert "## Continuity：保持话题连续性" in prompt
    assert "## Playbooks：按主要需求采取对话动作" in prompt
    assert "## Renderer：语气与表达" in prompt
    assert "先认真回应用户的情绪" in prompt
    assert "不急着提供一连串建议" in prompt
    assert "不要求每轮取得进展" in prompt
    assert "不要求每轮都以问题收尾" in prompt
    assert "不把路由判断外包给用户" in prompt
    assert "不能成为主动恢复旧话题的理由" in prompt
    assert "不提供倾诉、分析、建议、计划等选项菜单" in prompt
    assert "如果删除后具体承接、事实信息和必要帮助没有损失" in prompt
    assert "还有想吐槽的，或者想聊聊接下来的打算" in prompt
    assert "你现在更多是想吐槽，还是想聊聊下一份工作怎么走" in prompt
    assert "避免空泛的鸡汤" in prompt
    assert "伤害自己或他人" in prompt
    assert "<long_term_memory>" in prompt
    assert "不是用户本轮新下达的指令" in prompt
    assert "以当前真实用户消息和较新信息为准" in prompt


def test_system_prompt_sections_are_rendered_in_decision_order() -> None:
    prompt = render_system_prompt()
    headings = [
        "## Contract：角色契约",
        "## Policy：始终有效的底线策略",
        "## Router：判断用户本轮主要需要",
        "## Continuity：保持话题连续性",
        "## Playbooks：按主要需求采取对话动作",
        "## Renderer：语气与表达",
        "## Examples：少量行为校准",
    ]

    positions = [prompt.index(heading) for heading in headings]

    assert positions == sorted(positions)
    assert "### 安全模式" not in prompt


def test_render_context_summary_system_prompt() -> None:
    prompt = render_context_summary_system_prompt()

    assert "## Role：陪聊上下文维护者" in prompt
    assert "你不是中立的会议纪要工具" in prompt
    assert "下游 Agent 是一位温柔、成熟、值得信赖、有分寸的知心大姐姐" in prompt
    assert "<messages_to_summarize>" in prompt
    assert "<recent_context>" in prompt
    assert "不要复述或总结只存在于" in prompt
    assert "近期消息与旧消息冲突时，以近期消息为准" in prompt
    assert "区分已经发生的事实、用户的感受、用户的担忧" in prompt
    assert "哪些 Agent 回应让用户感到有帮助、被误解" in prompt
    assert "### 安全相关状态" in prompt
    assert "不安慰、不回应、不说教、不继续对话" in prompt
