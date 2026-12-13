"""proactive 의 quiet_rules: 조용한 시간 창 해석과 자정 넘김, 하루 발화 상한의 날짜 전환을 검증한다."""

from datetime import date, datetime

from ash_industry.core.proactive.quiet_rules import DailyCap, parse_quiet_hours, quiet_now


def test_parse_quiet_hours_reads_a_window_and_rejects_bad_shapes():
    assert parse_quiet_hours("22:00-08:00") == (1320, 480)
    assert parse_quiet_hours(" 9:30 - 10 ") == (570, 600)
    assert parse_quiet_hours("") is None
    assert parse_quiet_hours("22:00") is None
    assert parse_quiet_hours("25:00-08:00") is None


def test_quiet_now_wraps_midnight_and_an_empty_window_is_never_quiet():
    window = parse_quiet_hours("22:00-08:00")
    assert quiet_now(datetime(2026, 12, 13, 23, 30), window) is True
    assert quiet_now(datetime(2026, 12, 13, 7, 59), window) is True
    assert quiet_now(datetime(2026, 12, 13, 8, 0), window) is False
    assert quiet_now(datetime(2026, 12, 13, 12, 0), window) is False
    assert quiet_now(datetime(2026, 12, 13, 12, 0), (600, 780)) is True
    assert quiet_now(datetime(2026, 12, 13, 12, 0), (600, 600)) is False
    assert quiet_now(datetime(2026, 12, 13, 23, 30), None) is False


def test_daily_cap_counts_per_day_and_unnote_gives_a_slot_back():
    today = [date(2026, 12, 13)]
    cap = DailyCap(2, today=lambda: today[0])

    assert cap.allow() is True
    cap.note()
    cap.note()
    assert cap.allow() is False and cap.spoken_today == 2
    cap.unnote()
    assert cap.allow() is True
    cap.note()
    today[0] = date(2026, 12, 14)
    assert cap.allow() is True and cap.spoken_today == 0
    assert DailyCap(0).allow() is True
