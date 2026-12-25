"""[desktop_worker] 화면 조작 게이트웨이(Mac 앱)에 유닉스 소켓으로 요청 한 줄을 보내고 답을 받는다."""

import json
import asyncio
from typing import Any
from pathlib import Path

# 게이트웨이는 승인을 25초까지 기다리고, 백엔드는 도구 호출을 30초에 끊는다
REPLY_TIMEOUT_SEC = 28.0
# 창 그림 한 장(JPEG 을 base64 로)까지 한 줄로 온다
MAX_REPLY_BYTES = 4 * 1024 * 1024
NOT_RUNNING = "화면 조작 게이트웨이가 떠 있지 않다. 사용자에게 Ash Desktop Gateway 를 켜 달라고 한다"

NO_ANSWER = "게이트웨이가 제때 답하지 않는다. 실행됐는지 알 수 없으니 화면을 다시 확인한다"


class ScreenRefused(Exception):
    """읽거나 가리키거나 조작할 수 없다. 글은 그대로 모델에 간다."""


class GatewayClient:
    """허용 여부는 전부 게이트웨이가 정한다. 여기서는 옮기기만 한다."""

    def __init__(self, socket: Path) -> None:
        self._socket = socket

    async def ask(self, op: str, **args: Any) -> str:
        return str((await self._request(op, args))["text"])

    async def frame(self) -> dict[str, str]:
        """조작 중인 창의 그림 한 장. state 가 live 일 때만 image(base64 JPEG)가 있다."""
        reply = await self._request("frame", {})
        return {"state": str(reply["text"]), "app": str(reply.get("app", "")), "image": str(reply.get("image", ""))}

    async def _request(self, op: str, args: dict[str, Any]) -> dict[str, Any]:
        try:
            async with asyncio.timeout(REPLY_TIMEOUT_SEC):
                line = await self._exchange(json.dumps({"op": op, **args}).encode() + b"\n")
        except TimeoutError:
            raise ScreenRefused(NO_ANSWER) from None
        except (OSError, ValueError):
            raise ScreenRefused(NOT_RUNNING) from None
        try:
            reply = json.loads(line)
            text = str(reply["text"])
        except (ValueError, KeyError, TypeError):
            raise ScreenRefused("게이트웨이의 답을 읽지 못했다") from None
        if reply.get("ok") is not True:
            raise ScreenRefused(text)
        return dict(reply)

    async def _exchange(self, request: bytes) -> bytes:
        reader, writer = await asyncio.open_unix_connection(str(self._socket), limit=MAX_REPLY_BYTES)
        try:
            writer.write(request)
            await writer.drain()
            return await reader.readline()
        finally:
            writer.close()
