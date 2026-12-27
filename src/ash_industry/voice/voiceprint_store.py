"""[voice] 등록한 목소리의 특징 숫자를 본인만 읽는 파일 하나에 둔다."""

import os
import json
from pathlib import Path

from ash_industry.common.logger import get_logger

logger = get_logger(__name__)


class VoiceprintStore:
    """만든 모델 이름을 함께 적는다. 모델이 바뀌면 숫자끼리 비교할 수 없어 등록이 없는 것으로 본다."""

    def __init__(self, path: str, model: str) -> None:
        self._path = Path(path).expanduser()
        self._model = model

    def load(self) -> list[float] | None:
        try:
            saved = json.loads(self._path.read_text(encoding="utf-8"))
            if saved["model"] != self._model:
                logger.warning("[Voice] 목소리 등록이 다른 모델로 만들어졌다. 다시 등록해야 한다")
                return None
            return [float(x) for x in saved["vector"]] or None
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError) as exc:
            logger.warning(f"[Voice] 목소리 등록을 읽지 못했다: {type(exc).__name__}")
            return None

    def save(self, vector: list[float]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_suffix(".tmp")
        temp.unlink(missing_ok=True)
        # 처음부터 본인만 읽게 만든다. 만든 뒤 권한을 바꾸면 그사이 열린다
        with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
            json.dump({"model": self._model, "vector": vector}, file)
        temp.replace(self._path)

    def remove(self) -> None:
        self._path.unlink(missing_ok=True)
