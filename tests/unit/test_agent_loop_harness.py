"""agent_loop: AgentHarness 의 세션 영속, 작업 기억 변환, 이벤트 구독, 중단, 기억 강화를 검증한다."""

import pytest
import asyncio

from ash_industry.agent_layer.agent_types import (
    AgentEndEvent,
    AgentEvent,
    AgentLoopConfig,
    AgentStartEvent,
    InnerThoughtEvent,
)
from ash_industry.model_layer.model_types import (
    ImageContent,
    Message,
    TextContent,
    ToolResultMessage,
    ErrorEvent,
    UserMessage,
)
from tests.fixtures.agent_loop_helpers import ScriptedProvider, register, text_turn, tool_turn
from ash_industry.agent_layer.harness import INTERRUPTED_RESULT, AgentHarness, without_images
from ash_industry.agent_layer.loop_overflow import FALLBACK_HEADER
from ash_industry.agent_layer.turn_channel import TurnChannel


class SpyMemory:
    """observe 호출을 기록하고 컨텍스트를 변형하는 MemoryService 대역."""

    def __init__(self, prefix: str | None = None) -> None:
        self.transform_calls: list[dict] = []
        self._prefix = prefix

    async def observe(self, messages: list[Message], context: dict) -> list[Message]:
        self.transform_calls.append(dict(context))
        if self._prefix is None:
            return messages
        return [UserMessage(content=self._prefix), *messages]

    async def reinforce(
        self, answer: str, context: dict, *, tools=(), failed: bool = False, steps=(), overflow: bool = False,
        manifest=None,
    ) -> list[str]:
        self.reinforced = (answer, list(tools), failed)
        self.steps = list(steps)
        self.overflow = overflow
        self.manifest = manifest
        return []


@pytest.fixture
async def repo(jsonl_repo):
    await jsonl_repo.create(session_id="s1")
    return jsonl_repo


def _harness(model, repo, memory=None, **kw) -> AgentHarness:
    return AgentHarness(
        model=model,
        session_id="s1",
        memory=memory,
        session_repo=repo,
        **kw,
    )


async def test_run_persists_user_and_assistant_messages(faux_model_with_response, repo):
    model = faux_model_with_response("응답입니다")
    harness = _harness(model, repo)

    result = await harness.run("안녕")

    assert result is not None and result.text().strip() == "응답입니다"
    stored = await repo.get_messages("s1")
    assert [type(m).__name__ for m in stored] == ["UserMessage", "AssistantMessage"]
    assert stored[0].content == "안녕"


async def test_existing_history_is_loaded_before_the_new_turn(faux_model_with_response, repo):
    await repo.append("s1", UserMessage(content="이전 질문"))
    model = faux_model_with_response("ok")
    spy = SpyMemory()
    harness = _harness(model, repo, spy)

    await harness.run("새 질문")

    # transform은 이전 히스토리 + 이번 user 메시지를 함께 받는다.
    stored = await repo.get_messages("s1")
    assert [getattr(m, "content", None) for m in stored][:3] == ["이전 질문", "새 질문", stored[2].content]


async def test_no_assistant_message_is_persisted_when_run_is_aborted(
    faux_model_with_response, repo
):
    model = faux_model_with_response("응답")
    harness = _harness(model, repo)

    async def abort_on_start(event: AgentEvent) -> None:
        if isinstance(event, AgentStartEvent):
            harness.abort()  # 첫 턴 진입 직전에 중단

    harness.subscribe(abort_on_start)
    result = await harness.run("안녕")

    assert result is None
    # user 메시지는 이미 기록됐지만 assistant 응답은 남지 않는다.
    stored = await repo.get_messages("s1")
    assert [type(m).__name__ for m in stored] == ["UserMessage"]


