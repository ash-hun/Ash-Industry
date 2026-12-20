"""[desktop_worker] 글자를 찾아 가리키는 도구와 앱을 조작하는 도구를 접근 키를 요구하는 MCP 서버로 연다."""

import hmac
import asyncio
import logging
import uvicorn
from pydantic import Field
from typing import Annotated, Any
from collections.abc import Iterator
from contextlib import contextmanager
from mcp.types import ToolAnnotations
from starlette.requests import Request
from mcp.server.mcpserver import MCPServer
from starlette.responses import JSONResponse
from desktop_worker.cua_client import CuaClient
from desktop_worker.text_reader import TextReader
from desktop_worker.screen_rules import ScreenRefused
from mcp.server.mcpserver.exceptions import ToolError
from desktop_worker.gateway_client import GatewayClient
from desktop_worker.operator_tools import add_operator_tools
from desktop_worker.screen_service import Pointed, ScreenService
from desktop_worker.worker_config import WorkerConfig, load_config
from mcp.server.transport_security import TransportSecuritySettings

logger = logging.getLogger(__name__)

# 화면을 바꾸지는 않지만 읽기로 표시하지 않는다. 백엔드는 읽기 도구를 묻지 않고 허용하고,
# 사람이 없는 알림 실행(브리핑, 체크인)에도 내준다. 화면은 그렇게 읽히면 안 된다
POINT = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
# 백엔드 컨테이너는 host.docker.internal 로 온다. SDK 의 DNS 리바인딩 보호가 그 Host 를 막아 허용한다
ALLOWED_HOSTS = ["127.0.0.1:*", "localhost:*", "host.docker.internal:*"]

Texts = Annotated[list[Annotated[str, Field(min_length=1, max_length=80)]], Field(min_length=1, max_length=8)]


class AccessKeyGate:
    """모든 HTTP 요청에 Authorization: Bearer <키> 를 요구하는 ASGI 겉싸개."""

    def __init__(self, app: Any, access_key: str) -> None:
        self._app = app
        self._expected = f"Bearer {access_key}".encode()

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] == "http":
            given = dict(scope["headers"]).get(b"authorization", b"")
            if not hmac.compare_digest(given, self._expected):
                headers = [(b"content-type", b"text/plain")]
                await send({"type": "http.response.start", "status": 401, "headers": headers})
                await send({"type": "http.response.body", "body": b"unauthorized"})
                return
        await self._app(scope, receive, send)


def _report(done: Pointed) -> str:
    lines = [f"'{done.app}' 창에서 '{done.text}' 자리에 포인터를 띄웠다."]
    if not done.exact:
        lines.append("글자가 똑같지는 않고 비슷하다.")
    if done.total > 1:
        lines.append(f"같은 글이 {done.total}곳에 있고 위에서 {done.nth}번째를 가리켰다.")
    return " ".join(lines)


@contextmanager
def _told_to_model() -> Iterator[None]:
    """거절 사유를 모델에 보인다. SDK 는 ToolError 가 아닌 예외의 글을 숨긴다."""
    try:
        yield
    except ScreenRefused as exc:
        raise ToolError(str(exc)) from exc


def build_server(service: ScreenService, gateway: GatewayClient) -> MCPServer:
    server = MCPServer("desktop", instructions=(
        "사용자의 Mac 창에서 글자를 찾아 가리키고, 사용자가 허용하고 승인한 앱을 조작한다."
    ))

    @server.tool(
        name="point_at_text", annotations=POINT, structured_output=False,
        description=(
            "사용자의 Mac 창에서 글자를 찾아 그 자리에 안내용 포인터를 띄운다."
            " 사용자가 어디를 눌러야 하는지, 어디에 있는지 물을 때만 쓴다."
            " 화면은 사용자의 Mac 안에서만 읽고, 너에게는 찾았는지만 알려 준다. 화면 내용은 볼 수 없다."
            " texts 에 메뉴나 버튼에 적혀 있을 짧은 글을 맞을 것 같은 순서로 준다(예: 다크 모드, 다크, Dark)."
            " app 에 앱 이름(예: 시스템 설정)을 주고, 비우면 맨 앞 창이다."
            " 사용자가 브라우저로 HUD 를 보고 있으면 맨 앞 창이 HUD 일 수 있으니 앱 이름을 준다."
            " 같은 글이 여러 곳이면 nth 로 위에서 몇 번째인지 고른다."
            " 스위치 옆의 이름처럼 글자 자리를 가리키며, 글자 없는 아이콘은 찾지 못한다."
            " 못 찾으면 본 것처럼 말하지 말고, 화면에서 확인하지 못했다고 하고 아는 경로를 안내한다."
            " 사용자의 마우스는 움직이지 않고 누르지도 않는다. 포인터는 15초쯤 뒤 사라진다."
        ),
    )
    async def point_at_text(texts: Texts, app: str = "", nth: int = 1) -> str:
        with _told_to_model():
            return _report(await service.point(texts, app, nth))

    @server.tool(
        name="clear_pointer", annotations=POINT, structured_output=False, description="안내용 포인터를 지운다.",
    )
    async def clear_pointer() -> str:
        with _told_to_model():
            return "지웠다" if await service.clear() else "띄운 포인터가 없다"

    add_operator_tools(server, gateway)

    # HUD 가 볼 그림이다. MCP 도구로 내면 화면이 모델에 가므로 도구로 만들지 않는다
    @server.custom_route("/live", methods=["GET"])
    async def live(_: Request) -> JSONResponse:
        try:
            return JSONResponse(await gateway.frame())
        except ScreenRefused as exc:
            return JSONResponse({"state": "error", "app": "", "image": "", "reason": str(exc)})

    return server


def build_app(service: ScreenService, gateway: GatewayClient, access_key: str) -> AccessKeyGate:
    security = TransportSecuritySettings(allowed_hosts=ALLOWED_HOSTS, allowed_origins=[])
    return AccessKeyGate(build_server(service, gateway).streamable_http_app(transport_security=security), access_key)


def _log_warm_up(task: asyncio.Task[None]) -> None:
    # 실패해도 서버는 띄운다. 같은 까닭으로 실패하면 도구를 부를 때 모델에 사유가 간다
    if not task.cancelled() and task.exception() is not None:
        logger.warning("text recognition warm-up failed: %s", task.exception())


async def serve(config: WorkerConfig) -> None:
    cua = CuaClient(config.cua_path, config.socket)
    reader = TextReader()
    service = ScreenService(cua, reader, config.excluded_apps, config.skip_apps)
    app = build_app(service, GatewayClient(config.gateway_socket), config.access_key)
    warming = asyncio.create_task(asyncio.to_thread(reader.warm_up))
    warming.add_done_callback(_log_warm_up)
    try:
        await uvicorn.Server(uvicorn.Config(app, host=config.host, port=config.port, log_level="warning")).serve()
    finally:
        await cua.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    asyncio.run(serve(load_config()))


if __name__ == "__main__":
    main()
