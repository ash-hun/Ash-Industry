"""[test] 창 고르기, 제외 앱, 글자 찾기, 좌표 변환 규칙."""

import pytest
from desktop_worker.screen_rules import (
    Spot,
    Window,
    TextBox,
    ScreenRefused,
    find_text,
    to_screen,
    is_covered,
    clean_label,
    choose_window,
    parse_windows,
)


def win(app, z, **kw):
    return Window(**{"app": app, "pid": 1, "window_id": z, "x": 0, "y": 0, "width": 800, "height": 600, "z": z, **kw})


def line(text, y, x=0.0, width=0.2):
    return TextBox(text, x, y, width, 0.02)


def test_parse_windows_orders_front_first_and_drops_slivers():
    def item(app, n, height, **kw):
        bounds = {"x": 0, "y": 0, "width": 800, "height": height}
        return {"app_name": app, "pid": n, "window_id": n, "bounds": bounds, **kw}

    raw = [
        item("A", 1, 600, z_index=1, is_on_screen=True, on_current_space=False),
        item("B", 2, 41, z_index=9),
        item("C", 3, 600, z_index=5, is_on_screen=True, on_current_space=True),
    ]
    assert [(w.app, w.visible) for w in parse_windows(raw)] == [("C", True), ("A", False)]


def test_choose_window_skips_hud_and_matches_app_name():
    windows = [win("Ash Industry", 3), win("Safari", 2), win("시스템 설정", 1, visible=False)]
    assert choose_window(windows, "", [], ["Ash Industry"]).app == "Safari"
    assert choose_window(windows, "시스템", [], []).app == "시스템 설정"
    with pytest.raises(ScreenRefused, match="메모") as refused:
        choose_window(windows, "메모", [], [])
    assert "Safari" not in str(refused.value)


@pytest.mark.parametrize("app", ["", "1password"])
def test_choose_window_refuses_secret_apps(app):
    with pytest.raises(ScreenRefused, match="비밀"):
        choose_window([win("1Password 8", 2), win("Safari", 1)], app, ["1Password"], [])


def test_find_text_prefers_exact_then_containing_then_similar():
    boxes = [line("다크 모드는 밤에 좋다", 0.1), line("다크", 0.5), line("키브드", 0.7)]
    assert [(s.text, round(s.y, 2)) for s in find_text(boxes, ["다크 모드", "다크"])] == [("다크", 0.51)]
    assert [s.text for s in find_text(boxes, ["다크모드"])] == ["다크모드"]
    close = find_text(boxes, ["키보드"])
    assert [(s.text, s.exact) for s in close] == [("키보드", False)]


def test_find_text_does_not_mix_up_other_words():
    boxes = [line("야간 모드", 0.1), line("로그인", 0.2), line("끄기", 0.3)]
    assert find_text(boxes, ["다크 모드", "로그아웃", "켜기", " "]) == []


def test_find_text_orders_top_down_and_aims_inside_a_joined_line():
    boxes = [line("Goals", 0.9), line("goals", 0.2)]
    assert [round(s.y, 2) for s in find_text(boxes, ["GOALS"])] == [0.21, 0.91]
    first = find_text([line("가나 다라 마바", 0, width=0.6)], ["가나"])[0]
    assert first.x == pytest.approx(0.1)


def test_to_screen_scales_by_window():
    assert to_screen(win("A", 1, x=-100, y=50), Spot("가", 0.5, 0.5, True)) == (300, 350)


def test_is_covered_only_counts_windows_in_front():
    target = win("A", 5)
    windows = [win("Front", 9, width=100, height=100), target, win("Back", 1)]
    assert is_covered(windows, target, 50, 50)
    assert not is_covered(windows, target, 500, 500)


def test_clean_label_is_one_short_line():
    assert clean_label("  다크\n모드 ") == "다크 모드"
    assert clean_label("") == "여기"
    assert len(clean_label("가" * 99)) == 24
