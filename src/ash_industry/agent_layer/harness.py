"""[agent_layer] 세션 이력, 작업 기억 변환, 이벤트 구독을 묶어 한 턴의 에이전트 루프를 돌리는 상태 있는 래퍼."""

import uuid
import asyncio
from typing import Any
from collections.abc import Awaitable, Callable

from ash_industry.agent_layer.agent_types import AgentContext, AgentEndEvent, AgentEvent, AgentLoopConfig
from ash_industry.model_layer.model_types import AssistantMessage, ModelConfig, Tool, ToolResultMessage
from ash_industry.model_layer.model_types import ImageContent, Message, TextContent, UserMessage
from ash_industry.agent_layer.loop import AgentEventSink, close_open_tool_calls, run_agent_loop
from ash_industry.agent_layer.session.session_protocol import SessionRepo
from ash_industry.agent_layer.turn_inbox import QueuedMessage, TurnInbox
from ash_industry.agent_layer.prompt_measure import turn_manifest
from ash_industry.agent_layer.turn_channel import TurnChannel
from ash_industry.memory.memory_service import MemoryService
from ash_industry.agent_layer.turn_budget import TurnBudget

# 결과가 기록되기 전에 프로세스가 죽은 도구 호출에 붙이는 결과. 모델이 다시 할지 판단한다
INTERRUPTED_RESULT = (
    "Tool was interrupted before its result was recorded; it may have partially run. "
    "Check the current state before repeating it."
)

