"""[app] 곁에서 듣기가 견줄 사실(열린 약속과 앞으로의 캘린더 일정)을 모은다."""

import re
from typing import TYPE_CHECKING, Any
from datetime import datetime, timedelta
from collections.abc import Awaitable, Callable

from ash_industry.voice.overhear_judge import Fact
from ash_industry.common.logger import get_logger

if TYPE_CHECKING:
    from ash_industry.agent_layer.openloop.openloop_store import OpenLoopStore

CALENDAR_TOOL = "get_events"
CALENDAR_DAYS = 30
CALENDAR_MAX = 25
CALENDAR_TTL = timedelta(minutes=10)
LOOP_MAX = 20
FACT_MAX_CHARS = 160
WEEKDAYS = "월화수목금토일"
DAY_WORDS = {0: "오늘 ", 1: "내일 ", 2: "모레 "}
# workspace-mcp 의 get_events 한 줄: - "제목" (Starts: 2026-12-30T17:30:00+09:00 [...], Ends: ...
_EVENT = re.compile(r'^- "(?P<title>.+?)" \(Starts: (?P<start>\d{4}-\d\d-\d\d(?:T[\d:.]+(?:[+-]\d\d:\d\d|Z)?)?)', re.M)

CallTool = Callable[[str, dict[str, Any]], Awaitable[str]]

logger = get_logger(__name__)


def when_text(at: datetime, now: datetime, all_day: bool = False) -> str:
    """모델이 날짜를 계산하지 않게 오늘, 내일과 요일까지 적는다. 순수 함수."""
    day = f"{DAY_WORDS.get((at.date() - now.date()).days, '')}{at.month}월 {at.day}일 {WEEKDAYS[at.weekday()]}요일"
    return day if all_day else f"{day} {at:%H:%M}"


def event_facts(raw: str, now: datetime) -> list[Fact]:
    """캘린더 도구의 답에서 일정마다 사실 하나. 읽지 못한 줄은 건너뛴다. 순수 함수."""
    facts = []
    for found in _EVENT.finditer(raw):
        start = found["start"]
        try:
            at = datetime.fromisoformat(start)
        except ValueError:
            continue
        at = at.astimezone(now.tzinfo) if at.tzinfo is not None else at.replace(tzinfo=now.tzinfo)
        title = " ".join(found["title"].split())[:FACT_MAX_CHARS]
        facts.append(Fact(f"event:{start}:{title}", f"일정: {title} ({when_text(at, now, 'T' not in start)})"))
    return facts


class OverhearFacts:
    """캘린더는 CALENDAR_TTL 동안 다시 묻지 않는다. 읽지 못하면 앞서 읽은 것을 쓴다."""

    def __init__(self, loops: "OpenLoopStore | None", calendar: CallTool | None, now: Callable[[], datetime]) -> None:
        self._loops = loops
        self._calendar = calendar
        self._now = now
        self._raw = ""
        self._read_at: datetime | None = None

    async def __call__(self) -> list[Fact]:
        now = self._now()
        return [*await self._loop_facts(now), *await self._events(now)]

    async def _loop_facts(self, now: datetime) -> list[Fact]:
        if self._loops is None:
            return []
        facts = []
        for loop in await self._loops.list_open(limit=LOOP_MAX):
            tail = ""
            if loop.due_ms is not None:
                tail = f" (기한 {when_text(datetime.fromtimestamp(loop.due_ms / 1000, now.tzinfo), now)})"
            facts.append(Fact(f"loop:{loop.id}", f"할 일: {loop.description[:FACT_MAX_CHARS]}{tail}"))
        return facts

    async def _events(self, now: datetime) -> list[Fact]:
        if self._calendar is None:
            return []
        if self._read_at is None or now - self._read_at >= CALENDAR_TTL:
            # 실패해도 시각을 남긴다. 말소리마다 다시 묻지 않게
            self._read_at = now
            try:
                self._raw = await self._calendar(CALENDAR_TOOL, {
                    "max_results": CALENDAR_MAX, "time_min": now.isoformat(timespec="seconds"),
                    "time_max": (now + timedelta(days=CALENDAR_DAYS)).isoformat(timespec="seconds"),
                })
            except Exception as exc:
                logger.info(f"[Voice] 캘린더를 읽지 못했다: {type(exc).__name__}")
        return event_facts(self._raw, now)
