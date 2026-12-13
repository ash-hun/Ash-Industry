"""crash_recovery: 기록 경계마다 프로세스가 죽었다 치고 다시 돌렸을 때 부작용 중복과 유실이 문서의 약속 안에 있는지."""

import pytest
import asyncio
from typing import Any
from unittest.mock import MagicMock
from datetime import datetime, timedelta

from ash_industry.core.external import ExternalEvent, ExternalEventInbox, ExternalEventPoller, InMemorySeenStore
from tests.fixtures.agent_loop_helpers import ScriptedProvider, register, text_turn, tool_turn
from ash_industry.model_layer.model_types import Message, TextContent, ToolResultMessage
from ash_industry.agent_layer.harness import INTERRUPTED_RESULT, AgentHarness
from ash_industry.core.scheduler.scheduler_service import SchedulerService
from ash_industry.agent_layer.thought.thought_types import ThoughtFrame
from ash_industry.agent_layer.agent_types import ProactiveMessageEvent
from tests.integ.test_external import StubEngine, _build_session
from ash_industry.core.workflow.workflow_types import JobRecord
from tests.fixtures.goal_helpers import REPLY, SAID, goal_setup
from ash_industry.core.scheduler.task import ScheduledTask
from ash_industry.core.notify.sent_store import SentStore
from ash_industry.core.workflow.job_board import JobBoard
from ash_industry.core.notify.delivery import Delivery
from ash_industry.core.goals.tool import goal_task

croniter = pytest.importorskip("croniter").croniter


class Crash(RuntimeError):
    """프로세스가 죽었다 치는 자리. 여기서 던진 뒤의 코드는 돌지 않은 것이다."""


class _Repo:
    """세션 저장소를 감싸 정한 종류의 메시지를 처음 적을 때 죽는다. 그 뒤로는 그대로 적는다."""

    def __init__(self, inner: Any, crash_on: str) -> None:
        self._inner = inner
        self._crash_on = crash_on
        self.armed = True

    async def append(self, session_id: str, message: Message, turn_id: str | None = None) -> str:
        if self.armed and type(message).__name__ == self._crash_on:
            self.armed = False
            raise Crash(self._crash_on)
        return await self._inner.append(session_id, message, turn_id)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def _executor(calls: list[str]):
    async def run(tool_call_id: str, tool_name: str, params: dict) -> ToolResultMessage:
        calls.append(tool_name)
        return ToolResultMessage(tool_call_id=tool_call_id, tool_name=tool_name, content=[TextContent(text="sent")])

    return run


@pytest.mark.parametrize(
    ("crash_on", "tool_runs"),
    [("AssistantMessage", 1), ("ToolResultMessage", 1)],
    ids=["before_tool_use_recorded", "before_result_recorded"],
)
async def test_tool_runs_at_most_once_across_a_crash_and_the_model_hears_about_it(jsonl_repo, crash_on, tool_runs):
    await jsonl_repo.create(session_id="s1")
    repo = _Repo(jsonl_repo, crash_on)
    provider = ScriptedProvider([tool_turn(("c1", "send_mail", {"to": "a"})), text_turn("확인했어요")])
    calls: list[str] = []

    model = register(provider)
    with pytest.raises(Crash):
        await AgentHarness(model=model, session_id="s1", session_repo=repo).run("메일 보내", _executor(calls))
    reply = await AgentHarness(model=model, session_id="s1", session_repo=repo).run("보냈어?", _executor(calls))

    assert reply is not None and reply.text() == "확인했어요"
    # 호출을 적기 전에 죽으면 도구는 돌지 않는다. 적은 뒤에 죽으면 한 번 돌고, 다음 턴은 재실행 대신 중단을 알린다
    assert len(calls) == (0 if crash_on == "AssistantMessage" else tool_runs)
    told = [m for m in provider.calls[-1].messages if isinstance(m, ToolResultMessage)]
    assert [m.content[0].text for m in told] == ([INTERRUPTED_RESULT] if crash_on == "ToolResultMessage" else [])
    stored = [type(m).__name__ for m in await jsonl_repo.get_messages("s1")]
    assert stored.count("ToolResultMessage") == 0


class _FlakySeen(InMemorySeenStore):
    """전한 뒤 본 것으로 적는 순간 한 번 죽는다."""

    def __init__(self) -> None:
        super().__init__()
        self.armed = True

    async def mark(self, events: list[ExternalEvent]) -> None:
        if self.armed:
            self.armed = False
            raise Crash("mark")
        await super().mark(events)


class _Source:
    name = "cal"
    interval_sec = 0.0

    async def poll(self) -> list[ExternalEvent]:
        return [ExternalEvent(source="cal", key="cal:1", title="회의 30분 후")]


