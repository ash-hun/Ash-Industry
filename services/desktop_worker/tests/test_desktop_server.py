"""[test] 접근 키, 도구 목록과 주석, 안내 요청이 게이트웨이로 가는지, 거절 글이 모델에 가는지."""

import pytest
from pathlib import Path
from starlette.testclient import TestClient
from desktop_worker.worker_config import WorkerConfig
from mcp.server.mcpserver.exceptions import ToolError
from desktop_worker.desktop_server import build_app, build_server
from desktop_worker.gateway_client import GatewayClient, ScreenRefused

INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
    "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
HEADERS = {"Accept": "application/json, text/event-stream", "Host": "host.docker.internal:8772"}


class FakeGateway(GatewayClient):
    def __init__(self):
        super().__init__(Path("none.sock"))
        self.asked = []
        self.refusal = None

    async def ask(self, op, **args):
        self.asked.append((op, args))
        if self.refusal:
            raise ScreenRefused(self.refusal)
        return "됐다"


@pytest.fixture
def app(tmp_path):
    config = WorkerConfig(access_key="secret", home=tmp_path, gateway_socket=tmp_path / "none.sock")
    return build_app(GatewayClient(config.gateway_socket), config)


def test_requests_need_the_access_key(app):
    with TestClient(app) as client:
        assert client.post("/mcp", json=INIT, headers=HEADERS).status_code == 401
        assert client.post("/mcp", json=INIT, headers={**HEADERS, "Authorization": "Bearer no"}).status_code == 401
        assert client.post("/mcp", json=INIT, headers={**HEADERS, "Authorization": "Bearer secret"}).status_code == 200


def test_live_needs_the_key_and_tells_why_there_is_no_picture(app):
    with TestClient(app) as client:
        assert client.get("/live", headers=HEADERS).status_code == 401
        reply = client.get("/live", headers={**HEADERS, "Authorization": "Bearer secret"}).json()
    assert reply["state"] == "error" and not reply["image"] and "떠 있지 않다" in reply["reason"]


async def test_tool_names_and_none_marked_read_only():
    tools = await build_server(FakeGateway()).list_tools()
    assert {t.name for t in tools} == {
        "point_at_text", "clear_pointer", "list_allowed_apps", "request_app", "start_app_task", "find_in_app",
        "read_app", "run_in_app", "finish_app_task",
    }
    assert all(t.annotations.read_only_hint is False for t in tools)


async def test_pointing_is_left_to_the_gateway_with_the_users_excluded_apps():
    gateway = FakeGateway()
    server = build_server(gateway, ("카카오톡",), ("Arc",))
    result = await server.call_tool("point_at_text", {"texts": ["켬"], "app": "시스템", "nth": 2})
    assert [(b.type, b.text) for b in getattr(result, "content", result)] == [("text", "됐다")]
    await server.call_tool("clear_pointer", {})
    assert gateway.asked == [
        ("point", {"texts": ["켬"], "app": "시스템", "nth": 2, "exclude": ["카카오톡"], "skip": ["Arc"]}),
        ("clear_pointer", {}),
    ]


async def test_refusal_reaches_the_model_and_empty_texts_are_rejected():
    gateway = FakeGateway()
    gateway.refusal = "그 글자가 보이지 않는다"
    server = build_server(gateway)
    with pytest.raises(ToolError, match="보이지 않는다"):
        await server.call_tool("point_at_text", {"texts": ["로그아웃"]})
    with pytest.raises(ToolError):
        await server.call_tool("point_at_text", {"texts": []})
    assert len(gateway.asked) == 1
