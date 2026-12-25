"""[core] 스케줄 루프. 때가 된 cron 작업과 한 번 실행 작업을 새 세션에서 돌리고 결과를 알린다."""

import copy
import uuid
import asyncio
from functools import partial
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any
from datetime import datetime, timedelta
from dataclasses import dataclass, replace
from collections.abc import Awaitable, Callable, Coroutine

from ash_industry.core.scheduler.task import ScheduledTask, run_kind_for, task_label
from ash_industry.memory.scope import LOCAL_USER, MAIN_AGENT, MemoryScope
from ash_industry.core.scheduler.tool import SCHEDULE_TOOL
from ash_industry.core.goals.tool import GOAL_TOOL
from ash_industry.common.logger import get_logger

if TYPE_CHECKING:
    from ash_industry.agent_layer.session.session_protocol import SessionRepo
    from ash_industry.core.skills.skills_registry import SkillRegistry
    from ash_industry.core.policy.capability import CapabilityIssuer
    from ash_industry.core.budget.budget_ledger import BudgetLedger
    from ash_industry.core.tools.tools_registry import ToolRegistry
    from ash_industry.core.workflow.workflow_types import JobRecord
    from ash_industry.core.policy.decision_log import DecisionLog
    from ash_industry.model_layer.model_types import ModelConfig
    from ash_industry.core.policy.sandbox import DefaultSandbox
    from ash_industry.core.plugins.runner import PluginRunner
    from ash_industry.core.workflow.job_board import JobBoard
    from ash_industry.core.goals.runner import GoalRunner
    from ash_industry.core.policy.mcp_gate import McpGate


# 실행 결과(알림)를 받아 화면에 전달하는 콜백. web 서버가 열린 HUD 로 방송한다.
Notify = Callable[[dict[str, Any]], Awaitable[None]]
# (에이전트 id, 말) -> 그 에이전트의 대화 세션에 건넸는가. 못 건넸으면 스케줄 알림으로 보낸다
Converse = Callable[[str, str], Awaitable[bool]]

# 목표 차례가 하지 않는 일: 새 목표와 새 일정 만들기. 목표가 스스로 일을 불리지 않게 한다
GOAL_TURN_EXCLUDED = (GOAL_TOOL, SCHEDULE_TOOL)
# 루프 주기. 한 번 실행(run_at) 알림이 이만큼까지 늦을 수 있다.
TICK_SEC = 10
# 작업 기록(JobBoard)의 job_id 머리. 기동 때 마지막으로 돌린 cron 슬롯을 여기서 되찾는다
SCHEDULE_JOB_PREFIX = "schedule:"
# 지금 실행(_run) 이 전달 뒤에 부를 도구 settle 목록. 실행 밖에서 부른 도구는 None 이라 바로 기록한다
_settles: ContextVar[list[Callable[[bool], None]] | None] = ContextVar("ash_scheduler_settles", default=None)

# 연결이 끊겨 실패한 차례를 다시 하기까지의 분. 합이 2시간 18분이라 3시간 간격 체크인은 다음 차례 전에 끝난다.
# ponytail: 연결됐는지 따로 보지 않고 시간만 잰다, 잠깐 깨는 일이 잦아 횟수를 다 쓰면 연결 확인을 앞에 둔다
RETRY_MINUTES = (1, 2, 5, 10, 20, 40, 60)
# 작업 기록의 이유 머리. 재시작 뒤 다시 할 차례를 이것으로 알아본다
CONNECTION_LOST = "연결이 끊겼다"
# 조용한 작업([quiet] 를 답할 수 있는 작업)은 이만큼 잇달아 실패해야 알린다
QUIET_FAILS = 2


@dataclass(frozen=True)
class CronSlot:
    """cron 작업의 한 차례. retries 는 이 차례를 다시 한 횟수, next_at 은 다시 할 시각이다."""

    at: datetime
    fired: datetime
    retries: int = 0
    next_at: datetime | None = None


@dataclass
class RunFailure:
    """지금 실행이 실패한 이유. lost 면 연결이 끊긴 실패다."""

    reason: str = ""
    lost: bool = False


# 지금 실행(_run) 의 실패 이유를 적을 곳. 실행 밖에서는 None
_failure: ContextVar[RunFailure | None] = ContextVar("ash_scheduler_failure", default=None)


@dataclass(frozen=True)
class TaskAgent:
    """main 이 아닌 에이전트로 작업을 돌릴 때 쓰는 것. 조립 층이 에이전트 정의에서 만들어 준다."""

    model: "ModelConfig"
    system_prompt: str | None
    agent_name: str
    # 그 에이전트 정의가 고른 도구. None 이면 스케줄러의 레지스트리(main 의 도구)를 쓴다
    tools: "ToolRegistry | None" = None
    # 경계의 "먼저 물어야 하는 일". 사람이 없는 작업과 목표 차례에서는 쓰지 않는다
    ask_tools: tuple[str, ...] = ()


