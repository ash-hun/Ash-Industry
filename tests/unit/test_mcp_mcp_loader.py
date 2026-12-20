"""mcp 의 mcp_loader: MCP 툴을 열거해 등록하고(서버별 실패 격리), 호출 결과와 오류, 시간 초과, http 헤더를 검증한다."""

import sys
import pytest
import socket
import asyncio
import contextlib
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from ash_industry.core.tools.mcp_loader import (
    MCPToolLoader, MCPToolWrapper, McpToolResult, call_mcp_tool, call_mcp_tool_result,
)
from ash_industry.core.tools.tools_registry import ToolRegistry
from ash_industry.model_layer.model_types import ImageContent
from ash_industry.ash_config import MCPServerConfig

LIST_TOOLS = "ash_industry.core.tools.mcp_loader._list_mcp_tools"
CALL_TOOL = "ash_industry.core.tools.mcp_loader.call_mcp_tool_result"


def _wrapper(timeout: float = 30.0) -> MCPToolWrapper:
    server = MCPServerConfig(name="test-server", transport="stdio", command=["echo", "hi"], timeout=timeout)
    return MCPToolWrapper(
        server_config=server,
        tool_name="my-tool",
        description="A test MCP tool",
        input_schema={"type": "object", "properties": {"arg": {"type": "string"}}},
    )


async def test_wrapper_returns_mcp_result_as_tool_result():
    wrapper = _wrapper()

    with patch(CALL_TOOL, new_callable=AsyncMock, return_value=McpToolResult("Tool executed successfully")):
        result = await wrapper.execute("call_01", {"arg": "value"})

    assert (wrapper.name, wrapper.description, wrapper.execution_mode) == ("my-tool", "A test MCP tool", "parallel")
    assert result.is_error is False
    assert "Tool executed successfully" in result.content[0].text


async def test_wrapper_attaches_media_artifacts_only_for_the_media_server():
    text = '{"result": {"output": "out/manim/x/Hello.mp4"}}'
    with patch(CALL_TOOL, new_callable=AsyncMock, return_value=McpToolResult(text)):
        other = await _wrapper().execute("c1", {})
        media = MCPToolWrapper(
            server_config=MCPServerConfig(name="media", transport="streamable-http", url="http://w/mcp"),
            tool_name="job_result", description="", input_schema={},
        )
        result = await media.execute("c2", {"job_id": "x"})

    assert other.artifacts == []
    assert [(a.kind, a.path) for a in result.artifacts] == [("video", "out/manim/x/Hello.mp4")]


async def test_wrapper_attaches_document_render_for_the_docs_server():
    text = '{"path": "a.docx", "format": "png", "files": [".render/a/a-1.png", ".render/a/a-2.png"]}'
    with patch(CALL_TOOL, new_callable=AsyncMock, return_value=McpToolResult(text)):
        docs = MCPToolWrapper(
            server_config=MCPServerConfig(name="docs", transport="streamable-http", url="http://m/mcp"),
            tool_name="render_document", description="", input_schema={},
        )
        result = await docs.execute("c1", {"path": "a.docx"})
        other = await _wrapper().execute("c2", {})

    assert other.artifacts == []
    assert [(a.kind, a.store, a.title, a.pages) for a in result.artifacts] == [
        ("document", "docs", "a.docx", [".render/a/a-1.png", ".render/a/a-2.png"]),
    ]


async def _hang(*a, **k):  # type: ignore[no-untyped-def]
    await asyncio.sleep(10)


@pytest.mark.parametrize(
    ("side_effect", "timeout", "text"),
    [(RuntimeError("Connection refused"), 30.0, "Connection refused"), (_hang, 0.05, "timed out")],
)
async def test_wrapper_reports_failure_or_timeout_as_error(side_effect, timeout, text):
    with patch(CALL_TOOL, side_effect=side_effect):
        result = await _wrapper(timeout).execute("c1", {"arg": "value"})

    assert result.is_error is True
    assert text in result.content[0].text


