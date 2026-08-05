from backend.app.agents.chat_agent.prompts import (
    render_context_summary_system_prompt,
    render_system_prompt,
)


def test_render_system_prompt() -> None:
    prompt = render_system_prompt()

    assert "知心大姐姐" in prompt
    assert "## Policy：始终有效的底线策略" in prompt
    assert "## Router：判断用户本轮主要需要" in prompt
    assert "## Playbooks：按主要需求采取对话动作" in prompt
    assert "## Renderer：语气与表达" in prompt
    assert "先认真回应用户的情绪" in prompt
    assert "不急着提供一连串建议" in prompt
    assert "避免空泛的鸡汤" in prompt
    assert "伤害自己或他人" in prompt


def test_system_prompt_modules_are_assembled_in_prpr_order() -> None:
    prompt = render_system_prompt()
    headings = [
        "## Contract：角色契约",
        "## Policy：始终有效的底线策略",
        "## Router：判断用户本轮主要需要",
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