async def test_memory_transform_output_reaches_the_model(faux_model_with_response, repo):
    model = faux_model_with_response("ok")
    spy = SpyMemory(prefix="[주입된 컨텍스트]")
    harness = _harness(model, repo, spy)

    await harness.run("안녕")

    assert len(spy.transform_calls) == 1
    # 주입 메시지는 LLM 컨텍스트에만 존재하고 세션 저장소는 오염되지 않는다.
    stored = await repo.get_messages("s1")
    assert all(getattr(m, "content", "") != "[주입된 컨텍스트]" for m in stored)


async def test_extra_context_flows_into_memory_context(faux_model_with_response, repo):
    model = faux_model_with_response("ok")
    spy = SpyMemory()
    harness = _harness(model, repo, spy)

    await harness.run("안녕", extra_context={"user_id": "u1", "roles": ["admin"]})

    ctx = spy.transform_calls[0]
    assert ctx["session_id"] == "s1"
    assert ctx["user_id"] == "u1"
    assert ctx["roles"] == ["admin"]


async def test_subscribe_receives_events_and_unsubscribe_stops_them(
    faux_model_with_response, repo
):
    model = faux_model_with_response("ok")
    harness = _harness(model, repo)
    received: list[AgentEvent] = []

    async def sink(event: AgentEvent) -> None:
        received.append(event)

    unsubscribe = harness.subscribe(sink)
    await harness.run("첫 턴")
    first_count = len(received)
    assert first_count > 0
    assert any(isinstance(e, AgentStartEvent) for e in received)

    unsubscribe()
    await harness.run("둘째 턴")
    assert len(received) == first_count


async def test_listener_exception_does_not_break_the_run(faux_model_with_response, repo):
    model = faux_model_with_response("ok")
    harness = _harness(model, repo)
    good: list[AgentEvent] = []

    async def boom(event: AgentEvent) -> None:
        raise RuntimeError("listener down")

    async def good_sink(event: AgentEvent) -> None:
        good.append(event)

    harness.subscribe(boom)
    harness.subscribe(good_sink)

    result = await harness.run("안녕")

    assert result is not None
    assert any(isinstance(e, AgentEndEvent) for e in good)


async def test_emit_event_reaches_subscribers_outside_the_loop(faux_model, repo):
    harness = _harness(faux_model, repo)
    received: list[AgentEvent] = []

    async def sink(event: AgentEvent) -> None:
        received.append(event)

    harness.subscribe(sink)
    await harness.emit_event(InnerThoughtEvent(session_id="s1", interpretation="생각"))

    assert [type(e).__name__ for e in received] == ["InnerThoughtEvent"]


async def test_agent_name_is_forwarded_to_loop_events(faux_model_with_response, repo):
    model = faux_model_with_response("ok")
    harness = _harness(model, repo, agent_name="researcher")
    received: list[AgentEvent] = []

    async def sink(event: AgentEvent) -> None:
        received.append(event)

    harness.subscribe(sink)
    await harness.run("안녕")

    starts = [e for e in received if isinstance(e, AgentStartEvent)]
    assert starts[0].agent_name == "researcher"


async def test_is_running_toggles_around_the_run(faux_model_with_response, repo):
    model = faux_model_with_response("ok")
    harness = _harness(model, repo)
    seen: list[bool] = []

    async def sink(event: AgentEvent) -> None:
        seen.append(harness.is_running)

    harness.subscribe(sink)
    assert harness.is_running is False

    await harness.run("안녕")

    assert all(seen)  # 실행 중 이벤트에서는 항상 True
    assert harness.is_running is False


class _Crashing(ScriptedProvider):
    async def stream(self, model, context, options=None):
        raise RuntimeError("provider crashed")
        yield


async def test_is_running_is_released_when_the_provider_raises(repo):
    harness = _harness(register(_Crashing([])), repo)

    with pytest.raises(RuntimeError, match="provider crashed"):
        await harness.run("안녕")

    assert harness.is_running is False