async def test_load_servers_skips_when_mcp_not_installed():
    registry = ToolRegistry()

    with patch.dict(sys.modules, {"mcp": None}):
        loaded = await MCPToolLoader(registry).load_servers([MCPServerConfig(name="test", command=["npx", "server"])])

    assert loaded == []
    assert registry.list_all() == []


async def test_load_servers_registers_named_tools():
    registry = ToolRegistry()
    tools = [
        {"name": "list-files", "description": "List files", "inputSchema": {}},
        {"name": "read-file", "description": "Read", "inputSchema": {"type": "object", "properties": {"path": {}}}},
        {"description": "no name", "inputSchema": {}},
    ]

    with patch(LIST_TOOLS, new_callable=AsyncMock, return_value=tools), patch.dict(sys.modules, {"mcp": MagicMock()}):
        loaded = await MCPToolLoader(registry).load_servers([MCPServerConfig(name="s", command=["x"])])

    assert loaded == ["list-files", "read-file"]
    assert registry.get("list-files") is not None and registry.get("read-file") is not None


@pytest.mark.parametrize("failure", ["error", "timeout"])
async def test_load_servers_skips_a_failing_server_and_continues(failure):
    registry = ToolRegistry()
    servers = [
        MCPServerConfig(name="bad", command=["bad"], timeout=0.05),
        MCPServerConfig(name="ok", command=["ok"], timeout=5.0),
    ]

    async def fake_list(server: MCPServerConfig):  # type: ignore[no-untyped-def]
        if server.name == "bad":
            if failure == "error":
                raise ConnectionError("Server unavailable")
            await asyncio.sleep(10)
        return [{"name": "ok-tool", "description": "", "inputSchema": {}}]

    with patch(LIST_TOOLS, side_effect=fake_list), patch.dict(sys.modules, {"mcp": MagicMock()}):
        loaded = await MCPToolLoader(registry).load_servers(servers)

    assert loaded == ["ok-tool"]
    assert registry.get("ok-tool") is not None


class _FakeHttpMcp:
    """sse_client 와 ClientSession 대역. 받은 헤더를 기록하고 정한 content 블록을 돌려준다."""

    def __init__(self, blocks: list) -> None:  # type: ignore[type-arg]
        self.blocks = blocks
        self.headers: list = []  # type: ignore[type-arg]

    @contextlib.asynccontextmanager
    async def sse_client(self, url, headers=None):  # type: ignore[no-untyped-def]
        self.headers.append(headers)
        yield None, None

    def session(self, read, write):  # type: ignore[no-untyped-def]
        fake = self

        class _Session:
            async def __aenter__(self):  # type: ignore[no-untyped-def]
                return self

            async def __aexit__(self, *exc):  # type: ignore[no-untyped-def]
                return None

            async def initialize(self) -> None:
                return None

            async def call_tool(self, name, params):  # type: ignore[no-untyped-def]
                return SimpleNamespace(content=fake.blocks)

        return _Session()


class _FakeStreamableMcp(_FakeHttpMcp):
    """streamable_http_client 와 _http_client 대역. 헤더는 http 클라이언트 쪽에 간다."""

    @contextlib.asynccontextmanager
    async def http_client(self, headers=None):  # type: ignore[no-untyped-def]
        self.headers.append(headers)
        yield "http-client"

    @contextlib.asynccontextmanager
    async def streamable_http_client(self, url, http_client=None):  # type: ignore[no-untyped-def]
        assert http_client == "http-client"
        yield (None, None, lambda: "sid")


@pytest.fixture
def streamable_mcp(monkeypatch):
    def install(blocks: list) -> _FakeStreamableMcp:  # type: ignore[type-arg]
        fake = _FakeStreamableMcp(blocks)
        monkeypatch.setattr("ash_industry.core.tools.mcp_loader._http_client", fake.http_client)
        monkeypatch.setattr("mcp.client.streamable_http.streamable_http_client", fake.streamable_http_client)
        monkeypatch.setattr("mcp.ClientSession", fake.session)
        return fake

    return install


