"""[service] 조작 중인 Mac 창의 그림 한 장을 desktop 워커에서 받아 HUD 에 넘긴다. 저장하지 않고 모델에 보내지 않는다."""

import httpx
from typing import Any

from ash_industry.ash_config import MCPServerConfig
from ash_industry.common.logger import get_logger

logger = get_logger(__name__)

DESKTOP_SERVER = "desktop"
# 이 도구가 시작되면 화면이 그림을 받기 시작한다
OPERATOR_TOOLS = frozenset({"start_app_task", "run_in_app"})
TIMEOUT_SEC = 5.0
# 호스트로 맺는 연결이 가끔 멈춘다(mcp_loader 와 같은 까닭). 짧게 끊고 다시 맺는다
CONNECT_TIMEOUT_SEC = 1.5
CONNECT_RETRIES = 1


def blank(state: str) -> dict[str, str]:
    return {"state": state, "app": "", "image": ""}


class DesktopLive:
    """화면에 보일지는 게이트웨이가 정한다. 여기서는 옮기기만 한다."""

    def __init__(
        self, servers: list[MCPServerConfig], transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._server = next((s for s in servers if s.name == DESKTOP_SERVER and s.url), None)
        self._transport = transport
        self._client: httpx.AsyncClient | None = None

    async def frame(self) -> dict[str, str]:
        if self._server is None or not self._server.url:
            return blank("off")
        try:
            # 1초에 여러 번 받으므로 연결을 이어 쓴다
            reply = await self._http(self._server).get(httpx.URL(self._server.url).copy_with(path="/live"))
            reply.raise_for_status()
            body: dict[str, Any] = reply.json()
            return {"state": str(body["state"]), "app": str(body.get("app", "")), "image": str(body.get("image", ""))}
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as exc:
            logger.debug(f"[desktop_live] no frame: {type(exc).__name__}")
            return blank("error")

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def _http(self, server: MCPServerConfig) -> httpx.AsyncClient:
        if self._client is None:
            headers = dict(server.headers)
            if server.auth_token is not None:
                headers.setdefault("Authorization", f"Bearer {server.auth_token.get_secret_value()}")
            self._client = httpx.AsyncClient(
                headers=headers, timeout=httpx.Timeout(TIMEOUT_SEC, connect=CONNECT_TIMEOUT_SEC),
                transport=self._transport or httpx.AsyncHTTPTransport(retries=CONNECT_RETRIES),
            )
        return self._client