# 에이전트 id → TaskAgent. 모르는 id 면 None
AgentResolver = Callable[[str], "TaskAgent | None"]
# 에이전트 id → auto mode 가 켜져 있는가. 켜진 에이전트의 무인 실행은 승인 대상 도구를 묻지 않고 돌린다
AutoApprove = Callable[[str], bool]
# task 작업의 답이 이것이면 알릴 것이 없다는 뜻이다(체크인). 빈 글과 같이 보내지 않고 성공으로 적는다
QUIET_REPLY = "[quiet]"

logger = get_logger(__name__)


def finished_run(record: "JobRecord") -> bool:
    """기록된 마지막 실행이 끝까지 갔는가. 돌다 죽은 실행(끝 시각이 시작보다 앞)은 아니다. 순수 함수."""
    return (
        record.last_started_ms is not None
        and record.last_ended_ms is not None
        and record.last_ended_ms >= record.last_started_ms
    )


def slot_at(schedule: str, started: datetime, croniter: Any) -> datetime | None:
    """started 에 돌린 실행이 맡았던 cron 슬롯(started 이전의 마지막 슬롯). cron 을 못 읽으면 None. 순수 함수."""
    try:
        slot: datetime = croniter(schedule, started).get_prev(datetime)
    except Exception:
        return None
    return slot


def next_retry(slot: CronSlot) -> CronSlot | None:
    """실패한 차례를 다시 할 때. 횟수를 다 썼으면 None. 순수 함수."""
    if slot.retries >= len(RETRY_MINUTES):
        return None
    return replace(slot, next_at=slot.fired + timedelta(minutes=RETRY_MINUTES[slot.retries]))


def retryable(task: ScheduledTask) -> bool:
    """처음부터 다시 해도 되는 작업인가. act 작업은 끊기기 전에 이미 쓴 것이 있을 수 있어 뺀다. 순수 함수."""
    return task.kind == "task" and run_kind_for(task) == "notify"


def job_outcome(text: str | None, delivered: bool, reason: str = "") -> tuple[bool, str]:
    """작업 기록에 적을 (성공, 오류). 실패는 못 만든 것(None)과 만들었는데 못 건넨 것뿐이다.

    알릴 것이 없어 빈 글을 준 차례는 성공이다. 이걸 실패로 적으면 새 소식이 드문 팀 에이전트가 매 정각 실패로 쌓여
    Ion 이 연속 실패 사고를 열고, 성공 시각이 한 번도 안 찍혀 정체 규칙은 영영 안 울렸다(11-13 실측). 순수 함수.
    """
    if text is None:
        return False, reason or "결과를 만들지 못했다"
    if not text.strip() or delivered:
        return True, ""
    return False, "결과를 건네지 못했다"