async def test_call_mcp_tool_over_streamable_http_passes_headers_through_the_http_client(streamable_mcp):
    fake = streamable_mcp([SimpleNamespace(text="ok")])
    server = MCPServerConfig(name="s", transport="streamable-http", url="http://x/mcp", auth_token="t")

    assert await call_mcp_tool(server, "tool", {}) == "ok"
    assert fake.headers == [{"Authorization": "Bearer t"}]


async def test_call_mcp_tool_rejects_streamable_http_without_url():
    with pytest.raises(ValueError, match="requires url"):
        await call_mcp_tool(MCPServerConfig(name="s", transport="streamable-http"), "tool", {})


@pytest.fixture
def http_mcp(monkeypatch):
    def install(blocks: list) -> _FakeHttpMcp:  # type: ignore[type-arg]
        fake = _FakeHttpMcp(blocks)
        monkeypatch.setattr("mcp.client.sse.sse_client", fake.sse_client)
        monkeypatch.setattr("mcp.ClientSession", fake.session)
        return fake

    return install


@pytest.mark.parametrize(
    ("blocks", "text"),
    [([SimpleNamespace(text="Hello"), SimpleNamespace(text="World")], "Hello\nWorld"), ([], "(empty)")],
)
async def test_call_mcp_tool_joins_text_blocks(http_mcp, blocks, text):
    http_mcp(blocks)
    server = MCPServerConfig(name="s", transport="http", url="http://x/sse")

    assert await call_mcp_tool(server, "t", {}) == text


@pytest.mark.parametrize(
    ("kw", "headers"),
    [
        ({}, None),
        ({"auth_token": "secret123"}, {"Authorization": "Bearer secret123"}),
        ({"auth_token": "tok", "headers": {"X-Custom": "v"}}, {"Authorization": "Bearer tok", "X-Custom": "v"}),
        ({"auth_token": "tok", "headers": {"Authorization": "Custom xyz"}}, {"Authorization": "Custom xyz"}),
    ],
)
async def test_call_mcp_tool_sends_auth_and_custom_http_headers(http_mcp, kw, headers):
    fake = http_mcp([SimpleNamespace(text="ok")])
    server = MCPServerConfig(name="s", transport="http", url="http://x/sse", **kw)

    await call_mcp_tool(server, "t", {})

    assert fake.headers == [headers]


def test_annotations_dict_uses_wire_names_for_sdk_models():
    from ash_industry.core.tools.mcp_loader import _annotations_dict

    class Ann:
        def model_dump(self, by_alias=False, exclude_none=False):  # type: ignore[no-untyped-def]
            return {"readOnlyHint": True} if by_alias else {"read_only_hint": True}

    assert _annotations_dict(Ann()) == {"readOnlyHint": True}
    assert _annotations_dict({"readOnlyHint": False}) == {"readOnlyHint": False}
    assert _annotations_dict(None) is None


async def test_load_servers_indexes_tools_in_the_gate_with_annotations(monkeypatch, tmp_path):
    from ash_industry.core.policy.mcp_policy_store import McpPolicyStore
    from ash_industry.core.policy.mcp_audit import McpAudit
    from ash_industry.core.policy.mcp_gate import McpGate

    tools = [
        {"name": "get_events", "description": "일정", "inputSchema": {}, "annotations": {"readOnlyHint": True}},
        {"name": "manage_event", "description": "일정 수정", "inputSchema": {}, "annotations": None},
    ]

    async def fake_list(server):  # type: ignore[no-untyped-def]
        return tools

    monkeypatch.setattr("ash_industry.core.tools.mcp_loader._list_mcp_tools", fake_list)
    gate = McpGate(McpPolicyStore(str(tmp_path / "p.yaml")), McpAudit(None))
    registry = ToolRegistry()
    server = MCPServerConfig(name="google", transport="streamable-http", url="http://x/mcp")

    await MCPToolLoader(registry, gate=gate).load_servers([server])

    assert gate.info("get_events").kind == "read" and gate.info("manage_event").kind == "write"
    assert gate.info("get_events").server == "google" and gate.effective_mode("manage_event") == "ask"


