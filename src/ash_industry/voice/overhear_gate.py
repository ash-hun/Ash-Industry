"""[voice] 곁에서 듣다가 소리 내어 말해도 되는지 최근 표시와 오늘 말한 횟수로 정한다."""

from datetime import datetime
from dataclasses import dataclass
from collections.abc import Sequence

from ash_industry.voice.overhear_store import Suggestion

# 최근 표시 20개 중 18개가 맞음이어야 풀린다. 틀림이 쌓이면 다시 잠긴다
MARKS_NEEDED = 20
RIGHT_NEEDED = 18
DAILY_MAX = 3


@dataclass(frozen=True)
class SpeakGate:
    marked: int
    right: int
    spoken_today: int
    marks_needed: int = MARKS_NEEDED
    right_needed: int = RIGHT_NEEDED
    daily_max: int = DAILY_MAX

    @property
    def unlocked(self) -> bool:
        return self.marked >= self.marks_needed and self.right >= self.right_needed

    @property
    def opens(self) -> bool:
        return self.unlocked and self.spoken_today < self.daily_max


def speak_gate(newest_first: Sequence[Suggestion], now: datetime) -> SpeakGate:
    """하루는 now 의 시간대로 센다. 순수 함수."""
    marks = [item.mark for item in newest_first if item.mark is not None][:MARKS_NEEDED]
    today = sum(
        item.spoken and datetime.fromtimestamp(item.at_ms / 1000, now.tzinfo).date() == now.date()
        for item in newest_first
    )
    return SpeakGate(len(marks), marks.count("right"), today)