class AgentHarness:
    """
    Agent 실행의 stateful 래퍼.
    작업 기억 변환, 세션 영속성, 이벤트 구독 관리.
    Pi: AgentHarness 패턴.
    """

    def __init__(
        self,
        model: ModelConfig,
        session_id: str,
        session_repo: SessionRepo,
        memory: MemoryService | None = None,
        system_prompt: str | None = None,
        tools: list[Tool] | None = None,
        loop_config: AgentLoopConfig | None = None,
        agent_name: str | None = None,
        memory_agent: str | None = None,
        budget: TurnBudget | None = None,
    ) -> None:
        self._model = model
        self._budget = budget
        self._session_id = session_id
        self._memory = memory
        self._session_repo = session_repo
        self._system_prompt = system_prompt
        self._tools: list[Tool] = tools or []
        self._loop_config = loop_config or AgentLoopConfig()
        self._listeners: list[AgentEventSink] = []
        self._signal = asyncio.Event()
        self._running = False
        # 지금 도는 대화 턴의 turn_id. 뒤로 넘기면 background_turns 로 옮긴다
        self._turn_id: str | None = None
        # 이 프로세스에서 아직 뒤에서 도는 턴. 그 턴의 메시지는 기록에 있어도 다음 턴의 맥락에 넣지 않는다
        self.background_turns: set[str] = set()
        self._agent_name: str | None = agent_name
        # 기억을 읽고 쓰는 에이전트 id. 기능 담당 sub-agent 는 부모 에이전트의 기억을 쓴다. None 이면 자기 이름
        self._memory_agent: str | None = memory_agent

    def subscribe(self, listener: AgentEventSink) -> Callable[[], None]:
        self._listeners.append(listener)
        def unsubscribe() -> None:
            self._listeners.remove(listener)
        return unsubscribe

    async def _emit(self, event: AgentEvent) -> None:
        await asyncio.gather(*[fn(event) for fn in self._listeners], return_exceptions=True)

    async def emit_event(self, event: AgentEvent) -> None:
        """루프 외부(예: session의 inner thought)에서 구독자에게 이벤트를 보낸다."""
        await self._emit(event)

    async def run(
        self,
        user_input: str,
        tool_executor: Callable[[str, str, dict[str, Any]], Awaitable[ToolResultMessage]] | None = None,
        extra_context: dict[str, Any] | None = None,
        channel: TurnChannel | None = None,
        inbox: TurnInbox | None = None,
        images: list[ImageContent] | None = None,
    ) -> AssistantMessage | None:
        """images 는 이번 턴 모델 호출에만 붙인다. 기록에는 글만 남긴다.
        channel 을 주면 이벤트가 그 길로 간다. 루프가 만든 메시지는 만드는 대로 이 턴의 turn_id 로 기록에 남고,
        읽을 때 턴 단위로 되모이므로 뒤로 넘긴 턴(channel.detached)의 메시지가 다음 턴과 섞여 저장돼도 된다."""

        self._running = True
        turn_id = uuid.uuid4().hex
        self._turn_id = turn_id
        # 프로바이더나 저장소가 던져도 실행 중 표시는 풀린다. 남으면 is_running 이 영원히 True 다
        try:
            self._signal.clear()

            history = await self.history()
            new_user_msg = UserMessage(content=user_input)
            history.append(new_user_msg)
            await self._session_repo.append(self._session_id, new_user_msg)
            if channel is not None:
                channel.user_saved.set()
                channel.turn_id = turn_id

            async def record(message: Message) -> None:
                if channel is not None:
                    await channel.recordable.wait()
                await self._session_repo.append(self._session_id, without_images(message), turn_id)

            mem_context: dict[str, Any] = {
                "session_id": self._session_id,
                # 메모리 범위: 어느 에이전트가 읽고 쓰는가. 기능 담당은 부모의 것을 쓴다
                "agent_id": self._memory_agent or self._agent_name or "main",
                **(extra_context or {}),
            }
            messages = await self._memory.observe(history, mem_context) if self._memory else history
            if images:
                messages = with_images(messages, images)

            agent_context = AgentContext(
                session_id=self._session_id,
                messages=messages,
                tools=self._tools,
                model=self._model,
                system_prompt=self._system_prompt,
                metadata=extra_context or {},
            )

            n_before = len(agent_context.messages)
            overflows = 0

            async def emit(event: AgentEvent) -> None:
                nonlocal overflows
                if isinstance(event, AgentEndEvent):
                    overflows = event.overflows
                await (channel.emit(event) if channel is not None else self._emit(event))

            result = await run_agent_loop(
                context=agent_context,
                config=self._loop_config,
                emit=emit,
                tool_executor=tool_executor,
                signal=self._signal,
                agent_name=self._agent_name,
                drain_queue=self._drainer(channel, inbox),
                record=record,
                budget=self._budget,
            )
            produced = agent_context.messages[n_before:]
            if channel is not None:
                channel.finish()
                channel.produced = produced
            if self._memory is not None:
                # 떠올린 기억 중 답에 쓰인 것만 강해진다. 턴 일화의 작업 종류와 성패, 넘침도 여기서 정한다
                calls = [c for m in produced if isinstance(m, AssistantMessage) for c in m.tool_calls()]
                errors = {m.tool_call_id for m in produced if isinstance(m, ToolResultMessage) and m.is_error}
                failed = result is None or result.error_message is not None or bool(errors)
                await self._memory.reinforce(
                    result.text() if result is not None else "", mem_context, tools=[c.name for c in calls],
                    failed=failed, steps=[(c.name, dict(c.arguments)) for c in calls if c.id not in errors],
                    overflow=overflows > 0, manifest=turn_manifest(self._model, self._system_prompt, self._tools),
                )

            return result
        finally:
            # 뒤로 넘긴 턴은 detach_foreground 에서 이미 내려놓았다. 그 사이 시작한 다음 턴의 표시를 지우지 않는다
            if channel is None or not channel.detached:
                self._running = False
            self.background_turns.discard(turn_id)

    async def history(self) -> list[Message]:
        """모델이 볼 대화 기록. 뒤에서 도는 턴은 빼고, 결과가 기록되기 전에 죽은 도구 호출은 중단으로 표시한다.

        중단 표시는 저장하지 않고 이번 호출의 맥락에만 붙인다.
        """
        # ponytail: 중단 표시는 기록에 남지 않는다, 내보내기나 화면 이력에서 결과 없는 호출이 문제 되면 저장한다
        messages = await self._session_repo.get_messages(self._session_id, skip_turns=self.background_turns)
        messages.extend(close_open_tool_calls(messages, INTERRUPTED_RESULT))
        return messages

    @staticmethod
    def _drainer(channel: TurnChannel | None, inbox: TurnInbox | None) -> "Callable[[], list[QueuedMessage]] | None":
        """대화 중인 턴은 세션 대기열에서, 뒤로 넘긴 턴은 그 작업의 대기열에서 꺼낸다.

        뒤로 넘긴 뒤 세션 대기열에 쌓이는 말은 화면에 남은 대화(다음 턴)의 것이라 건드리지 않는다.
        """
        if inbox is None:
            return None

        def drain() -> list[QueuedMessage]:
            if channel is not None and channel.detached:
                return channel.background_inbox.take_all() if channel.background_inbox is not None else []
            return inbox.take_all()

        return drain

    def detach_foreground(self) -> asyncio.Event:
        """도는 턴을 뒤로 넘겼다. 다음 턴이 쓸 중단 신호를 새로 두어, 다음 턴의 중단이 넘긴 턴까지 끊지 않게 한다.

        넘긴 턴이 쥐고 있는 옛 신호를 돌려준다. 그 작업만 멈출 때 쓴다.
        """
        background_signal, self._signal = self._signal, asyncio.Event()
        self._running = False
        if self._turn_id is not None:
            self.background_turns.add(self._turn_id)
        return background_signal

    @property
    def aborted(self) -> bool:
        """마지막 턴을 사용자가 멈췄는가. 다음 턴이 시작하면 풀린다."""
        return self._signal.is_set()

    def abort(self) -> None:
        self._signal.set()

    @property
    def is_running(self) -> bool:
        return self._running


def without_images(msg: Message) -> Message:
    """도구 결과와 대기열 사용자 말의 그림을 뗀 메시지. 그림은 이번 턴 모델 호출에만 쓰고 기록에는 글만 남긴다.
    그림이 없으면 같은 객체. 순수 함수."""
    if isinstance(msg, ToolResultMessage) and any(c.type == "image" for c in msg.content):
        return msg.model_copy(update={"content": [c for c in msg.content if c.type == "text"]})
    if isinstance(msg, UserMessage) and isinstance(msg.content, list) and any(c.type == "image" for c in msg.content):
        text = "\n".join(c.text for c in msg.content if isinstance(c, TextContent))
        return msg.model_copy(update={"content": text})
    return msg


def with_images(messages: list[Message], images: list[ImageContent]) -> list[Message]:
    """마지막 사용자 메시지에 그림을 붙인 새 목록. 원래 목록과 기록은 그대로 둔다. 순수 함수."""
    out = list(messages)
    for i in range(len(out) - 1, -1, -1):
        msg = out[i]
        if isinstance(msg, UserMessage):
            parts = [TextContent(text=msg.content)] if isinstance(msg.content, str) else list(msg.content)
            out[i] = msg.model_copy(update={"content": [*parts, *images]})
            break
    return out
