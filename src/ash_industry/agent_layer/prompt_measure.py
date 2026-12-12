"""[agent_layer] LLM 호출 하나의 입력을 시스템, 사고, 도구, 메시지 블록별 글자 수로 나눠 잰다."""

import json
import hashlib

from ash_industry.model_layer.model_types import LLMContext, Message, ModelConfig, Tool, UserMessage

DIGEST_CHARS = 12


def measure_prompt(context: LLMContext) -> dict[str, int]:
    """부분별 글자 수를 프롬프트에 놓이는 순서대로 돌려준다. 같은 이름의 메시지 블록은 합친다.

    system 은 고정 지시문, inner_thought 는 턴마다 바뀌는 덧붙임(`system_suffix`)이다.
    메모리가 붙인 블록은 첫 줄의 `[머리말]` 로, 나머지는 role 로 묶는다.
    """
    sizes: dict[str, int] = {
        "system": len(context.system_prompt or ""),
        "inner_thought": len(context.system_suffix or ""),
        "tools": sum(len(json.dumps(t.model_dump(), ensure_ascii=False)) for t in context.tools or []),
    }
    for message in context.messages:
        label = _label(message)
        sizes[label] = sizes.get(label, 0) + _chars(message)
    return sizes


def turn_manifest(model: ModelConfig, system_prompt: str | None, tools: list[Tool]) -> dict[str, str]:
    """턴 일화에 남길 모델과 프롬프트 판. 성패를 모델과 지시문 버전에 귀속할 수 있게 한다. 순수 함수."""
    tool_names = ",".join(sorted(t.name for t in tools))
    return {
        "model": model.model,
        "provider": model.provider,
        "prompt_sha": _digest(system_prompt or ""),
        "tools_sha": _digest(tool_names),
    }


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:DIGEST_CHARS]


def _label(message: Message) -> str:
    if isinstance(message, UserMessage) and isinstance(message.content, str):
        head = message.content.lstrip().split("\n", 1)[0]
        if head.startswith("[") and "]" in head:
            return head[: head.index("]") + 1]
    return message.role


def _chars(message: Message) -> int:
    content = message.content
    if isinstance(content, str):
        return len(content)
    return len(json.dumps([c.model_dump() for c in content], ensure_ascii=False))
