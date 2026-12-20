"""[agent_layer] TurnChannel: 한 턴의 이벤트를 대화 화면으로 보내다가, 턴을 뒤로 넘기면 화면에서 떼어 낸다."""

import asyncio
from collections.abc import Awaitable, Callable

from ash_industry.agent_layer.agent_types import (
    AgentEndEvent,
    AgentEvent,
    AgentStartEvent,
    MessageUpdateEvent,
    QueueDeliveredEvent,
    ToolExecutionEndEvent,
    ToolExecutionStartEvent,
)
from ash_industry.agent_layer.turn_inbox import TurnInbox
from ash_industry.model_layer.model_types import Message

AgentEventSink = Callable[[AgentEvent], Awaitable[None]]
# 선응답을 쓸 작은 모델에 보여 줄 진행 상황의 길이. 길면 선응답이 진행 보고가 된다
PROGRESS_TEXT_CHARS = 300


class TurnChannel:
    """턴 하나의 이벤트 길. 떼어 내기 전에는 대화 화면으로 보내고, 뗀 뒤의 이벤트는 화면에 보내지 않는다."""

    def __init__(self, foreground: AgentEventSink) -> None:
        self._foreground = foreground
        self._depth = 0
        self._ended = False
        self.detached = False
        # 지금까지 화면에 흘린 답 글과 부른 도구. 선응답이 "무엇을 하는 중인지" 를 말할 근거다
        self.streamed_text = ""
        self.tools: list[str] = []
        # 마지막으로 한 일이 글쓰기다. 도구를 부르기 시작하면 앞의 글은 답이 아니라 예고였다
        self.writing = False
        # 루프가 이 턴에서 만든 메시지. 기록에는 만드는 대로 남았고, 세션은 끝난 뒤 답이 있었는지 볼 때 쓴다
        self.produced: list[Message] | None = None
        # 이 턴의 메시지가 기록에 남을 때 붙는 턴 id. 세션이 뒤 턴의 마무리 말을 같은 턴으로 남기는 데 쓴다
        self.turn_id: str | None = None
        # 떼어 낸 순간부터 선응답이 기록될 때까지 이 턴의 기록을 멈춘다. 선응답이 늘 이 턴의 메시지 앞에 오게
        self.recordable = asyncio.Event()
        self.recordable.set()
        # 이 턴의 사용자 말이 기록에 남았다. 선응답은 그 뒤에 남아야 기록이 사용자 말, 답 순서가 된다
        self.user_saved = asyncio.Event()
        # 지금 도는 도구 수. 사용자가 지금 보내기를 누르면 도구 실행 중인 턴은 떼어 내고, 글만 쓰는 턴은 멈춘다
        self.tools_running = 0
        # 사용자가 지금 보내기를 눌렀다. 시계를 기다리지 않고 떼어 낸다
        self.detach_requested = asyncio.Event()
        # 뒤로 넘긴 뒤 이 작업에 보낸 말. 대화 중 대기열과 같은 자리(도구 결과 뒤)에서 꺼낸다
        self.background_inbox: TurnInbox | None = None
        # 뒤로 넘긴 뒤에도 화면에 알릴 이벤트(그 작업에 보낸 말을 건넸다, 도구가 결과물을 만들었다)
        self.background_sink: AgentEventSink | None = None

    async def emit(self, event: AgentEvent) -> None:
        if isinstance(event, ToolExecutionStartEvent):
            self.tools_running += 1
        elif isinstance(event, ToolExecutionEndEvent):
            self.tools_running = max(0, self.tools_running - 1)
        if isinstance(event, AgentStartEvent):
            self._depth += 1
        elif isinstance(event, AgentEndEvent):
            self._depth -= 1
            # 루트 턴이 끝났다고 화면에 알리는 순간부터는 떼어 낼 수 없다. 같은 턴의 끝이 두 번 가지 않게
            if self._depth == 0:
                self._ended = True
        if self.detached:
            # 뗀 뒤에도 화면이 알아야 하는 것: 건넨 지시, 도구가 만든 결과물(문서 창, 플레이어)
            delivered = isinstance(event, QueueDeliveredEvent)
            produced = isinstance(event, ToolExecutionEndEvent) and event.artifacts and not event.is_error
            if (delivered or produced) and self.background_sink is not None:
                await self.background_sink(event)
            return
        if isinstance(event, MessageUpdateEvent) and event.text_delta:
            self.streamed_text += event.text_delta
            self.writing = True
        elif isinstance(event, ToolExecutionStartEvent):
            self.tools.append(event.tool_name)
            self.writing = False
        await self._foreground(event)

    def detach(self) -> bool:
        """떼어 냈으면 True. 이미 뗐거나 턴이 끝났으면 False 이고 아무것도 바꾸지 않는다."""
        if self.detached or self._ended:
            return False
        self.detached = True
        self.recordable.clear()
        return True

    def request_detach(self) -> None:
        """시계를 기다리지 않고 떼어 내 달라고 TurnDetach 에 알린다. 이미 끝난 턴이면 TurnDetach 가 무시한다."""
        self.detach_requested.set()

    def finish(self) -> None:
        """루프가 돌아왔다. 이 뒤로는 떼어 낼 수 없다."""
        self._ended = True

    def progress(self) -> str:
        """작은 모델에 보여 줄 진행 상황 한 덩이. 부른 도구 이름과 화면에 흘린 글의 앞부분."""
        parts = []
        if self.tools:
            parts.append("부른 도구: " + ", ".join(dict.fromkeys(self.tools)))
        if self.streamed_text.strip():
            parts.append("지금까지 한 말: " + self.streamed_text.strip()[:PROGRESS_TEXT_CHARS])
        return "\n".join(parts)
