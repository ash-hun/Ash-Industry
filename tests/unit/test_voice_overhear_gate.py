"""voice: 최근 표시 20개의 90% 와 하루 3번으로 말하기를 여닫는지 본다."""

import pytest
from datetime import datetime, timedelta, timezone

from ash_industry.voice.overhear_store import Suggestion
from ash_industry.voice.overhear_gate import speak_gate

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 27, 0, 30, tzinfo=KST)


def item(mark=None, spoken=False, at=NOW):
    return Suggestion(
        id="x", at_ms=int(at.timestamp() * 1000), key="k", fact="f", line="l", mark=mark, spoken=spoken
    )


@pytest.mark.parametrize(("right", "wrong", "unlocked"), [(18, 2, True), (17, 3, False), (19, 0, False), (0, 0, False)])
def test_opens_only_at_ninety_percent_of_enough_marks(right, wrong, unlocked):
    items = [item("right")] * right + [item("wrong")] * wrong + [item()] * 5

    assert speak_gate(items, NOW).unlocked is unlocked


def test_recent_wrong_marks_lock_it_again():
    assert not speak_gate([item("wrong")] * 3 + [item("right")] * 50, NOW).unlocked


def test_three_a_day_counted_in_local_days():
    marks = [item("right")] * 20
    yesterday = item(spoken=True, at=NOW - timedelta(hours=1))

    assert speak_gate([item(spoken=True)] * 2 + [yesterday] * 5 + marks, NOW).opens
    full = speak_gate([item(spoken=True)] * 3 + marks, NOW)
    assert (full.unlocked, full.opens, full.spoken_today) == (True, False, 3)
