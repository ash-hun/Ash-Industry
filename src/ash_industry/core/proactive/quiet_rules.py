"""[core] 먼저 말하기의 모델 밖 상한: 조용한 시간 창과 에이전트별 하루 발화 수. 순수 규칙과 작은 카운터."""

from datetime import date, datetime
from collections.abc import Callable

# (시작, 끝) 분 단위 하루 시각. 끝이 시작보다 앞이면 자정을 넘는 창이다
QuietWindow = tuple[int, int]


def parse_quiet_hours(text: str) -> QuietWindow | None:
    """"22:00-08:00" 을 (1320, 480) 으로. 비었거나 모양이 아니면 None. 순수 함수."""
    start, sep, end = text.strip().partition("-")
    if not sep:
        return None
    try:
        a = _minutes(start)
        b = _minutes(end)
    except ValueError:
        return None
    return (a, b)


def _minutes(hhmm: str) -> int:
    hours, _, minutes = hhmm.strip().partition(":")
    h, m = int(hours), int(minutes or "0")
    if not (0 <= h < 24 and 0 <= m < 60):
        raise ValueError(hhmm)
    return h * 60 + m


def quiet_now(now: datetime, window: QuietWindow | None) -> bool:
    """지금이 조용한 시간 안인가. 시작과 끝이 같으면 창이 없다. 순수 함수."""
    if window is None:
        return False
    start, end = window
    minute = now.hour * 60 + now.minute
    if start == end:
        return False
    if start < end:
        return start <= minute < end
    return minute >= start or minute < end


class DailyCap:
    """에이전트 하나의 하루 발화 수 상한. limit 이 0 이하면 상한이 없다. 날짜는 경계에서 받는다."""

    def __init__(self, limit: int, today: Callable[[], date] = date.today) -> None:
        self._limit = limit
        self._today = today
        self._day: date | None = None
        self._count = 0

    def _roll(self) -> None:
        day = self._today()
        if day != self._day:
            self._day, self._count = day, 0

    def allow(self) -> bool:
        if self._limit <= 0:
            return True
        self._roll()
        return self._count < self._limit

    def note(self) -> None:
        self._roll()
        self._count += 1

    def unnote(self) -> None:
        """센 말이 화면에 나가지 못했다. 하루 수에서 뺀다. 0 아래로는 내려가지 않는다."""
        self._roll()
        self._count = max(0, self._count - 1)

    @property
    def spoken_today(self) -> int:
        self._roll()
        return self._count
