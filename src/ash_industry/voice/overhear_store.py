"""[voice] 곁에서 듣다가 하려던 말과 사용자가 누른 맞음, 틀림을 본인만 읽는 파일 하나에 둔다."""

import os
import json
from pathlib import Path
from collections.abc import Sequence
from typing import Any, Literal, TypeVar
from pydantic import BaseModel, ValidationError

from ash_industry.common.logger import get_logger

KEEP = 300

Mark = Literal["right", "wrong"]
Item = TypeVar("Item", bound=BaseModel)

logger = get_logger(__name__)


class Suggestion(BaseModel):
    """들은 대화는 담지 않는다. fact 는 근거가 된 약속이나 일정이다."""

    id: str
    at_ms: int
    key: str
    fact: str
    line: str
    mark: Mark | None = None
    # 소리 내어 말했는가. 말하기 전에 적어, 말하다 재시작해도 하루 횟수에 든다
    spoken: bool = False


def read_items(path: Path, kind: type[Item]) -> list[Item]:
    try:
        saved: list[Any] = json.loads(path.read_text(encoding="utf-8"))
        return [kind.model_validate(item) for item in saved]
    except FileNotFoundError:
        return []
    except (OSError, ValueError, TypeError, ValidationError) as exc:
        logger.warning(f"[Voice] {path.name} 을 읽지 못해 새로 시작한다: {type(exc).__name__}")
        return []


def write_items(path: Path, items: Sequence[BaseModel]) -> None:
    """본인만 읽는 권한으로 통째로 바꾼다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.unlink(missing_ok=True)
    with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
        json.dump([item.model_dump() for item in items], file, ensure_ascii=False)
    temp.replace(path)


class OverhearStore:
    def __init__(self, path: str) -> None:
        self._path = Path(path).expanduser()
        self._items = read_items(self._path, Suggestion)

    def recent(self, limit: int = KEEP) -> list[Suggestion]:
        """새것부터."""
        return self._items[::-1][:limit]

    def counts(self) -> dict[str, int]:
        return {mark: sum(item.mark == mark for item in self._items) for mark in ("right", "wrong")}

    def said_since(self, at_ms: int) -> set[str]:
        """at_ms 뒤로 이미 하려던 말의 근거 이름들."""
        return {item.key for item in self._items if item.at_ms >= at_ms}

    def add(self, item: Suggestion) -> None:
        self._items = [*self._items, item][-KEEP:]
        write_items(self._path, self._items)

    def mark(self, item_id: str, mark: Mark | None) -> bool:
        """표시를 바꾼다. None 이면 지운다. 같은 값을 다시 눌러도 같다. 모르는 id 면 False."""
        for item in self._items:
            if item.id == item_id:
                item.mark = mark
                write_items(self._path, self._items)
                return True
        return False

    def unspoken(self, item_id: str) -> None:
        """말하려 했으나 화면이 받지 못했다. 하루 횟수에서 뺀다."""
        for item in self._items:
            if item.id == item_id:
                item.spoken = False
                write_items(self._path, self._items)
