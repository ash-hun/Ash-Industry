"""[test] 접근 키, 도구 목록과 주석, 거절 글이 모델에 가는지, 화면 내용이 빠지는지."""

import pytest
from starlette.testclient import TestClient
from test_screen_service import FakeCua, FakeReader
from mcp.server.mcpserver.exceptions import ToolError
from desktop_worker.gateway_client import GatewayClient
from desktop_worker.screen_service import ScreenService
from desktop_worker.desktop_server import build_app, build_server

INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
    "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
HEADERS = {"Accept": "application/json, text/event-stream", "Host": "host.docker.internal:8772"}


@pytest.fixture
def service():
    return ScreenService(FakeCua(), FakeReader(), [], [])


@pytest.fixture
def gateway(tmp_path):
    return GatewayClient(tmp_path / "none.sock")


def test_requests_need_the_access_key(service, gateway):
    with TestClient(build_app(service, gateway, "secret")) as client:
        assert client.post("/mcp", json=INIT, headers=HEADERS).status_code == 401
        assert client.post("/mcp", json=INIT, headers={**HEADERS, "Authorization": "Bearer no"}).status_code == 401
        assert client.post("/mcp", json=INIT, headers={**HEADERS, "Authorization": "Bearer secret"}).status_code == 200


def test_live_needs_the_key_and_tells_why_there_is_no_picture(service, gateway):
    with TestClient(build_app(service, gateway, "secret")) as client:
        assert client.get("/live", headers=HEADERS).status_code == 401
        reply = client.get("/live", headers={**HEADERS, "Authorization": "Bearer secret"}).json()
    assert reply["state"] == "error" and not reply["image"] and "떠 있지 않다" in reply["reason"]


async def test_tool_names_and_none_marked_read_only(service, gateway):
    tools = await build_server(service, gateway).list_tools()
    assert {t.name for t in tools} == {
        "point_at_text", "clear_pointer", "list_allowed_apps", "request_app", "start_app_task", "find_in_app",
        "read_app", "run_in_app", "finish_app_task",
    }
    assert all(t.annotations.read_only_hint is False for t in tools)


async def test_reply_is_text_only_and_never_carries_the_screen(service, gateway):
    server = build_server(service, gateway)
    result = await server.call_tool("point_at_text", {"texts": ["켬"], "app": "시스템"})
    blocks = getattr(result, "content", result)
    assert [b.type for b in blocks] == ["text"]
    assert "2곳" in blocks[0].text and "비밀" not in blocks[0].text
    with pytest.raises(ToolError, match="보이지 않는다") as refused:
        await server.call_tool("point_at_text", {"texts": ["로그아웃"]})
    assert "비밀" not in str(refused.value)


async def test_rejects_empty_texts(service, gateway):
    with pytest.raises(ToolError):
        await build_server(service, gateway).call_tool("point_at_text", {"texts": []})
