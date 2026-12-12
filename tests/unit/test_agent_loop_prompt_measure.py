"""agent_loop: LLM 호출 입력을 부분별 글자 수로 나누는 measure_prompt 를 검증한다."""

from ash_industry.model_layer.model_types import (
    AssistantMessage,
    LLMContext,
    ModelConfig,
    TextContent,
    Tool,
    UserMessage,
)
from ash_industry.agent_layer.prompt_measure import measure_prompt, turn_manifest

TOOL = Tool(name="bash", description="d", parameters={"type": "object", "properties": {}})


def test_splits_system_thought_tools_and_memory_blocks_in_order() -> None:
    context = LLMContext(
        system_prompt="persona",
        system_suffix="THOUGHT",
        tools=[TOOL],
        messages=[
            UserMessage(content="[핵심 사실]\n- a"),
            UserMessage(content="[장기 기억]\n- b"),
            UserMessage(content="[장기 기억] - c"),
            UserMessage(content="안녕"),
            AssistantMessage(content=[TextContent(text="네")]),
        ],
    )

    sizes = measure_prompt(context)

    assert list(sizes) == ["system", "inner_thought", "tools", "[핵심 사실]", "[장기 기억]", "user", "assistant"]
    assert (sizes["system"], sizes["inner_thought"], sizes["user"]) == (7, 7, 2)
    assert sizes["[장기 기억]"] == len("[장기 기억]\n- b") + len("[장기 기억] - c")
    assert sizes["tools"] > 0 and sizes["assistant"] > 0


def test_empty_context_has_zero_fixed_parts() -> None:
    sizes = measure_prompt(LLMContext(messages=[]))

    assert sizes == {"system": 0, "inner_thought": 0, "tools": 0}


def test_turn_manifest_changes_with_model_prompt_or_tools_only() -> None:
    model = ModelConfig(provider="anthropic", model="claude-sonnet")
    base = turn_manifest(model, "persona", [TOOL])

    assert base["model"] == "claude-sonnet" and base["provider"] == "anthropic"
    assert turn_manifest(model, "persona", [TOOL]) == base
    assert turn_manifest(model, "persona v2", [TOOL])["prompt_sha"] != base["prompt_sha"]
    assert turn_manifest(model, "persona", [])["tools_sha"] != base["tools_sha"]
    assert turn_manifest(model, None, [TOOL])["prompt_sha"] == turn_manifest(model, "", [TOOL])["prompt_sha"]
