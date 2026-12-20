"""[desktop_worker] 어느 창을 읽을지, 어디를 가리킬지 정하는 순수 규칙."""

import unicodedata
from typing import Any
from dataclasses import dataclass
from difflib import SequenceMatcher
from collections.abc import Iterable, Sequence

# 이보다 작은 창은 메뉴 막대 조각이나 도구 막대다
MIN_WINDOW_SIDE = 100
# 글자 인식이 획 하나를 틀린 것("키보드"를 "키브드")까지 같은 글로 본다. 짧은 글은 다른 낱말과 헷갈려 보지 않는다
SIMILAR_RATIO = 0.8
SIMILAR_MIN_CHARS = 3
LABEL_MAX_CHARS = 24


class ScreenRefused(Exception):
    """읽거나 가리킬 수 없다. 글은 그대로 모델에 간다."""


@dataclass(frozen=True)
class Window:
    app: str
    pid: int
    window_id: int
    x: float
    y: float
    width: float
    height: float
    z: int
    title: str = ""
    layer: int = 0
    visible: bool = True  # 지금 보는 스페이스에 떠 있는가

    def contains(self, x: float, y: float) -> bool:
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height


@dataclass(frozen=True)
class TextBox:
    """창에서 읽은 글 한 줄. 자리는 왼쪽 위가 원점인 0~1 비율이다. 글은 워커 밖으로 내보내지 않는다."""

    text: str
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class Spot:
    """찾은 자리. text 는 화면의 글이 아니라 찾아 달라고 받은 글이다."""

    text: str
    x: float
    y: float
    exact: bool


def parse_windows(raw: Iterable[dict[str, Any]]) -> list[Window]:
    """Cua Driver 의 창 목록을 앞에 있는 순서로. 작은 조각은 뺀다."""
    found = []
    for item in raw:
        box = item["bounds"]
        if box["width"] < MIN_WINDOW_SIDE or box["height"] < MIN_WINDOW_SIDE:
            continue
        found.append(Window(
            app=str(item["app_name"]), pid=int(item["pid"]), window_id=int(item["window_id"]),
            x=box["x"], y=box["y"], width=box["width"], height=box["height"],
            z=int(item.get("z_index") or 0), title=str(item.get("title") or ""), layer=int(item.get("layer") or 0),
            visible=bool(item.get("is_on_screen")) and item.get("on_current_space") is not False,
        ))
    return sorted(found, key=lambda w: -w.z)


def named(app: str, names: Sequence[str]) -> bool:
    """앱 이름이 목록의 이름으로 시작하는가. "1Password 8" 도 걸린다."""
    folded = app.casefold()
    return any(folded.startswith(name.casefold()) for name in names)


def choose_window(windows: Sequence[Window], app: str, excluded: Sequence[str], skip: Sequence[str]) -> Window:
    """읽을 창. 앱을 주면 그 앱의 맨 앞 창, 비우면 HUD 를 뺀 맨 앞 창."""
    normal = [w for w in windows if w.layer == 0]
    if app.strip():
        wanted = app.strip().casefold()
        hits = [w for w in normal if wanted in w.app.casefold()]
        if not hits:
            raise ScreenRefused(f"'{app}' 창이 없다. 사용자에게 앱을 열어 달라고 하거나 앱 이름을 물어본다")
        chosen = next((w for w in hits if w.visible), hits[0])
    else:
        seen = [w for w in normal if w.visible and not named(w.app, skip)]
        if not seen:
            raise ScreenRefused("지금 화면에 읽을 창이 없다. 사용자에게 앱 이름을 물어본다")
        chosen = seen[0]
    if named(chosen.app, excluded):
        raise ScreenRefused(f"'{chosen.app}' 은 비밀이 보이는 앱이라 읽지 않는다")
    return chosen


def _plain(text: str) -> str:
    return "".join(text.split()).casefold()


def _similar(wanted: str, seen: str) -> bool:
    if min(len(wanted), len(seen)) < SIMILAR_MIN_CHARS:
        return False
    # 한글을 자모로 풀어 견준다. 음절로 견주면 획 하나 차이가 한 글자 차이가 된다
    parts = (unicodedata.normalize("NFD", wanted), unicodedata.normalize("NFD", seen))
    return SequenceMatcher(None, *parts, autojunk=False).ratio() >= SIMILAR_RATIO


def find_text(boxes: Sequence[TextBox], texts: Sequence[str]) -> list[Spot]:
    """찾는 글이 있는 자리를 위에서 아래로. 똑같은 줄, 글을 품은 줄, 비슷한 줄 순으로 처음 걸린 종류만 준다."""
    wanted = [(text, _plain(text)) for text in texts if _plain(text)]
    lines = [(box, _plain(box.text)) for box in sorted(boxes, key=lambda b: (b.y, b.x))]
    for text, plain in wanted:
        if same := [_middle(text, box) for box, seen in lines if seen == plain]:
            return same
    for text, plain in wanted:
        if inside := [_part(text, box, seen, plain) for box, seen in lines if plain in seen]:
            return inside
    for text, plain in wanted:
        if close := [_middle(text, box, exact=False) for box, seen in lines if _similar(plain, seen)]:
            return close
    return []


def _middle(text: str, box: TextBox, exact: bool = True) -> Spot:
    return Spot(text, box.x + box.width / 2, box.y + box.height / 2, exact)


def _part(text: str, box: TextBox, seen: str, plain: str) -> Spot:
    """한 줄에 메뉴 여럿이 붙어 읽히기도 한다. 줄 속 글자 위치의 비율로 자리를 어림한다."""
    at = (seen.index(plain) + len(plain) / 2) / len(seen)
    return Spot(text, box.x + box.width * at, box.y + box.height / 2, True)


def to_screen(window: Window, spot: Spot) -> tuple[float, float]:
    return window.x + spot.x * window.width, window.y + spot.y * window.height


def is_covered(windows: Sequence[Window], target: Window, x: float, y: float) -> bool:
    """그 자리를 다른 창이 가리는가."""
    above = (w for w in windows if w.z > target.z and w.visible and w.layer == 0 and w.window_id != target.window_id)
    return any(w.contains(x, y) for w in above)


def clean_label(label: str) -> str:
    """포인터 밑에 붙는 글. 한 줄로 줄이고, 비면 "여기"."""
    return " ".join(label.split())[:LABEL_MAX_CHARS].strip() or "여기"