async def test_wrapper_passes_tool_images_to_the_model_beside_the_text():
    image = ImageContent(data="QUJD", mime_type="image/jpeg")
    with patch(CALL_TOOL, new_callable=AsyncMock, return_value=McpToolResult('{"frames": 1}', [image])):
        result = await _wrapper().execute("c1", {})

    assert [c.type for c in result.content] == ["text", "image"]
    assert result.content[0].text == '{"frames": 1}' and result.content[1].data == "QUJD"


@pytest.mark.parametrize(
    ("blocks", "text", "images"),
    [
        ([SimpleNamespace(text="Hello"), SimpleNamespace(type="image", data="QUJD", mime_type="image/png")],
         "Hello", 1),
        ([SimpleNamespace(type="audio", data="x", mime_type="audio/wav", model_dump=lambda: {"type": "audio"})],
         '{"type": "audio"}', 0),
    ],
)
async def test_call_mcp_tool_result_separates_images_from_text(http_mcp, blocks, text, images):
    http_mcp(blocks)
    server = MCPServerConfig(name="s", transport="http", url="http://x/sse")

    result = await call_mcp_tool_result(server, "t", {})

    assert result.text == text and len(result.images) == images
    assert await call_mcp_tool(server, "t", {}) == text


async def test_http_client_retries_only_failed_connections():
    from ash_industry.core.tools.mcp_loader import _http_client

    seen: list[bytes] = []

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        seen.append(await reader.readuntil(b"\r\n\r\n"))
        if len(seen) == 1:
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            await writer.drain()
        writer.close()

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    async with _http_client({"Authorization": "Bearer k"}) as client:
        sending = asyncio.create_task(client.post(f"http://127.0.0.1:{port}/mcp"))
        await asyncio.sleep(0.2)
        server = await asyncio.start_server(serve, "127.0.0.1", port)
        async with server:
            assert (await sending).status_code == 200
            assert b"Bearer k" in seen[0]
            # 연결된 뒤에 끊긴 요청은 이미 실행됐을 수 있어 다시 보내지 않는다
            with pytest.raises(Exception, match="disconnected"):
                await client.post(f"http://127.0.0.1:{port}/mcp")
            assert len(seen) == 2


async def test_a_refusal_from_the_server_is_recorded_as_a_failure_with_its_reason(monkeypatch, tmp_path):
    from ash_industry.core.policy.mcp_policy_store import McpPolicyStore
    from ash_industry.core.policy.mcp_audit import McpAudit
    from ash_industry.core.policy.mcp_gate import McpGate
    from ash_industry.core.tools import mcp_loader

    answers = [
        SimpleNamespace(content=[SimpleNamespace(text="목록에 없다")], is_error=True),
        SimpleNamespace(content=[SimpleNamespace(text="목록에 없다")], isError=True),
        SimpleNamespace(content=[SimpleNamespace(text="됐다")], is_error=False),
    ]

    async def call(*_):
        return mcp_loader._result_of(answers.pop(0))

    monkeypatch.setattr(mcp_loader, "call_mcp_tool_result", call)
    gate = McpGate(McpPolicyStore(str(tmp_path / "p.yaml")), McpAudit(None))
    gate.register("run_in_app", "desktop")
    tool = mcp_loader.MCPToolWrapper(MCPServerConfig(name="desktop"), "run_in_app", "", {}, gate=gate)
    results = [await tool.execute(str(i), {}) for i in range(3)]
    assert [r.is_error for r in results] == [True, True, False]
    refused = (False, "목록에 없다")
    assert [(e["ok"], e["error"]) for e in gate.audit.recent()] == [(True, ""), refused, refused]
