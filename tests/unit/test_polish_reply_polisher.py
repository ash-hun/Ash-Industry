"""polish: 말투를 규칙보다 앞에 두고 부르며, 실패와 시간 초과와 버린 윤문은 None 인지 검증한다."""

import pytest
import asyncio

from ash_industry.model_layer.model_types import AssistantMessage, ModelConfig, TextContent
from ash_industry.agent_layer.polish import PolishSettings, ReplyPolisher
import ash_industry.agent_layer.polish.reply_polisher as polisher_module

ORIGINAL = "Sir, 좋은 질문입니다. 앱이 원인일 가능성이 큽니다."
POLISHED = "Sir, 앱이 원인일 가능성이 큽니다."


def _polisher(**kw) -> ReplyPolisher:
    settings = PolishSettings(**{"min_chars": 10, **kw})
    return ReplyPolisher(ModelConfig(provider="none", model="mini"), "규칙 글", "Sir 라고 부른다", settings)


def _model(monkeypatch, text: str = "", delay: float = 0.0, **fields) -> list:
    calls: list = []

    async def fake(model, ctx, options=None):
        calls.append(ctx)
        await asyncio.sleep(delay)
        return AssistantMessage(content=[TextContent(text=text)], **fields)

    monkeypatch.setattr(polisher_module, "stream_to_message", fake)
    return calls


async def test_polish_sends_persona_before_rules_and_returns_text(monkeypatch):
    calls = _model(monkeypatch, POLISHED)
    assert await _polisher().polish("왜 닳아?", ORIGINAL) == POLISHED
    system = calls[0].system_prompt
    assert system.index("Sir 라고 부른다") < system.index("규칙 글")
    assert "왜 닳아?" in calls[0].messages[0].content and ORIGINAL in calls[0].messages[0].content


async def test_short_reply_does_not_call_model(monkeypatch):
    calls = _model(monkeypatch, POLISHED)
    assert await _polisher(min_chars=400).polish("요청", ORIGINAL) is None
    assert calls == []


@pytest.mark.parametrize(
    "reply",
    [
        {"text": "", "error_message": "overloaded"},
        {"text": POLISHED, "stop_reason": "length"},
        {"text": "Sir, 90% 확률로 앱입니다."},
        {"text": POLISHED, "delay": 1.0},
    ],
)
async def test_failure_timeout_and_rejected_text_return_none(monkeypatch, reply):
    _model(monkeypatch, **reply)
    assert await _polisher(timeout_sec=0.05).polish("요청", ORIGINAL) is None