async def test_external_event_told_but_not_marked_comes_back_exactly_once(
    faux_model, permissive_pipeline, plugin_runner, session_memory, tool_registry, skill_registry, jsonl_repo
):
    fx = {"model": faux_model, "pipeline": permissive_pipeline, "plugin_runner": plugin_runner,
          "session_memory": session_memory, "tool_registry": tool_registry, "skill_registry": skill_registry,
          "repo": jsonl_repo}
    seen = _FlakySeen()
    inbox = ExternalEventInbox(seen=seen)
    poller = ExternalEventPoller([_Source()], inbox, seen, clock=lambda: 0.0)
    spoken: list[str] = []

    async def listen(event: Any) -> None:
        if isinstance(event, ProactiveMessageEvent):
            spoken.append(event.text)

    # 세션마다 다른 말. 같은 말은 되풀이로 걸러져 전한 것과 구분되지 않는다
    sessions = []
    for sid, utterance in (("s1", "회의 임박"), ("s2", "회의 곧 시작")):
        engine = StubEngine(ThoughtFrame(decision="act", confidence=0.9, utterance=utterance))
        session = await _build_session(fx, sid, engine=engine, inbox=inbox)
        session.subscribe(listen)
        sessions.append(session)

    assert await poller.tick() == 1
    await sessions[0].reflect()
    assert await poller.tick() == 1, "적기 전에 죽은 이벤트는 다음 조회에 다시 온다"
    await sessions[1].reflect()
    assert await poller.tick() == 0

    assert spoken == ["회의 임박", "회의 곧 시작"]


def _record(name: str, started: datetime, ended: datetime | None) -> JobRecord:
    return JobRecord(
        job_id=f"schedule:{name}", kind="schedule", label=name, runs=1, running=False,
        last_started_ms=int(started.timestamp() * 1000),
        last_ended_ms=None if ended is None else int(ended.timestamp() * 1000),
    )


async def test_scheduler_restart_drops_the_interrupted_slot_and_runs_the_next_one_once():
    task = ScheduledTask(name="hourly", schedule="0 * * * *", prompt="x")
    svc = SchedulerService(tasks=[task], session_repo=MagicMock(), tool_registry=MagicMock(), model=MagicMock())
    ran: list[datetime] = []

    async def execute(t: ScheduledTask, pick: Any = None) -> str:
        ran.append(datetime(2026, 11, 11, 16))
        return "ok"

    svc._execute_task = execute  # type: ignore[method-assign]
    board = JobBoard(clock=lambda: 0)
    board.load([_record("hourly", datetime(2026, 11, 11, 15, 0, 5), None)])
    svc.set_job_board(board)
    svc._restore_last_runs(croniter)

    # 15시 슬롯은 돌다 죽었다. 되돌리지 않고, 16시 슬롯은 한 번만 돈다
    await asyncio.gather(*svc._tick(datetime(2026, 11, 11, 15, 30), croniter))
    await asyncio.gather(*svc._tick(datetime(2026, 11, 11, 16, 0, 5), croniter))
    await asyncio.gather(*svc._tick(datetime(2026, 11, 11, 16, 0, 10), croniter))

    assert len(ran) == 1


async def test_goal_item_delivered_but_not_settled_is_told_once_more(tmp_path):
    store, runner, goal = goal_setup(tmp_path)
    svc = SchedulerService(tasks=[], session_repo=MagicMock(), tool_registry=MagicMock(), model=MagicMock())
    settle = runner.settle
    armed = [True]

    def flaky_settle(goal_id: str, delivered: bool) -> None:
        if armed[0]:
            armed[0] = False
            raise Crash("settle")
        settle(goal_id, delivered)

    runner.settle = flaky_settle  # type: ignore[method-assign]
    svc.set_goal_runner(runner)
    spoken: list[str] = []

    async def converse(agent: str, text: str) -> bool:
        spoken.append(text)
        return True

    async def execute(task: ScheduledTask, pick: Any = None) -> str:
        return REPLY

    svc.set_conversation(converse)
    svc._execute_task = execute  # type: ignore[method-assign]
    svc.add_task(goal_task(goal))
    day = datetime(2026, 11, 11)

    with pytest.raises(Crash):
        await asyncio.gather(*svc._tick(day + timedelta(hours=10, seconds=5), croniter))
    await asyncio.gather(*svc._tick(day + timedelta(hours=11, seconds=5), croniter))
    await asyncio.gather(*svc._tick(day + timedelta(hours=12, seconds=5), croniter))

    assert spoken == [SAID, SAID]
    assert store.get(goal.id).reported == ["2026:55A"]


class _FlakySent(SentStore):
    def __init__(self) -> None:
        super().__init__(None)
        self.armed = True

    async def add(self, key: str, now: float) -> None:
        if self.armed:
            self.armed = False
            raise Crash("add")
        await super().add(key, now)


async def test_notification_sent_but_not_remembered_goes_out_once_more_then_stops():
    delivery = Delivery(_FlakySent(), clock=lambda: 100.0, retries=0)
    sent = 0

    async def send() -> int:
        nonlocal sent
        sent += 1
        return 200

    with pytest.raises(Crash):
        await delivery.deliver("slack", {"text": "hi"}, send)
    second = await delivery.deliver("slack", {"text": "hi"}, send)
    third = await delivery.deliver("slack", {"text": "hi"}, send)

    assert (sent, second, third) == (2, 200, None)
