"""[test] 게이트웨이 소켓과 주고받기: 성공, 거절, 꺼짐, 깨진 답, 도구 인자가 그대로 가는지."""

import json
import pytest
import asyncio
import tempfile
from pathlib import Path
from mcp.server.mcpserver import MCPServer
from desktop_worker.screen_rules import ScreenRefused
from mcp.server.mcpserver.exceptions import ToolError
from desktop_worker.gateway_client import GatewayClient
from desktop_worker.operator_tools import add_operator_tools


class FakeGateway:
    def __init__(self):
        self.requests = []
        self.reply = {"ok": True, "text": "됐다"}

    async def serve(self, reader, writer):
        self.requests.append(json.loads(await reader.readline()))
        writer.write((self.reply if isinstance(self.reply, bytes) else json.dumps(self.reply).encode()) + b"\n")
        await writer.drain()
        writer.close()


@pytest.fixture
async def gateway():
    # macOS 의 소켓 경로는 104자까지라 pytest 의 긴 임시 경로를 쓰지 않는다
    with tempfile.TemporaryDirectory(dir="/tmp") as folder:
        fake = FakeGateway()
        fake.path = Path(folder) / "g.sock"
        server = await asyncio.start_unix_server(fake.serve, str(fake.path))
        yield fake
        server.close()


async def test_ask_returns_text_and_turns_refusal_into_error(gateway):
    client = GatewayClient(gateway.path)
    assert await client.ask("find", task="t", texts=["가"]) == "됐다"
    assert gateway.requests == [{"op": "find", "task": "t", "texts": ["가"]}]
    gateway.reply = {"ok": False, "text": "목록에 없다"}
    with pytest.raises(ScreenRefused, match="목록에 없다"):
        await client.ask("start")


async def test_frame_carries_a_large_picture_or_only_the_state(gateway):
    client = GatewayClient(gateway.path)
    gateway.reply = {"ok": True, "text": "live", "app": "메모", "image": "A" * 500_000}
    frame = await client.frame()
    assert frame["state"] == "live" and frame["app"] == "메모" and len(frame["image"]) == 500_000
    gateway.reply = {"ok": True, "text": "idle", "app": ""}
    assert await client.frame() == {"state": "idle", "app": "", "image": ""}
    assert gateway.requests == [{"op": "frame"}] * 2


async def test_missing_gateway_and_broken_reply(gateway, tmp_path):
    with pytest.raises(ScreenRefused, match="떠 있지 않다"):
        await GatewayClient(tmp_path / "none").ask("apps")
    gateway.reply = b"not json"
    with pytest.raises(ScreenRefused, match="읽지 못했다"):
        await GatewayClient(gateway.path).ask("apps")


async def test_tools_pass_arguments_and_show_the_reason(gateway):
    server = MCPServer("t")
    add_operator_tools(server, GatewayClient(gateway.path))
    steps = [{"kind": "press", "names": ["새로운 메모"]}, {"kind": "type", "names": ["본문"], "text": "우유"}]
    await server.call_tool("run_in_app", {"task": "t1", "steps": steps, "finish": True})
    sent = [{"text": "", "nth": 0} | step for step in steps]
    assert gateway.requests == [{"op": "run", "task": "t1", "steps": sent, "finish": True}]
    gateway.reply = {"ok": False, "text": "작업이 멈췄다"}
    with pytest.raises(ToolError, match="멈췄다"):
        await server.call_tool("run_in_app", {"task": "t1", "steps": steps[:1]})
    with pytest.raises(ToolError, match="text"):
        await server.call_tool("run_in_app", {"task": "t1", "steps": [{"kind": "type", "names": ["본문"]}]})
    with pytest.raises(ToolError):
        await server.call_tool("start_app_task", {"app": "메모", "goal": "일", "minutes": 99})
    assert len(gateway.requests) == 2
