"""polish 기능: 답은 바로 나가고, 뒤이어 윤문본이 오며, 기록에는 원문만 남는다."""

import pytest
import asyncio
from typing import Any

from ash_industry.agent_layer.agent_types import AgentEndEvent, BackgroundTaskEvent, ReplyPolishedEvent
from tests.fixtures.agent_loop_helpers import ScriptedProvider, register, text_turn
from ash_industry.model_layer.model_types import AssistantMessage
from ash_industry.core.turn import DetachSettings, TurnDetach
from ash_industry.core.session import AgentSession

SID = "polish"
ORIGINAL = "Sir, 좋은 질문입니다. 앱이 원인일 가능성이 큽니다."
POLISHED = "Sir, 앱이 원인일 가능성이 큽니다."


class _Polisher:
    def __init__(self, text: str | None = POLISHED) -> None:
        self.text = text
        self.calls: list[tuple[str, str]] = []

    async def polish(self, request: str, original: str) -> str | None:
        self.calls.append((request, original))
        return self.text


class _Slow(ScriptedProvider):
    async def stream(self, model, context, options=None):
        await asyncio.sleep(0.1)
        async for event in super().stream(model, context, options):
            yield event


@pytest.fixture
def make(permissive_pipeline, plugin_runner, session_memory, tool_registry, skill_registry, jsonl_repo):
    async def build(provider: ScriptedProvider, polisher: Any, detach: TurnDetach | None = None):
        await jsonl_repo.create(session_id=SID)
        session = AgentSession(
            model=register(provider), session_id=SID, security_pipeline=permissive_pipeline,
            plugin_runner=plugin_runner, memory=session_memory, tool_registry=tool_registry,
            skill_registry=skill_registry, session_repo=jsonl_repo, turn_detach=detach, reply_polisher=polisher,
        )
        events: list[Any] = []

        async def sink(event: Any) -> None:
            events.append(event)

        session.subscribe(sink)
        return session, events

    return build


async def _settle(session: AgentSession) -> None:
    for _ in range(300):
        if not session._background and not session._polish_tasks:
            return
        await asyncio.sleep(0.01)
    raise AssertionError("timed out")


@pytest.mark.parametrize("detach", [None, TurnDetach(DetachSettings(after_sec=5))])
async def test_reply_is_sent_first_then_polished_and_history_keeps_original(make, jsonl_repo, detach) -> None:
    polisher = _Polisher()
    session, events = await make(ScriptedProvider([text_turn(ORIGINAL)]), polisher, detach)
    reply = await session.prompt("왜 닳아?", detach=True)
    await _settle(session)
    assert reply.text() == ORIGINAL and polisher.calls == [("왜 닳아?", ORIGINAL)]
    kinds = [type(e) for e in events]
    assert kinds.index(AgentEndEvent) < kinds.index(ReplyPolishedEvent)
    polished = next(e for e in events if isinstance(e, ReplyPolishedEvent))
    assert (polished.original, polished.text) == (ORIGINAL, POLISHED)
    history = await jsonl_repo.get_messages(SID)
    assert [m.text() for m in history if isinstance(m, AssistantMessage)] == [ORIGINAL]


async def test_detached_turn_polishes_the_answer_not_the_ack(make) -> None:
    polisher = _Polisher()
    detach = TurnDetach(DetachSettings(after_sec=0.02, lead_sec=0.01))
    session, events = await make(_Slow([text_turn(ORIGINAL)]), polisher, detach)
    await session.prompt("왜 닳아?", detach=True)
    await _settle(session)
    assert any(isinstance(e, BackgroundTaskEvent) for e in events)
    assert polisher.calls == [("왜 닳아?", ORIGINAL)]


async def test_delegated_turn_and_kept_original_send_no_polish_event(make) -> None:
    polisher = _Polisher(None)
    session, events = await make(ScriptedProvider([text_turn(ORIGINAL)]), polisher)
    await session.prompt("맡긴 일")
    await _settle(session)
    assert polisher.calls == []
    await session.prompt("화면에서 한 말", detach=True)
    await _settle(session)
    assert len(polisher.calls) == 1 and not any(isinstance(e, ReplyPolishedEvent) for e in events)
