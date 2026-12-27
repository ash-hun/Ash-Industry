"""[model_layer] Ollama 의 작은 글 모델에 짧은 답(예, 아니오나 한 문장)을 받는다. 실패는 None 으로 알린다."""

import json
import httpx
from typing import Any

from ash_industry.common.logger import get_logger

CHAT_PATH = "/api/chat"
# 말을 받아 적은 뒤 기다리는 시간이다. 넘기면 모름으로 답해 부르는 쪽이 원래대로 하게 한다
ANSWER_TIMEOUT_SEC = 2.0
LOAD_TIMEOUT_SEC = 30.0
# 대화가 드문드문 이어져도 모델을 다시 올리지 않게. 올리는 데 약 2초 걸린다
KEEP_ALIVE = "30m"

logger = get_logger(__name__)


class LocalModel:
    """물은 내용은 로그에 남기지 않는다."""

    def __init__(self, model: str, base_url: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.model = model
        self._url = base_url.rstrip("/") + CHAT_PATH
        self._transport = transport

    async def ask(self, instructions: str, data: dict[str, str]) -> bool | None:
        """data 가 instructions 에 맞으면 True, 아니면 False. 실패하거나 다른 말을 하면 None."""
        answer = await self.write(instructions, json.dumps(data, ensure_ascii=False), 4, ANSWER_TIMEOUT_SEC)
        answer = (answer or "").strip().upper()
        if answer.startswith("YES"):
            return True
        return False if answer.startswith("NO") else None

    async def write(self, instructions: str, text: str, max_tokens: int, timeout: float) -> str | None:
        """짧은 글을 쓰게 한다. 실패하거나 timeout 초를 넘기면 None."""
        messages = [{"role": "system", "content": instructions}, {"role": "user", "content": text}]
        return await self._post(messages, timeout, max_tokens)

    async def warm(self) -> None:
        """모델을 미리 메모리에 올린다. 이미 올라와 있으면 시간만 늘린다."""
        await self._post([], LOAD_TIMEOUT_SEC)

    async def _post(self, messages: list[dict[str, str]], timeout: float, max_tokens: int = 4) -> str | None:
        body: dict[str, Any] = {
            "model": self.model, "messages": messages, "stream": False, "think": False, "keep_alive": KEEP_ALIVE,
            "options": {"temperature": 0, "num_predict": max_tokens},
        }
        try:
            async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
                response = await client.post(self._url, json=body)
                response.raise_for_status()
                content = response.json()["message"]["content"]
        except Exception as exc:
            logger.info(f"[LocalModel] {self.model} call failed: {type(exc).__name__}")
            return None
        return content if isinstance(content, str) else None
