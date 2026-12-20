"""조작 중인 창의 그림: 키를 붙여 워커에 묻고, 설정이 없거나 실패하면 그림 없이 상태만 준다."""

import httpx
from fastapi import FastAPI
from unittest.mock import MagicMock
from fastapi.testclient import TestClient

from ash_industry.ui.web.router.desktop_router import build_desktop_router
from ash_industry.app.desktop_live import DesktopLive
from ash_industry.ash_config import MCPServerConfig

SERVER = MCPServerConfig(
    name="desktop", transport="streamable-http", url="http://host.docker.internal:8772/mcp", auth_token="k",
)


def _live(handler):
    return DesktopLive([SERVER], httpx.MockTransport(handler))


async def test_frame_asks_the_worker_with_the_key():
    seen = []

    def handler(request):
        seen.append((str(request.url), request.headers["authorization"]))
        return httpx.Response(200, json={"state": "live", "app": "메모", "image": "QQ=="})

    live = _live(handler)
    assert await live.frame() == {"state": "live", "app": "메모", "image": "QQ=="}
    assert await live.frame() == {"state": "live", "app": "메모", "image": "QQ=="}
    assert seen == [("http://host.docker.internal:8772/live", "Bearer k")] * 2
    await live.close()
    await live.close()


async def test_frame_is_only_a_state_when_there_is_no_worker_or_it_fails():
    def broken(request):
        raise httpx.ConnectError("x")

    assert (await DesktopLive([]).frame())["state"] == "off"
    assert await _live(broken).frame() == {"state": "error", "app": "", "image": ""}
    for reply in (httpx.Response(401), httpx.Response(200, text="x"), httpx.Response(200, json=[])):
        assert (await _live(lambda _, r=reply: r).frame())["state"] == "error"


def test_route_returns_the_frame_and_forbids_caching():
    app = FastAPI()
    live = _live(lambda _: httpx.Response(200, json={"state": "hidden", "app": "메모"}))
    app.include_router(build_desktop_router(MagicMock(), live))
    reply = TestClient(app).get("/api/desktop/live")
    assert reply.json() == {"state": "hidden", "app": "메모", "image": ""}
    assert reply.headers["cache-control"] == "no-store"