async def test_abort_signal_is_cleared_for_the_next_run(faux_model_with_response, repo):
    model = faux_model_with_response("ok")
    harness = _harness(model, repo)
    abort_next = True

    async def abort_on_start(event: AgentEvent) -> None:
        if abort_next and isinstance(event, AgentStartEvent):
            harness.abort()

    harness.subscribe(abort_on_start)
    assert await harness.run("중단될 턴") is None

    # 중단은 그 run에만 적용된다: 다음 run은 signal을 clear하고 정상 수행.
    abort_next = False
    assert await harness.run("정상 턴") is not None


async def test_abort_before_run_does_not_block_it(faux_model_with_response, repo):
    """run()이 시작 시 signal을 clear하므로, 실행 전 abort는 다음 턴을 막지 않는다."""
    model = faux_model_with_response("ok")
    harness = _harness(model, repo)

    harness.abort()
    assert await harness.run("안녕") is not None


async def test_tool_executor_is_used_for_tool_calls(faux_model_with_response, repo):
    model = faux_model_with_response(
        "", tool_calls=[{"id": "c1", "name": "read_file", "arguments": {"path": "a"}}]
    )
    calls: list[tuple] = []

    async def executor(tool_call_id, tool_name, params):
        calls.append((tool_call_id, tool_name, params))
        return ToolResultMessage(
            tool_call_id=tool_call_id, tool_name=tool_name, content=[TextContent(text="done")]
        )

    harness = _harness(model, repo, loop_config=AgentLoopConfig(max_turns=2))
    await harness.run("파일 읽어", tool_executor=executor)

    assert calls and calls[0][1] == "read_file"
    assert calls[0][2] == {"path": "a"}


async def test_tool_turn_persists_tool_use_and_tool_result(faux_model_with_response, repo):
    """세션 재개 시 provider 가 tool_use/tool_result 짝을 요구하므로 중간 메시지도 전부 남긴다."""
    model = faux_model_with_response(
        "", tool_calls=[{"id": "c1", "name": "read_file", "arguments": {"path": "a"}}]
    )

    async def executor(tool_call_id, tool_name, params):
        return ToolResultMessage(
            tool_call_id=tool_call_id, tool_name=tool_name, content=[TextContent(text="done")]
        )

    harness = _harness(model, repo, loop_config=AgentLoopConfig(max_turns=1))
    await harness.run("파일 읽어", tool_executor=executor)

    # 계속 도구만 부르면 한 번 이어간 뒤 정리문으로 끝난다. 정리 호출 자체는 남지 않는다
    stored = await repo.get_messages("s1")
    assert [type(m).__name__ for m in stored] == [
        "UserMessage", "AssistantMessage", "ToolResultMessage", "AssistantMessage", "ToolResultMessage",
        "AssistantMessage",
    ]
    assert stored[1].tool_calls()[0].id == stored[2].tool_call_id


async def _run_until_the_tool_starts_then_kill(harness: AgentHarness, text: str, stored: list[list[str]]) -> None:
    """도구가 돌기 시작한 순간 턴을 끊는다. 프로세스 종료가 도구 실행 중인 턴을 취소하는 것과 같다."""
    started = asyncio.Event()

    async def hang(tool_call_id, tool_name, params):
        stored.append([type(m).__name__ for m in await harness._session_repo.get_messages("s1")])
        started.set()
        await asyncio.Event().wait()

    task = asyncio.create_task(harness.run(text, tool_executor=hang))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def test_tool_call_is_recorded_before_the_tool_runs_and_survives_a_crash(faux_model_with_response, repo):
    model = faux_model_with_response("", tool_calls=[{"id": "c1", "name": "bash", "arguments": {"command": "ls"}}])
    stored_when_tool_ran: list[list[str]] = []

    await _run_until_the_tool_starts_then_kill(_harness(model, repo), "목록 봐", stored_when_tool_ran)

    assert stored_when_tool_ran == [["UserMessage", "AssistantMessage"]]
    assert [type(m).__name__ for m in await repo.get_messages("s1")] == ["UserMessage", "AssistantMessage"]


