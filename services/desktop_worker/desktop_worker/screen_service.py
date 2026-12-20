"""[desktop_worker] 창을 읽어 찾는 글의 자리에 포인터를 띄운다. 읽은 글과 그림은 돌려주지 않는다."""

import asyncio
from dataclasses import dataclass
from collections.abc import Sequence
from desktop_worker.cua_client import CuaClient
from desktop_worker.text_reader import TextReader
from desktop_worker.screen_rules import (
    ScreenRefused,
    choose_window,
    clean_label,
    find_text,
    is_covered,
    to_screen,
)


@dataclass(frozen=True)
class Pointed:
    """모델에 알려 줄 전부. text 는 모델이 찾아 달라고 한 글이다."""

    app: str
    text: str
    exact: bool
    nth: int
    total: int


class ScreenService:
    def __init__(
        self, cua: CuaClient, reader: TextReader, excluded_apps: Sequence[str], skip_apps: Sequence[str],
    ) -> None:
        self._cua = cua
        self._reader = reader
        self._excluded = tuple(excluded_apps)
        self._skip = tuple(skip_apps)
        self._label: str | None = None

    async def point(self, texts: Sequence[str], app: str = "", nth: int = 1) -> Pointed:
        window = choose_window(await self._cua.windows(), app, self._excluded, self._skip)
        front = f"사용자에게 '{window.app}' 창을 앞으로 가져와 달라고 한다"
        if not window.visible:
            raise ScreenRefused(f"'{window.app}' 창이 지금 화면에 없다. {front}")
        boxes = await asyncio.to_thread(self._reader.read, await self._cua.capture(window))
        spots = find_text(boxes, texts)
        if not spots:
            raise ScreenRefused(f"'{window.app}' 창에 그 글자가 보이지 않는다")
        if not 1 <= nth <= len(spots):
            raise ScreenRefused(f"그 글자는 {len(spots)}곳에만 있다")
        # 읽는 사이 창이 옮겨지거나 가려졌을 수 있다
        windows = await self._cua.windows()
        now = next((w for w in windows if w.window_id == window.window_id and w.visible), None)
        if now is None:
            raise ScreenRefused(f"읽는 사이 '{window.app}' 창이 사라졌다")
        spot = spots[nth - 1]
        x, y = to_screen(now, spot)
        if is_covered(windows, now, x, y):
            raise ScreenRefused(f"그 자리를 다른 창이 가린다. {front}")
        label = clean_label(spot.text)
        if self._label != label:
            await self.clear()
        await self._cua.show_pointer(label, x, y)
        self._label = label
        return Pointed(window.app, spot.text, spot.exact, nth, len(spots))

    async def clear(self) -> bool:
        """포인터를 지운다. 없으면 아무것도 하지 않는다."""
        if self._label is None:
            return False
        label, self._label = self._label, None
        await self._cua.hide_pointer(label)
        return True
