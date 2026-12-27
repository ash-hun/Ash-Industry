"""[voice] 곁에서 들은 말을 잠깐 메모리에 모아 판단에 넘기고, 하려던 말을 남기거나 허락되면 말한다."""

import asyncio
from typing import Any
from collections import deque
from datetime import datetime
from collections.abc import Awaitable, Callable, Coroutine

from ash_industry.voice.overhear_store import OverhearStore, Suggestion
from ash_industry.voice.overhear_judge import Fact, OverhearJudge
from ash_industry.voice.overhear_gate import speak_gate
from ash_industry.common.logger import get_logger

logger = get_logger(__name__)

# 판단에 쓰는 최근 대화. 지나면 버린다
TALK_KEEP_MS = 3 * 60_000
TALK_KEEP_LINES = 12
# 판단은 들은 즉시 시작하고, 말소리가 이만큼 끊겨야 남기거나 말한다. 말끝 0.64초와 받아 적는 약 1초는 이미 지났다
QUIET_MS = 800
# 소리(음악, 소음)가 끝나지 않으면 이만큼만 기다리고 카드에만 남긴다
QUIET_WAIT_MS = 9000
# 기다리는 사이 더 들은 말이 있으면 그것까지 넣어 다시 판단한다. 이만큼 되풀이되면 카드에만 남긴다
RETHINK_MAX = 3
# 말소리가 시작될 때 모델을 올려 둔다. 내려가 있으면 첫 판단이 약 2.5초 늦는다
WARM_EVERY_MS = 10 * 60_000
# 말한 뒤 이 안에 조용히 하라고 하면 틀린 때에 말한 것으로 본다
SCOLD_MS = 20_000
# 같은 약속이나 일정으로 하루에 한 번만 말하려 한다
REPEAT_AFTER_MS = 24 * 60 * 60_000
# 듣던 화면의 소리가 이만큼 끊기면(마이크 끔, 창 닫힘) 다른 화면이 이어 듣는다
OWNER_IDLE_MS = 10_000

# 연결 하나의 입. 그 화면에서 소리 내어 말하게 하고, 답하는 중이거나 Focus 중이라 못 하면 False
Say = Callable[[str], Awaitable[bool]]


class OverhearService:
    """들은 말은 저장하지도 로그에 남기지도 않는다. 화면이 여럿이어도 한 곳의 마이크만 듣는다."""

    def __init__(
        self,
        judge: OverhearJudge,
        store: OverhearStore,
        facts: Callable[[], Awaitable[list[Fact]]],
        publish: Callable[[Suggestion], Awaitable[None]],
        now_ms: Callable[[], int],
        new_id: Callable[[], str],
        warm: Callable[[], Coroutine[Any, Any, None]],
        muted: Callable[[str], Awaitable[bool]],
        may_speak: Callable[[], bool] = lambda: False,
        quiet_ms: int = QUIET_MS,
    ) -> None:
        self._judge = judge
        self._store = store
        self._facts = facts
        self._publish = publish
        self._now_ms = now_ms
        self._new_id = new_id
        # 설정, 조용히 상태, 조용한 시간. 표시 비율과 하루 횟수는 speak_gate 가 본다
        self._may_speak = may_speak
        self._quiet_ms = quiet_ms
        self._warm = warm
        # 승인된 규칙(overhear_rules.py)에 걸리는 사실인가
        self._muted = muted
        self._sound_ms = 0
        self._warmed_ms: int | None = None
        self._warming: asyncio.Task[None] | None = None
        self._rethinks = 0
        self._talk: deque[tuple[int, str]] = deque(maxlen=TALK_KEEP_LINES)
        self._fresh = False
        self._owner: Say | None = None
        self._owner_seen_ms = 0
        self._task: asyncio.Task[None] | None = None

    def listens(self, owner: Say, on: bool) -> bool:
        """owner(연결 하나)가 지금 들어도 되는가. 소리가 올 때마다 묻는다. 먼저 듣던 연결이 있으면 False."""
        if not on:
            self.release(owner)
            return False
        now = self._now_ms()
        if self._owner is not owner:
            if self._owner is not None and now - self._owner_seen_ms < OWNER_IDLE_MS:
                return False
            self.forget()
            self._owner = owner
        self._owner_seen_ms = now
        return True

    def release(self, owner: Say) -> None:
        if self._owner is owner:
            self._owner = None
            self.forget()

    def forget(self) -> None:
        """들은 말을 버리고 하던 판단을 멈춘다. 이름을 부르면 대답이 늦지 않게 이것부터 한다."""
        self._talk.clear()
        self._fresh = False
        self._rethinks = 0
        if self._task is not None:
            self._task.cancel()
            self._task = None

    def sound(self) -> None:
        """말소리가 이어지는 중이다."""
        self._sound_ms = self._now_ms()
        if self._warmed_ms is None or self._sound_ms - self._warmed_ms >= WARM_EVERY_MS:
            self._warmed_ms = self._sound_ms
            self._warming = asyncio.create_task(self._warm())

    def scolded(self) -> bool:
        """조용히 하라고 했다. 방금 말한 것이 있으면 틀림으로 적는다. 이미 누른 표시는 바꾸지 않는다."""
        last = next((item for item in self._store.recent() if item.spoken), None)
        if last is None or last.mark is not None or self._now_ms() - last.at_ms > SCOLD_MS:
            return False
        return self._store.mark(last.id, "wrong")

    def hear(self, text: str) -> None:
        self._talk.append((self._now_ms(), text))
        self._fresh = True
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run())

    async def _run(self) -> None:
        while self._fresh:
            self._fresh = False
            try:
                await self._consider()
            except Exception as exc:
                logger.warning(f"[Voice] 곁에서 듣기 판단 실패: {type(exc).__name__}")

    async def _gap(self) -> bool:
        """말소리가 끊길 때까지 기다린다. 더 들은 말이 생기거나 소리가 끝나지 않으면 False."""
        started = self._now_ms()
        while not self._fresh and self._now_ms() - started < QUIET_WAIT_MS:
            left = self._sound_ms + self._quiet_ms - self._now_ms()
            if left <= 0:
                return True
            await asyncio.sleep(left / 1000)
        return False

    async def _consider(self) -> None:
        now = self._now_ms()
        talk = "\n".join(text for at, text in self._talk if now - at <= TALK_KEEP_MS)
        said = self._store.said_since(now - REPEAT_AFTER_MS)
        facts = [fact for fact in await self._facts() if fact.key not in said]
        if not talk or not facts:
            return
        remark = await self._judge.decide(facts, talk)
        logger.info(f"[Voice] overhear facts={len(facts)} lines={len(self._talk)} speak={remark is not None}")
        if remark is None or await self._muted(remark.fact.text):
            self._rethinks = 0
            return
        gap = await self._gap()
        if self._fresh and self._rethinks < RETHINK_MAX:
            self._rethinks += 1
            return
        self._rethinks = 0
        say = self._owner
        item = Suggestion(
            id=self._new_id(), at_ms=self._now_ms(), key=remark.fact.key, fact=remark.fact.text, line=remark.line,
            spoken=gap and say is not None and self._allowed(),
        )
        # 이 대화로 할 말은 했다. 남겨 두면 다음 대화의 판단에 끝난 이야기가 섞인다
        if not self._fresh:
            self._talk.clear()
        self._store.add(item)
        if say is not None and item.spoken and not await say(item.line):
            self._store.unspoken(item.id)
        await self._publish(item)

    def _allowed(self) -> bool:
        now = datetime.fromtimestamp(self._now_ms() / 1000).astimezone()
        return self._may_speak() and speak_gate(self._store.recent(), now).opens