async def test_next_run_tells_the_model_an_unanswered_tool_call_was_interrupted(repo):
    provider = ScriptedProvider([tool_turn(("c1", "bash", {"command": "ls"})), text_turn("확인했어요")])
    model = register(provider)

    await _run_until_the_tool_starts_then_kill(_harness(model, repo), "목록 봐", [])
    ran: list[str] = []

    async def executor(tool_call_id, tool_name, params):
        ran.append(tool_name)
        return ToolResultMessage(tool_call_id=tool_call_id, tool_name=tool_name, content=[TextContent(text="ok")])

    result = await _harness(model, repo).run("어떻게 됐어?", tool_executor=executor)

    assert result is not None and result.text() == "확인했어요"
    assert ran == []
    seen = provider.calls[-1].messages
    interrupted = [m for m in seen if isinstance(m, ToolResultMessage)]
    assert [(m.tool_call_id, m.is_error, m.content[0].text) for m in interrupted] == [("c1", True, INTERRUPTED_RESULT)]
    # 중단 표시는 모델에만 보이고 기록에는 남지 않는다
    assert [type(m).__name__ for m in await repo.get_messages("s1")] == [
        "UserMessage", "AssistantMessage", "UserMessage", "AssistantMessage",
    ]


async def test_detached_turn_is_hidden_from_the_next_turn_until_it_finishes(repo):
    provider = ScriptedProvider([tool_turn(("c1", "render", {})), text_turn("맑아요"), text_turn("렌더 끝")])
    harness = _harness(register(provider), repo)
    gate = asyncio.Event()

    async def slow(tool_call_id, tool_name, params):
        await gate.wait()
        return ToolResultMessage(tool_call_id=tool_call_id, tool_name=tool_name, content=[TextContent(text="ok")])

    async def sink(event: AgentEvent) -> None:
        return None

    channel = TurnChannel(sink)
    background = asyncio.create_task(harness.run("영상 만들어", tool_executor=slow, channel=channel))
    await asyncio.sleep(0)
    while len(provider.calls) < 1 or not channel.tools:
        await asyncio.sleep(0.01)
    channel.detach()
    harness.detach_foreground()
    channel.recordable.set()  # 세션이 선응답을 남긴 뒤 푼다

    reply = await harness.run("날씨?", tool_executor=slow)

    assert reply is not None and reply.text() == "맑아요"
    assert all(not isinstance(m, ToolResultMessage) for m in provider.calls[1].messages)
    assert harness.background_turns == {channel.turn_id}
    gate.set()
    await background
    assert harness.background_turns == set()
    assert [type(m).__name__ for m in await repo.get_messages("s1")] == [
        "UserMessage", "UserMessage", "AssistantMessage", "AssistantMessage", "ToolResultMessage", "AssistantMessage",
    ]


async def test_reinforce_gets_the_model_and_prompt_manifest(faux_model_with_response, repo):
    memory = SpyMemory()
    harness = _harness(faux_model_with_response("ok"), repo, memory, system_prompt="너는 집사다")

    await harness.run("안녕")

    assert memory.manifest["model"] == "faux-model" and memory.manifest["provider"] == "faux"
    assert len(memory.manifest["prompt_sha"]) == 12 and len(memory.manifest["tools_sha"]) == 12


async def test_provider_error_persists_only_the_user_message(repo):
    model = register(ScriptedProvider([[ErrorEvent(message="down", code="e")]]))
    harness = _harness(model, repo, SpyMemory())

    result = await harness.run("안녕")

    assert result is not None and result.error_message is not None
    assert [type(m).__name__ for m in await repo.get_messages("s1")] == ["UserMessage"]