class SchedulerService:
    """스케줄 루프. cron 반복 작업(croniter)과 정한 시각 한 번 실행(run_at) 작업.

    - 각 작업은 PermissiveSandbox + 필터된 ToolRegistry로 실행
    - HITL approval 없이 자율 실행
    - 결과는 notify 콜백으로 전달한다(설정돼 있을 때)
    """

    def __init__(
        self,
        tasks: list[ScheduledTask],
        session_repo: "SessionRepo",
        tool_registry: "ToolRegistry",
        model: "ModelConfig",
        schedules_dir: str | None = None,
        plugin_runner: "PluginRunner | None" = None,
        skill_registry: "SkillRegistry | None" = None,
        dangerous_patterns: list[str] | None = None,
        mcp_gate: "McpGate | None" = None,
        budget: "BudgetLedger | None" = None,
        decision_log: "DecisionLog | None" = None,
        auto_approve: AutoApprove | None = None,
        capability: "CapabilityIssuer | None" = None,
        hard_blocked_tools: list[str] | None = None,
    ) -> None:
        self._budget = budget
        self._capability = capability
        self._hard_blocked = list(hard_blocked_tools or [])
        self._tasks = tasks
        self._dangerous_patterns = dangerous_patterns
        self._mcp_gate = mcp_gate
        self._decision_log = decision_log
        self._auto_approve = auto_approve
        # 작업의 에이전트마다 sandbox 하나. auto mode 는 매번 물어 HUD 에서 바꾸면 다음 실행부터 따른다
        self._sandboxes: dict[str, DefaultSandbox] = {}
        # 설정되면 새 작업·토글을 이 디렉토리의 YAML 로 저장해 재시작 후에도 남긴다.
        self._schedules_dir = schedules_dir
        self._session_repo = session_repo
        self._tool_registry = tool_registry
        self._model = model
        # 주지 않으면 빈 것으로 둔다. None 을 세션에 넘기면 훅 호출에서 작업이 실패한다
        from ash_industry.core.skills.skills_registry import SkillRegistry
        from ash_industry.core.plugins.runner import PluginRunner

        self._plugin_runner = plugin_runner if plugin_runner is not None else PluginRunner()
        self._skill_registry = skill_registry if skill_registry is not None else SkillRegistry()
        self._running = False
        self._task_handle: asyncio.Task[None] | None = None
        self._notify: Notify | None = None
        self._converse: Converse | None = None
        self._agent_resolver: AgentResolver | None = None
        self._goals: GoalRunner | None = None
        self._jobs: JobBoard | None = None
        self._last_run: dict[str, datetime] = {}  # cron 작업별 마지막으로 실행한 cron 슬롯
        self._retries: dict[str, CronSlot] = {}  # 연결이 끊겨 다시 할 차례
        self._told_failing: set[str] = set()  # 잇단 실패를 이미 알린 조용한 작업. 성공하면 뺀다
        self._bg: set[asyncio.Task[None]] = set()

    def set_agent_resolver(self, resolver: AgentResolver | None) -> None:
        """main 이 아닌 작업의 에이전트를 찾는 함수. 에이전트 레지스트리를 만든 뒤 조립 층이 단다."""
        self._agent_resolver = resolver

    def set_job_board(self, board: "JobBoard | None") -> None:
        """실행마다 시작과 끝, 전달 여부를 적을 곳. Web 이 Workflow 화면을 위해 단다."""
        self._jobs = board

    def set_goal_runner(self, runner: "GoalRunner | None") -> None:
        """kind: goal 작업을 진행할 러너. 조립 층이 단다."""
        self._goals = runner

    def run_soon(self, task: ScheduledTask) -> None:
        """다음 때를 기다리지 않고 지금 한 번 돌린다(목표를 맡긴 직후 첫 차례)."""
        self._spawn(self._run_and_deliver(task))

    def set_notifier(self, notify: Notify | None) -> None:
        """실행 결과를 받을 콜백을 단다. web 서버가 기동할 때 연결한다."""
        self._notify = notify

    def set_conversation(self, converse: Converse | None) -> None:
        """deliver: conversation 작업의 결과를 에이전트의 대화로 건넬 함수. web 서버가 기동할 때 연결한다."""
        self._converse = converse

    @property
    def task_count(self) -> int:
        return len([t for t in self._tasks if t.enabled])

    def add_task(self, task: ScheduledTask) -> None:
        """이름이 키다. 같은 이름이 있으면 바꿔 끼우고 없으면 더한다. 두 번 불러도 작업은 하나다."""
        existing = self.get_task(task.name)
        if existing is not None:
            self._tasks.remove(existing)
            task._source = existing._source
        self._tasks.append(task)
        if self._schedules_dir:
            from ash_industry.core.scheduler.scheduler_loader import save_task

            save_task(task, self._schedules_dir)

    def list_tasks(self) -> list[ScheduledTask]:
        """등록된 작업 전부(꺼진 것 포함). 호출부가 목록을 바꿔도 내부 상태는 안전하다."""
        return list(self._tasks)

    def get_task(self, name: str) -> ScheduledTask | None:
        return next((t for t in self._tasks if t.name == name), None)

    def set_enabled(self, name: str, enabled: bool) -> bool:
        """작업을 켜거나 끈다. 파일에서 온 작업이면 원본 YAML 에도 반영한다. 없는 이름이면 False."""
        task = self.get_task(name)
        if task is None:
            return False
        task.enabled = enabled
        if task._source is not None:
            from ash_industry.core.scheduler.scheduler_loader import write_enabled

            write_enabled(task)
        elif self._schedules_dir:
            from ash_industry.core.scheduler.scheduler_loader import save_task

            save_task(task, self._schedules_dir)
        return True

    @staticmethod
    def next_run(task: ScheduledTask, now: datetime | None = None) -> datetime | None:
        """다음 실행 시각. 꺼졌거나, 마감(run_until) 이후이거나, cron 을 못 읽으면 None."""
        if not task.enabled:
            return None
        if task.run_at is not None:
            return task.run_at
        try:
            from croniter import croniter
        except ImportError:
            return None
        now = now or datetime.now()
        try:
            nxt: datetime = croniter(task.schedule, now).get_next(datetime)
        except Exception:
            return None
        if task.run_until is not None and nxt > task.run_until:
            return None
        return nxt

    @staticmethod
    def prev_run(task: ScheduledTask, now: datetime | None = None) -> datetime | None:
        """직전 예정 시각. 켜진 cron 작업만. 한 번 실행 작업은 지난 run_at 이면 그 시각, 아니면 None.

        작업이 등록되기(`_since`) 전의 슬롯은 None 이다. 저녁에 넣은 "9, 12, 15, 18, 21시" 스케줄의 18시를 놓친
        차례로 세면 Ion 이 첫 차례도 오기 전에 정체 사고를 연다(12-13 실측).
        """
        if not task.enabled:
            return None
        now = now or datetime.now()
        if task.run_at is not None:
            return task.run_at if task.run_at <= now else None
        try:
            from croniter import croniter

            prev: datetime = croniter(task.schedule, now).get_prev(datetime)
        except Exception:
            return None
        if task._since is not None and prev < task._since:
            return None
        return prev

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._task_handle = asyncio.create_task(self._loop())
        logger.info(f"[Scheduler] Started with {self.task_count} enabled task(s)")

    async def stop(self) -> None:
        import contextlib
        self._running = False
        if self._task_handle:
            self._task_handle.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task_handle
        logger.info("[Scheduler] Stopped")

    async def _loop(self) -> None:
        try:
            from croniter import croniter
        except ImportError:
            croniter = None
            logger.info(
                "[Scheduler] croniter not installed — cron tasks disabled (one-shot still run). "
                "Run: uv sync --extra scheduler"
            )

        if croniter is not None:
            self._restore_last_runs(croniter)
        while self._running:
            try:
                self._tick(datetime.now(), croniter)
            except Exception as exc:
                # 작업 하나의 잘못으로 다른 작업(새 공고 감시 등)까지 멈추지 않게 한다
                logger.warning(f"[Scheduler] tick failed: {exc!r}")
            await asyncio.sleep(TICK_SEC)

    def _restore_last_runs(self, croniter: Any) -> None:
        """작업 기록에서 cron 작업마다 마지막으로 끝까지 돌린 슬롯을 되찾는다. 재시작 뒤 같은 슬롯을 다시 돌리지 않고,
        지나간 슬롯은 켠 지 60초 규칙 대신 마지막 슬롯 기준으로 하나 따라잡는다. 두 번 불러도 같다."""
        if self._jobs is None:
            return
        for record in self._jobs.records():
            if not record.job_id.startswith(SCHEDULE_JOB_PREFIX) or not finished_run(record):
                continue
            task = self.get_task(record.job_id[len(SCHEDULE_JOB_PREFIX):])
            if task is None or not task.schedule or record.last_started_ms is None:
                continue
            slot = slot_at(task.schedule, datetime.fromtimestamp(record.last_started_ms / 1000), croniter)
            if slot is not None:
                self._last_run[task.name] = slot
                if not record.last_ok and record.last_error.startswith(CONNECTION_LOST) and retryable(task):
                    self._retries[task.name] = CronSlot(at=slot, fired=slot, retries=1, next_at=slot)

    def _tick(self, now_dt: datetime, croniter: Any) -> list[asyncio.Task[None]]:
        """한 번 훑어 때가 된 작업을 띄운다. 띄운 백그라운드 task 목록을 돌려준다."""
        fired: list[asyncio.Task[None]] = []
        for task in list(self._tasks):
            if not task.enabled:
                self._retries.pop(task.name, None)
                continue

            # 정한 시각 한 번. 서버가 꺼져 있어 지난 것도 켜지는 즉시 보낸다(지연 초 표시)
            if task.run_at is not None:
                if now_dt >= task.run_at:
                    delay = int((now_dt - task.run_at).total_seconds())
                    self._retire(task)
                    fired.append(self._spawn(self._fire_once(task, delay)))
                continue

            # 마감 시각이 지난 슬래시 명령 작업은 자동 만료
            if task.run_until is not None and now_dt >= task.run_until:
                # 저장 파일에도 꺼 둔다. 메모리에서만 끄면 재시작 때 다시 켜진다
                self.set_enabled(task.name, False)
                logger.info(f"[Scheduler] Task '{task.name}' expired (run_until={task.run_until})")
                continue
            if croniter is None or not task.schedule:
                continue
            # datetime 으로 넘겨야 로컬 시간대로 해석된다. float epoch 를 주면 croniter 가 UTC 로 계산해
            # "매일 9시"가 18시(KST)에 뜬다.
            try:
                prev: datetime = croniter(task.schedule, now_dt).get_prev(datetime)
            except Exception as exc:
                logger.info(f"[Scheduler] Cron parse error for '{task.name}': {exc}")
                continue
            if self._due(task.name, prev, now_dt):
                late = (now_dt - prev).total_seconds()
                if late >= 60:
                    # 절전에서 깨어나 지난 슬롯을 늦게 돌린다. 사이에 버린 슬롯이 있었는지 로그로만 알 수 있다
                    logger.info(
                        f"[Scheduler] '{task.name}' catching up slot {prev.isoformat()} late={late:.0f}s"
                        f" last={self._last_run[task.name].isoformat()}"
                    )
                self._last_run[task.name] = prev
                self._retries.pop(task.name, None)
                fired.append(self._spawn(self._run_and_deliver(task, CronSlot(at=prev, fired=now_dt))))
                continue
            waiting = self._retries.get(task.name)
            if waiting is not None and waiting.next_at is not None and now_dt >= waiting.next_at:
                del self._retries[task.name]
                again = CronSlot(at=waiting.at, fired=now_dt, retries=waiting.retries + 1)
                logger.info(f"[Scheduler] '{task.name}' retrying slot {again.at.isoformat()} ({again.retries})")
                fired.append(self._spawn(self._run_and_deliver(task, again)))
        return fired

    def _due(self, name: str, prev: datetime, now_dt: datetime) -> bool:
        """직전 cron 슬롯을 지금 돌릴지.

        한 번이라도 돌린 작업은 마지막으로 돌린 슬롯보다 뒤면 경과 시간과 무관하게 돌린다. 호스트가 절전에
        들어가 정각을 지나치면(11-11 실측, 네 슬롯) 깨어난 뒤 가장 최근 슬롯 하나만 따라잡고 그 사이 슬롯은 버린다.
        아직 한 번도 돌리지 않은 작업(기동 직후)은 슬롯이 60초 안일 때만 돌려, 켤 때마다 모든 cron 작업이
        터지지 않게 한다.
        """
        last = self._last_run.get(name)
        if last is None:
            return (now_dt - prev).total_seconds() < 60
        return last < prev

    def _spawn(self, coro: Coroutine[Any, Any, None]) -> asyncio.Task[None]:
        t = asyncio.create_task(coro)
        self._bg.add(t)
        t.add_done_callback(self._bg.discard)
        t.add_done_callback(self._on_task_done)
        return t

    def remove_task(self, name: str) -> bool:
        """작업을 목록과 저장 파일에서 내린다. 없는 이름이면 False. 두 번 불러도 작업은 없다."""
        task = self.get_task(name)
        if task is None:
            return False
        self._retire(task)
        return True

    def _retire(self, task: ScheduledTask) -> None:
        """한 번 실행 작업을 목록과 저장 파일에서 내린다(두 번 울리지 않게 실행 전에)."""
        if task in self._tasks:
            self._tasks.remove(task)
        self._retries.pop(task.name, None)
        task.enabled = False
        from ash_industry.core.scheduler.scheduler_loader import remove_task_file

        remove_task_file(task, self._schedules_dir)

    async def _fire_once(self, task: ScheduledTask, delay_sec: int) -> None:
        await self._run(task, delay_sec)

    async def _run_and_deliver(self, task: ScheduledTask, slot: CronSlot | None = None) -> None:
        await self._run(task, 0, slot)

    def _fail(self, task: ScheduledTask, reason: str, lost: bool = False) -> None:
        """실패를 로그와 지금 실행의 기록에 남긴다."""
        logger.info(f"[Scheduler] Task '{task.name}' failed: {reason}")
        failure = _failure.get()
        if failure is not None:
            failure.reason, failure.lost = f"{CONNECTION_LOST}: {reason}" if lost else reason, lost

    def _retry_later(self, task: ScheduledTask, slot: CronSlot | None) -> bool:
        """연결이 끊겨 실패한 차례를 남겨 둔다. 다시 할 수 없는 작업이거나 횟수를 다 썼으면 False."""
        if slot is None or not retryable(task) or (later := next_retry(slot)) is None:
            return False
        # 실행이 길어져 그 사이 다음 차례가 시작됐으면 지난 차례는 버린다
        if self._last_run.get(task.name) == slot.at and self.get_task(task.name) is task:
            self._retries[task.name] = later
        return True

    def _tell_failure(self, task: ScheduledTask, slot: CronSlot | None) -> bool:
        """이 실패를 알릴지. 조용한 작업은 차례가 잇달아 실패할 때 한 번만 알린다."""
        if self._jobs is None or QUIET_REPLY not in task.prompt:
            return True
        record = self._jobs.get(f"{SCHEDULE_JOB_PREFIX}{task.name}")
        streak = (record.fail_streak if record is not None else 0) + (0 if slot is not None and slot.retries else 1)
        if streak < QUIET_FAILS or task.name in self._told_failing:
            return False
        self._told_failing.add(task.name)
        return True

    async def _run(self, task: ScheduledTask, delay_sec: int, slot: CronSlot | None = None) -> None:
        # 이번 실행에서 부른 도구 중 전달 뒤에 기록하는 것. 실행마다 따로라 같은 작업이 겹쳐 돌아도 섞이지 않는다
        settles: list[Callable[[bool], None]] = []
        token = _settles.set(settles)
        failure = RunFailure()
        failure_token = _failure.set(failure)
        job_id = f"{SCHEDULE_JOB_PREFIX}{task.name}"
        if self._jobs is not None:
            await self._jobs.start(job_id, "schedule", task.description or task.name)
        text: str | None = None
        delivered = False
        try:
            text = await self._produce(task)
            if text is not None:
                self._told_failing.discard(task.name)
            later = text is None and failure.lost and self._retry_later(task, slot)
            if text is not None or (not later and self._tell_failure(task, slot)):
                delivered = await self._deliver(task, text, delay_sec)
        finally:
            _settles.reset(token)
            _failure.reset(failure_token)
            if self._jobs is not None:
                ok, error = job_outcome(text, delivered, failure.reason)
                # 만들지 못했거나 알릴 것이 없던 차례는 건넬 것이 없어 delivered 가 None. 만들었는데 못 건넨 것과 가른다
                nothing = text is None or not text.strip()
                await self._jobs.finish(
                    job_id, ok, error, delivered=None if nothing else delivered,
                    same_slot=slot is not None and slot.retries > 0,
                )
        for settle in settles:
            try:
                settle(delivered)
            except Exception as exc:
                logger.info(f"[Scheduler] settle failed for '{task.name}': {exc!r}")
        if task.kind == "goal" and self._goals is not None:
            # 목표 항목은 건넨 뒤에야 알린 것으로 적는다. 못 건넸으면 다음 차례에 다시 온다
            self._goals.settle(str(task.args.get("goal", "")), delivered)

    async def _produce(self, task: ScheduledTask) -> str | None:
        """알릴 글. 실패하면 None."""
        if task.kind == "reminder":
            return task.prompt
        if task.kind == "tool":
            return await self._execute_tool(task)
        if task.kind == "goal":
            return await self._execute_goal(task)
        return await self._execute_task(task)

    async def _deliver(self, task: ScheduledTask, text: str | None, delay_sec: int) -> bool:
        """결과를 대화(deliver: conversation)나 notify 로 보낸다. text 가 None 이면 실행 실패. 건넸으면 True."""
        if task.kind != "reminder" and text is not None and not text.strip():
            # 도구, 목표 차례, 체크인 작업이 알릴 것이 없다고 빈 글을 줬다(새 공고 없음, 이미 알림, [quiet])
            logger.info(f"[Scheduler] Task '{task.name}' had nothing to report")
            return False
        if task.deliver == "conversation" and text is not None and self._converse is not None:
            try:
                if await self._converse(task.agent, text):
                    return True
            except Exception as exc:
                logger.info(f"[Scheduler] conversation delivery failed for '{task.name}': {exc!r}")
            logger.info(f"[Scheduler] '{task.name}' has no conversation to join, sent as a notice")
        # 대화로 건네는 데는 알림 채널이 필요 없다. 알림으로 보낼 때만 본다
        if self._notify is None:
            return False
        payload = {
            "type": "reminder",
            "id": uuid.uuid4().hex,
            "name": task.name,
            "label": task_label(task),  # 알림 제목. /schedule 이 붙인 이름(once-xxxx)은 보이지 않는다
            "kind": task.kind,
            "agent": task.agent,
            "once": task.run_at is not None,
            "title": task.description or task_label(task),
            "text": text if text is not None else "실행에 실패했습니다.",
            "error": text is None,
            "delayed_sec": delay_sec,
            "fired_at": datetime.now().astimezone().isoformat(),
        }
        try:
            await self._notify(payload)
        except Exception as exc:
            logger.info(f"[Scheduler] notify failed for '{task.name}': {exc!r}")
            return False
        return text is not None

    def _on_task_done(self, future: asyncio.Task[None]) -> None:
        """fire-and-forget task의 예외가 소실되지 않도록 로깅."""
        if not future.cancelled() and (exc := future.exception()):
            logger.info(f"[Scheduler] Unhandled exception in background task: {exc!r}")

    async def _execute_goal(self, task: ScheduledTask) -> str | None:
        """목표 한 차례. 알릴 말(없으면 빈 글). 러너가 없으면 실패(None)."""
        if self._goals is None:
            self._fail(task, "목표 러너가 없다")
            return None
        resolved = self._resolve(task)
        ask = sorted({*self._ask_tools(task, resolved), *GOAL_TURN_EXCLUDED})
        auto = sorted(t.name for t in self._registry_for(task, resolved).list_all() if t.name not in ask)

        async def run(prompt: str, pick: Callable[["ToolRegistry"], "ToolRegistry"]) -> str | None:
            return await self._execute_task(task.model_copy(update={"prompt": prompt}), pick)

        async def replay(name: str, params: dict[str, Any]) -> str | None:
            from ash_industry.core.goals.runner import step_registry

            # 모델이 부를 때와 같은 도구 포장(사용자만 정할 값 버리기)을 거친다
            registry = step_registry(self._registry_for(task, resolved), tuple(ask))
            return await self._call_tool(task, registry, name, params)

        return await self._goals.step(str(task.args.get("goal", "")), auto, ask, run, replay)

    async def _execute_task(
        self, task: ScheduledTask, pick: "Callable[[ToolRegistry], ToolRegistry] | None" = None
    ) -> str | None:
        """작업 프롬프트를 새 세션에서 실행하고 최종 답을 돌려준다. 실패하면 None. pick 은 쓸 도구를 다시 고른다."""
        from ash_industry.core.policy.authenticator import NoAuthAuthenticator
        from ash_industry.core.policy.pipeline import SecurityPipeline
        from ash_industry.core.policy.policy import AllowAllPolicy
        from ash_industry.core.session import AgentSession

        logger.info(f"[Scheduler] Executing task '{task.name}'")

        resolved = self._resolve(task)
        if task.agent != MAIN_AGENT and resolved is None:
            self._fail(task, f"모르는 에이전트: {task.agent}")
            return None
        filtered = self._registry_for(task, resolved)
        if pick is not None:
            filtered = pick(filtered)
        else:
            # 사람이 없는 작업이라 물을 수 없다. 먼저 물어야 하는 도구는 빼고 돈다(auto mode 면 그대로 둔다)
            from ash_industry.core.goals.runner import step_registry

            filtered = step_registry(filtered, self._ask_tools(task, resolved), goal_turn=False)

        from ash_industry.core.policy.validator import DefaultInputValidator
        sandbox = self._sandbox_for(task.agent)
        pipeline = SecurityPipeline(
            validator=DefaultInputValidator(),
            authenticator=NoAuthAuthenticator(),
            policy=AllowAllPolicy(),
            sandbox=sandbox,
        )

        model, system_prompt, agent_name = self._model, None, None
        if resolved is not None:
            model, system_prompt, agent_name = resolved.model, resolved.system_prompt, resolved.agent_name

        session_id = task.session_id or f"sched-{task.name}-{uuid.uuid4().hex[:8]}"
        await self._session_repo.create(session_id=session_id, agent_id=task.agent)

        session = AgentSession(
            model=model,
            session_id=session_id,
            security_pipeline=pipeline,
            plugin_runner=self._plugin_runner,
            tool_registry=filtered,
            skill_registry=self._skill_registry,
            session_repo=self._session_repo,
            system_prompt=system_prompt,
            agent_name=agent_name,
            budget=self._budget,
            capability=self._capability,
            run_kind=run_kind_for(task),
        )

        try:
            result = await session.prompt(task.prompt)
            if result is not None and result.error_message is not None:
                # 스트림이 끊기거나 프로바이더가 거절했다. 같은 세션에서 한 번 더 부르면 모델이 한 데까지를 보고 잇는다
                logger.info(f"[Scheduler] Task '{task.name}' provider error, retrying once: {result.error_message}")
                result = await session.prompt(task.prompt)
            if result is not None and result.error_message is not None:
                self._fail(task, result.error_message, result.connection_lost)
                return None
            tokens_in, tokens_out = await self._turn_tokens(session_id)
            # 작업 한 번의 비용을 실제 기록으로 보려고 남긴다(모델 호출 전부의 합)
            logger.info(
                f"[Scheduler] Task '{task.name}' completed → session {session_id}"
                f" tokens in={tokens_in} out={tokens_out}"
            )
            text = result.text() if result is not None else ""
            # 체크인처럼 "알릴 것 없음" 을 모델이 말로 하면 빈 글로 바꿔 보내지 않는다
            return "" if text.strip() == QUIET_REPLY else text
        except Exception as exc:
            self._fail(task, str(exc) or repr(exc))
            return None

    async def _turn_tokens(self, session_id: str) -> tuple[int, int]:
        from ash_industry.model_layer.model_types import AssistantMessage

        try:
            messages = await self._session_repo.get_messages(session_id)
        except Exception:  # 비용 기록이 실패해도 작업 결과는 돌려준다
            return 0, 0
        replies = [m for m in messages if isinstance(m, AssistantMessage)]
        return sum(m.usage.input for m in replies), sum(m.usage.output for m in replies)

    def _auto(self, agent: str) -> bool:
        return self._auto_approve is not None and self._auto_approve(agent)

    def _sandbox_for(self, agent: str) -> "DefaultSandbox":
        """그 에이전트의 무인 실행 sandbox. 위험 명령은 막고, 승인 대상은 비우며, MCP 정책 문(deny, 인자 고정, 상한)은
        선다. MCP ask 도구는 auto mode 가 켜진 에이전트만 허용되고 아니면 물을 사람이 없어 실행하지 않는다."""
        sandbox = self._sandboxes.get(agent)
        if sandbox is None:
            from ash_industry.core.policy.sandbox import DefaultSandbox

            sandbox = DefaultSandbox(
                dangerous_patterns=self._dangerous_patterns, require_approval_for=[], mcp_gate=self._mcp_gate,
                agent_id=agent, decision_log=self._decision_log, auto_approve=lambda: self._auto(agent),
                hard_blocked_tools=self._hard_blocked,
            )
            self._sandboxes[agent] = sandbox
        return sandbox

    def _ask_tools(self, task: ScheduledTask, resolved: TaskAgent | None) -> tuple[str, ...]:
        """이번 실행에서 빼는 '먼저 물어야 하는' 도구. auto mode 가 켜진 에이전트면 없다."""
        if resolved is None or self._auto(task.agent):
            return ()
        return resolved.ask_tools

    def _resolve(self, task: ScheduledTask) -> TaskAgent | None:
        if task.agent == MAIN_AGENT or self._agent_resolver is None:
            return None
        return self._agent_resolver(task.agent)

    def _registry_for(self, task: ScheduledTask, resolved: TaskAgent | None) -> "ToolRegistry":
        """그 에이전트의 도구에서 tools_allowed 만 고르고(비어 있으면 전부), notify run 이면 쓰기 도구를 뺀다."""
        from ash_industry.core.policy.run_rules import notify_registry

        # main 의 레지스트리에는 모든 에이전트의 절차가 있다. 그 에이전트의 것만 보이게 거른다
        base = resolved.tools if resolved is not None and resolved.tools is not None else (
            self._tool_registry.for_agent(task.agent)
        )
        if task.tools_allowed:
            from ash_industry.core.tools.tools_registry import ToolRegistry

            picked = ToolRegistry()
            for name in task.tools_allowed:
                tool = base.get(name)
                if tool:
                    picked.register(tool)
            base = picked
        if run_kind_for(task) == "act":
            return base
        return notify_registry(base, self._mcp_kind_of)

    def _mcp_kind_of(self, name: str) -> str | None:
        info = self._mcp_gate.info(name) if self._mcp_gate is not None else None
        return None if info is None else info.kind

    async def _execute_tool(self, task: ScheduledTask) -> str | None:
        """task.tool 을 task.args 로 바로 부른 글. 도구가 없거나 오류면 None."""
        resolved = self._resolve(task)
        if task.agent != MAIN_AGENT and resolved is None:
            self._fail(task, f"모르는 에이전트: {task.agent}")
            return None
        registry = self._registry_for(task, resolved)
        if registry.get(task.tool) is None:
            self._fail(task, f"모르는 도구: {task.tool}")
            return None
        return await self._call_tool(task, registry, task.tool, dict(task.args))

    async def _call_tool(
        self, task: ScheduledTask, registry: "ToolRegistry", name: str, params: dict[str, Any]
    ) -> str | None:
        """도구 하나를 사람 없이 부른 글. 오류면 None."""
        from ash_industry.core.tools.tools_registry import ToolContext
        from ash_industry.model_layer.model_types import TextContent

        # 결정부터 실행까지 같은 인자. 판정이 본 것과 도구가 받는 것이 다를 수 없게 먼저 복사한다
        params = copy.deepcopy(params)
        call_id = f"sched-{task.name}-{uuid.uuid4().hex[:8]}"
        decision = await self._sandbox_for(task.agent).decide(name, params)
        if decision != "allow":
            # blocked: 위험 명령, policy: MCP 정책, deny: 승인이 필요한 MCP 도구(물을 사람이 없고 auto mode 도 꺼짐)
            self._fail(task, f"허용되지 않은 도구 호출: {name} ({decision})")
            return None
        # 전달 결과를 받는 도구(settle)면 전한 뒤에 기록하게 한다. 감싼 도구는 settle 이 없어 지금처럼 바로 기록한다
        settles = _settles.get()
        settle = getattr(registry.get(name), "settle", None) if settles is not None else None
        later = callable(settle)
        # 스케줄은 사람이 없는 실행이라 로컬 사용자의 범위로 부른다(대화 세션의 memory_scope 와 같은 기본값)
        capability = (
            self._capability.issue(name, params, call_id, task.agent, run_kind=run_kind_for(task))
            if self._capability is not None else None
        )
        context = ToolContext(
            scope=MemoryScope(user_id=LOCAL_USER, agent_id=task.agent), session_id=call_id, settle_later=later,
            capability=capability,
        )
        # 도구의 예외는 레지스트리가 오류 결과로 바꿔 준다
        result = await registry.execute(call_id, name, params, None, context)
        if settles is not None and callable(settle):
            settles.append(partial(settle, call_id))
        text = "\n".join(c.text for c in result.content if isinstance(c, TextContent))
        if result.is_error:
            self._fail(task, text[:200])
            return None
        return text
