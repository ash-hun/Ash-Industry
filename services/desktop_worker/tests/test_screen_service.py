"""[test] 글자를 찾은 자리에 포인터 하나를 두고, 못 찾거나 가렸으면 화면 내용 없이 거절한다."""

import pytest
from dataclasses import replace
from test_screen_rules import line, win
from desktop_worker.screen_rules import ScreenRefused
from desktop_worker.screen_service import ScreenService


class FakeCua:
    def __init__(self):
        self.open = [win("시스템 설정", 2, x=100, y=100, width=400, height=300)]
        self.later = None
        self.captures = 0
        self.calls = []

    async def windows(self):
        return self.later if self.later is not None and self.captures else self.open

    async def capture(self, window):
        self.captures += 1
        return b"png"

    async def show_pointer(self, label, x, y):
        self.calls.append(("show", label, round(x), round(y)))

    async def hide_pointer(self, label):
        self.calls.append(("hide", label))


class FakeReader:
    def read(self, image):
        return [line("다크", 0.49, 0.4), line("비밀 메모", 0.1), line("켬", 0.2), line("켬", 0.6)]


@pytest.fixture
def cua():
    return FakeCua()


@pytest.fixture
def service(cua):
    return ScreenService(cua, FakeReader(), ["암호"], ["Ash Industry"])


async def test_points_at_the_text_even_if_the_window_moved(cua, service):
    cua.later = [replace(cua.open[0], x=500)]
    done = await service.point(["다크 모드", "다크"])
    assert (done.app, done.text, done.total) == ("시스템 설정", "다크", 1)
    assert cua.calls == [("show", "다크", 700, 250)]


async def test_nth_picks_one_of_the_same_texts(cua, service):
    assert (await service.point(["켬"], nth=2)).total == 2
    assert cua.calls[0][3] == 283
    with pytest.raises(ScreenRefused, match="2곳"):
        await service.point(["켬"], nth=3)


async def test_point_twice_is_the_same_and_new_label_replaces_old(cua, service):
    for text in ("다크", "다크", "켬"):
        await service.point([text])
    assert [c[:2] for c in cua.calls] == [("show", "다크"), ("show", "다크"), ("hide", "다크"), ("show", "켬")]
    assert await service.clear() is True
    assert await service.clear() is False


async def test_missing_text_is_refused_without_screen_content(cua, service):
    with pytest.raises(ScreenRefused) as refused:
        await service.point(["로그아웃"])
    assert "비밀" not in str(refused.value) and "다크" not in str(refused.value)
    assert cua.calls == []


async def test_refuses_when_hidden_gone_or_covered(cua, service):
    window = cua.open[0]
    for message, later in [("사라졌다", []), ("가린다", [win("Safari", 9), window])]:
        cua.later = later
        with pytest.raises(ScreenRefused, match=message) as refused:
            await service.point(["다크"])
        assert "Safari" not in str(refused.value)
        cua.captures = 0
    cua.open = [replace(window, visible=False)]
    with pytest.raises(ScreenRefused, match="화면에 없다"):
        await service.point(["다크"], "시스템")
    assert cua.captures == 0 and cua.calls == []
