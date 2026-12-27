"""app: 곁에서 듣기가 견줄 약속과 캘린더 일정을 읽는 문장으로 바꾸는지 본다."""

from datetime import datetime, timedelta, timezone

from ash_industry.app.overhear_facts import CALENDAR_TTL, OverhearFacts, event_facts
from ash_industry.agent_layer.openloop.openloop_store import OpenLoopStore
from ash_industry.agent_layer.openloop.openloop_types import OpenLoop

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 27, 10, 0, tzinfo=KST)
RAW = """Successfully retrieved 3 events from calendar 'primary' for someone:
- "치과 (정기)" (Starts: 2026-12-28T06:00:00+00:00 [UTC; weekday: Monday], Ends: x) ID: a | Link: b
- "연휴" (Starts: 2026-12-31, Ends: x) ID: a | Link: b
- "깨진 줄" (Starts: 2026-99-99, Ends: x) ID: a | Link: b"""


def test_events_carry_the_local_day_and_skip_unreadable_lines():
    assert [fact.text for fact in event_facts(RAW, NOW)] == [
        "일정: 치과 (정기) (내일 12월 28일 월요일 15:00)", "일정: 연휴 (12월 31일 목요일)",
    ]


async def test_loops_and_cached_events_even_when_the_calendar_fails():
    now, calls = {"at": NOW}, []

    async def calendar(tool, args):
        calls.append(tool)
        if len(calls) > 1:
            raise RuntimeError("offline")
        return RAW

    loops = OpenLoopStore()
    due = int((NOW + timedelta(hours=2)).timestamp() * 1000)
    await loops.add(OpenLoop(id="1", origin_session="s", description="견적 보내기", due_ms=due))
    facts = OverhearFacts(loops, calendar, lambda: now["at"])

    first = await facts()
    await facts()
    now["at"] += CALENDAR_TTL
    later = await facts()

    assert first[0].key == "loop:1"
    assert first[0].text == "할 일: 견적 보내기 (기한 오늘 12월 27일 일요일 12:00)"
    assert len(first) == len(later) == 3
    assert calls == ["get_events"] * 2


async def test_without_sources_there_are_no_facts():
    assert await OverhearFacts(None, None, lambda: NOW)() == []