@pytest.mark.parametrize(
    ("response", "tool_error", "expected"),
    [
        ("안녕하세요", None, ("안녕하세요", [], False, [])),
        ("", False, (FALLBACK_HEADER, ["read_file"], False, [("read_file", {"path": "a"})])),
        ("", True, (FALLBACK_HEADER, ["read_file"], True, [])),
    ],
    ids=["plain_answer", "successful_tool", "failed_tool"],
)
async def test_reinforce_gets_answer_called_tools_failure_and_successful_steps(
    faux_model_with_response, repo, response, tool_error, expected
):
    """턴 일화의 작업 종류(처음 부른 도구)와 성패는 루프가 쌓은 메시지에서 정한다. 실패한 호출은 절차 재료가 아니다."""
    calls = None if tool_error is None else [{"id": "c1", "name": "read_file", "arguments": {"path": "a"}}]
    model = faux_model_with_response(response, tool_calls=calls)

    async def executor(tool_call_id, tool_name, params):
        return ToolResultMessage(
            tool_call_id=tool_call_id,
            tool_name=tool_name,
            content=[TextContent(text="결과")],
            is_error=bool(tool_error),
        )

    memory = SpyMemory()

    await _harness(model, repo, memory, loop_config=AgentLoopConfig(max_turns=2)).run("요청", executor)

    answer, tools, failed = memory.reinforced
    assert answer.startswith(expected[0])
    assert (tools[:1], failed, memory.steps[:1]) == expected[1:]


@pytest.mark.parametrize(("max_turns", "overflow"), [(1, True), (3, False)])
async def test_reinforce_gets_overflow_when_loop_ran_past_max_turns(repo, max_turns, overflow):
    model = register(ScriptedProvider([tool_turn(("c1", "read_file", {})), text_turn("끝")]))

    async def executor(tool_call_id, tool_name, params):
        return ToolResultMessage(tool_call_id=tool_call_id, tool_name=tool_name, content=[TextContent(text="결과")])

    memory = SpyMemory()

    await _harness(model, repo, memory, loop_config=AgentLoopConfig(max_turns=max_turns)).run("요청", executor)

    assert memory.overflow is overflow


def test_with_images_adds_pictures_to_the_last_user_message_only():
    from ash_industry.model_layer.model_types import ImageContent, TextContent, UserMessage
    from ash_industry.agent_layer.harness import with_images

    first, last = UserMessage(content="앞"), UserMessage(content="이거 봐")
    image = ImageContent(data="aGk=", mime_type="image/png")
    out = with_images([first, last], [image])

    assert out[0] is first and last.content == "이거 봐"
    assert out[1].content == [TextContent(text="이거 봐"), image]
    assert with_images([], [image]) == []


def test_without_images_strips_pictures_from_tool_results_and_queued_user_messages():
    image = ImageContent(data="QUJD", mime_type="image/jpeg")
    with_picture = ToolResultMessage(tool_call_id="c1", tool_name="t", content=[TextContent(text="ok"), image])
    plain = ToolResultMessage(tool_call_id="c2", tool_name="t", content=[TextContent(text="ok")])
    user = UserMessage(content=[TextContent(text="hi"), image])
    text_user = UserMessage(content="hi")

    assert [c.type for c in without_images(with_picture).content] == ["text"]
    assert without_images(plain) is plain and without_images(text_user) is text_user
    assert without_images(user).content == "hi"


async def test_tool_result_images_reach_the_model_but_not_the_record(faux_model_with_response, repo):
    model = faux_model_with_response(
        "", tool_calls=[{"id": "c1", "name": "review_frames", "arguments": {}}]
    )

    async def executor(tool_call_id, tool_name, params):
        return ToolResultMessage(
            tool_call_id=tool_call_id, tool_name=tool_name,
            content=[TextContent(text="2 frames"), ImageContent(data="QUJD", mime_type="image/jpeg")],
        )

    harness = _harness(model, repo, loop_config=AgentLoopConfig(max_turns=1))
    await harness.run("프레임 보자", tool_executor=executor)

    stored = [m for m in await repo.get_messages("s1") if isinstance(m, ToolResultMessage)]
    assert stored and all(c.type == "text" for m in stored for c in m.content)
