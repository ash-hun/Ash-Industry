"""desktop_operator 기능: 어느 세션에서 시작됐든 앱 조작이 시작되면 열린 HUD 가 모두 알고, 다른 도구는 알리지 않는다."""

import pytest

pytest.importorskip("fastapi")

from ash_industry.core.policy.mcp_policy_store import McpPolicyStore  # noqa: E402
from tests.fixtures.web_hud_helpers import web_assembly, web_client  # noqa: E402
from ash_industry.core.tools.mcp_loader import MCPToolWrapper  # noqa: E402
from ash_industry.core.policy.mcp_audit import McpAudit  # noqa: E402
from ash_industry.core.policy.mcp_gate import McpGate  # noqa: E402
from ash_industry.ash_config import MCPServerConfig  # noqa: E402
from ash_industry.core.tools import mcp_loader  # noqa: E402


def test_every_open_hud_hears_that_an_app_task_started(monkeypatch, tmp_path):
    async def answer(*_):
        return mcp_loader.McpToolResult(text="시작했다")

    monkeypatch.setattr(mcp_loader, "call_mcp_tool_result", answer)
    assembly = web_assembly(monkeypatch, tmp_path)
    gate = McpGate(McpPolicyStore(str(tmp_path / "policy.yaml")), McpAudit(None))
    assembly.ctx.mcp_gate = gate
    server = MCPServerConfig(name="desktop", transport="streamable-http", url="http://desktop.test/mcp")
    tools = {}
    for name in ("point_at_text", "start_app_task"):
        gate.register(name, "desktop")
        tools[name] = MCPToolWrapper(server, name, "", {}, gate=gate)

    with web_client(assembly) as client:
        connect = client.websocket_connect
        with connect("/ws?session_id=one") as one, connect("/ws?session_id=two") as two:
            one.receive_json()
            two.receive_json()
            client.portal.call(tools["point_at_text"].execute, "a", {})
            done = client.portal.call(tools["start_app_task"].execute, "b", {})
            heard = [ws.receive_json()["type"] for ws in (one, two)]

    assert not done.is_error
    assert heard == ["desktop_task", "desktop_task"]
