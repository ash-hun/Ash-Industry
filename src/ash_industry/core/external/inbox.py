"""[core] 폴러가 넣고 성찰하는 세션이 한 번에 비우는 앱 레벨 외부 이벤트 큐."""

from collections import deque

from ash_industry.core.external.external_types import ExternalEvent
from ash_industry.core.external.dedup import SeenStore
from ash_industry.common.logger import get_logger

logger = get_logger(__name__)


class ExternalEventInbox:
    """앱 레벨 단일 큐. 폴러가 넣고, 성찰하는 세션이 한 번에 비운다.

    ExternalTrigger는 "깨우기"만, payload는 이 inbox가 나른다.
    트리거 시그니처와 AnyTrigger race 의미론을 건드리지 않기 위한 분리다.
    drain()이 drain-once이므로 이벤트 1건은 정확히 한 세션에서만 발화된다.
    """

    def __init__(self, maxlen: int = 200, seen: SeenStore | None = None) -> None:
        self._events: deque[ExternalEvent] = deque(maxlen=maxlen)
        self._maxlen = maxlen
        self._dropped = 0
        # 전한 이벤트를 본 것으로 적는 저장소. 꺼낸 세션이 settle 로 적어야 다음 조회에서 빠진다
        self._seen = seen
        # 꺼냈지만 아직 settle 도 put_back 도 되지 않은 키. 그 사이 다시 조회돼 들어오면 두 번 말하게 된다
        self._pending: set[str] = set()

    def put(self, events: list[ExternalEvent]) -> int:
        """이벤트를 적재하고 상한 초과로 버려진 건수를 반환(조용한 절단 금지). 이미 들어 있거나 꺼내진 키는 건너뛴다."""
        queued = {e.key for e in self._events} | self._pending
        fresh: list[ExternalEvent] = []
        for event in events:
            if event.key not in queued:
                queued.add(event.key)
                fresh.append(event)
        overflow = max(0, len(self._events) + len(fresh) - self._maxlen)
        self._events.extend(fresh)
        if overflow:
            self._dropped += overflow
            logger.info(
                f"[ExternalEventInbox] maxlen={self._maxlen} 초과 — 오래된 이벤트 "
                f"{overflow}건 드롭 (누적 {self._dropped}건)"
            )
        return overflow

    def put_back(self, events: list[ExternalEvent]) -> int:
        """꺼냈지만 전하지 못한 이벤트를 꺼낸 순서대로 앞에 되돌리고 상한 초과로 버린 건수를 반환.

        되돌린 쪽이 더 오래된 이벤트라 넘치면 그쪽부터 버린다(put 과 같은 규칙).
        """
        # ponytail: 되돌린 이벤트는 전할 때까지 성찰마다 다시 오른다, 오래 남는 이벤트가 보이면 되돌린 횟수에 상한
        self._pending.difference_update(e.key for e in events)
        merged = [*events, *self._events]
        overflow = max(0, len(merged) - self._maxlen)
        self._events = deque(merged[overflow:], maxlen=self._maxlen)
        if overflow:
            self._dropped += overflow
            logger.info(
                f"[ExternalEventInbox] maxlen={self._maxlen} 초과, 되돌린 이벤트 {overflow}건 드롭"
                f" (누적 {self._dropped}건)"
            )
        return overflow

    def has(self, key: str) -> bool:
        """들어 있거나 꺼내져 settle 을 기다리는 키인가. 폴러가 같은 이벤트를 다시 넣지 않게 본다."""
        return key in self._pending or any(e.key == key for e in self._events)

    def drain(self, limit: int | None = None) -> list[ExternalEvent]:
        """적재된 이벤트를 꺼내 비운다. 두 번째 호출은 빈 목록(발화 1회 보장). 꺼낸 키는 settle 과 put_back 이 푼다."""
        if limit is None or limit >= len(self._events):
            drained = list(self._events)
            self._events.clear()
        else:
            drained = [self._events.popleft() for _ in range(max(0, limit))]
        self._pending.update(e.key for e in drained)
        return drained

    async def settle(self, events: list[ExternalEvent]) -> None:
        """꺼낸 이벤트를 전했다. 본 것으로 적어 다음 조회에서 빠진다. 같은 이벤트를 두 번 적어도 하나다."""
        self._pending.difference_update(e.key for e in events)
        if self._seen is not None:
            await self._seen.mark(events)

    @property
    def dropped(self) -> int:
        return self._dropped

    def __len__(self) -> int:
        return len(self._events)
