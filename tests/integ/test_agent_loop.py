"""agent_loop: 하네스, 루프, 기억을 이어 넘친 턴의 이어가기와, 도구 실행 중 죽은 뒤 재개했을 때의 기록을 본다."""

import pytest
import asyncio

from tests.fixtures.agent_loop_helpers import ScriptedProvider, register, text_turn, tool_turn
from ash_industry.model_layer.model_types import TextContent, ToolResultMessage
from ash_industry.memory.memory_service import TURN_SOURCE, MemoryService
from ash_industry.memory.stores.in_memory import InMemoryItemStore
from ash_industry.agent_layer.agent_types import AgentLoopConfig
from ash_industry.agent_layer.harness import AgentHarness
from ash_industry.memory.scope import MemoryScope

SCOPE = MemoryScope(user_id="local", agent_id="main", session_id="s1")


async def _executor(tool_call_id: str, tool_name: str, params: dict) -> ToolResultMessage:
    return ToolResultMessage(tool_call_id=tool_call_id, tool_name=tool_name, content=[TextContent(text="42")])


@pytest.mark.parametrize(("max_turns", "overflow"), [(2, True), (5, None)], ids=["overflowed", "within_budget"])
async def test_turn_episode_marks_overflow_only_when_loop_resumed(jsonl_repo, max_turns, overflow):
    await jsonl_repo.create(session_id="s1")
    memory = MemoryService(InMemoryItemStore())
    provider = ScriptedProvider(
        [tool_turn(("c1", "read_file", {"path": "a"})), tool_turn(("c2", "bash", {"command": "ls"})),
         text_turn("한 것: 42 를 읽음\n남은 단계: 답하기"), text_turn("답은 42")]
    )
    harness = AgentHarness(
        model=register(provider), session_id="s1", session_repo=jsonl_repo, memory=memory,
        loop_config=AgentLoopConfig(max_turns=max_turns),
    )

    result = await harness.run("값을 찾아줘", _executor)

    assert result is not None and result.text() in {"답은 42", "한 것: 42 를 읽음\n남은 단계: 답하기"}
    [item] = [i for i in await memory.store.recent(SCOPE, limit=10) if i.source == TURN_SOURCE]
    assert item.metadata.get("overflow") is overflow
    assert item.metadata["manifest"]["model"] == "scripted-model"
    history = await jsonl_repo.get_messages("s1")
    assert all("남은 단계" not in str(getattr(m, "content", "")) for m in history[:-1])


async def test_crash_during_a_tool_leaves_the_call_recorded_and_resume_does_not_rerun_it(jsonl_repo, tmp_path):
    """도구가 부작용을 낸 뒤 프로세스가 죽으면, 재시작한 하네스는 모델에 중단을 알리고 도구를 다시 돌리지 않는다."""
    await jsonl_repo.create(session_id="s1")
    marker = tmp_path / "sent.txt"
    provider = ScriptedProvider(
        [tool_turn(("c1", "send_mail", {"to": "a"})), text_turn("메일은 이미 보낸 것으로 보여요")]
    )

    sent = asyncio.Event()

    async def send_then_hang(tool_call_id: str, tool_name: str, params: dict) -> ToolResultMessage:
        marker.write_text(marker.read_text() + "x" if marker.exists() else "x")
        sent.set()
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    def harness() -> AgentHarness:
        return AgentHarness(model=register(provider), session_id="s1", session_repo=jsonl_repo)

    first = asyncio.create_task(harness().run("메일 보내", send_then_hang))
    await sent.wait()
    first.cancel()
    with pytest.raises(asyncio.CancelledError):
        await first

    result = await harness().run("보냈어?", _executor)

    assert result is not None and result.text() == "메일은 이미 보낸 것으로 보여요"
    assert marker.read_text() == "x"
    assert [type(m).__name__ for m in await jsonl_repo.get_messages("s1")] == [
        "UserMessage", "AssistantMessage", "UserMessage", "AssistantMessage",
    ]
