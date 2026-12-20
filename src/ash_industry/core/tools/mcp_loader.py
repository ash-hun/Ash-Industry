"""[core] MCP 서버의 툴을 열거해 AshTool 로 감싸 ToolRegistry 에 등록하고 호출을 중계한다."""

import json
import asyncio
import contextlib
from typing import TYPE_CHECKING, Any
from dataclasses import field, dataclass
from collections.abc import Callable, AsyncIterator

from ash_industry.core.tools.tool_artifacts import docs_artifacts, artifacts_from_result, collect_peer_artifacts
from ash_industry.core.tools.tools_registry import AshTool
from ash_industry.common.logger import get_logger

if TYPE_CHECKING:
    from ash_industry.model_layer.model_types import Artifact, ImageContent, ToolResultMessage
    from ash_industry.core.tools.tools_registry import ToolRegistry
    from ash_industry.core.policy.mcp_gate import McpGate
    from ash_industry.ash_config import MCPServerConfig

logger = get_logger(__name__)

CONNECT_TIMEOUT_SEC = 3.0
CONNECT_RETRIES = 2


# 결과물 파일을 화면이 받아 볼 수 있는 서버와 그 결과에서 첨부를 고르는 규칙. 미디어 워커의 파일은
# /api/creative/files/, docs 서버의 렌더 파일은 /api/docs/files/ 로 내준다. 다른 서버의 글은 첨부하지 않는다
ARTIFACT_RULES: "dict[str, Callable[[str], list[Artifact]]]" = {
    "media": artifacts_from_result,
    "docs": docs_artifacts,
}


class MCPToolWrapper(AshTool):
    """MCP 서버 단일 툴을 AshTool 로 래핑."""

    def __init__(
        self,
        server_config: "MCPServerConfig",
        tool_name: str,
        description: str,
        input_schema: dict[str, Any],
        gate: "McpGate | None" = None,
    ) -> None:
        self.name = tool_name
        self.description = description
        self.parameters = input_schema or {"type": "object", "properties": {}}
        self.execution_mode = "parallel"
        self._server = server_config
        self._gate = gate  # 결과(성공, 실패)를 호출 기록에 남긴다. 판정은 샌드박스가 같은 문에 묻는다

    async def execute(self, tool_call_id: str, params: dict[str, Any], signal: Any = None) -> "ToolResultMessage":
        from ash_industry.model_layer.model_types import TextContent, ToolResultMessage

        if self._gate is not None:
            await self._gate.started(self.name)
        try:
            result = await asyncio.wait_for(
                call_mcp_tool_result(self._server, self.name, params),
                timeout=self._server.timeout,
            )
            if self._gate is not None:
                why = result.text if result.is_error else ""
                self._gate.record_result(self.name, ok=not result.is_error, error=why)
            rule = None if result.is_error else ARTIFACT_RULES.get(self._server.name)
            artifacts = rule(result.text) if rule is not None else []
            collect_peer_artifacts(artifacts)
            # 그림은 이번 턴 모델 호출에만 간다. 기록에는 글만 남는다(harness 가 떼어 낸다)
            return ToolResultMessage(
                tool_call_id=tool_call_id,
                tool_name=self.name,
                content=[TextContent(text=result.text), *result.images],
                artifacts=artifacts,
                is_error=result.is_error,
            )
        except TimeoutError:
            if self._gate is not None:
                self._gate.record_result(self.name, ok=False, error="timeout")
            return ToolResultMessage(
                tool_call_id=tool_call_id,
                tool_name=self.name,
                content=[TextContent(
                    text=f"MCP tool '{self.name}' timed out after {self._server.timeout}s "
                         f"(server '{self._server.name}')"
                )],
                is_error=True,
            )
        except Exception as exc:
            if self._gate is not None:
                self._gate.record_result(self.name, ok=False, error=str(exc))
            return ToolResultMessage(
                tool_call_id=tool_call_id,
                tool_name=self.name,
                content=[TextContent(text=str(exc))],
                is_error=True,
            )


class MCPToolLoader:
    """MCP 서버에 연결해 툴을 열거하고 ToolRegistry에 등록한다."""

    def __init__(self, registry: "ToolRegistry", gate: "McpGate | None" = None) -> None:
        self._registry = registry
        self._gate = gate

    async def load_servers(self, servers: "list[MCPServerConfig]") -> list[str]:
        """각 서버에 연결해 툴 목록을 등록. mcp 패키지 없으면 skip. Returns registered tool names."""
        try:
            import mcp  # noqa: F401
        except ImportError:
            logger.info("[MCPToolLoader] mcp package not installed — skipping. Run: uv add mcp")
            return []

        loaded: list[str] = []
        for server in servers:
            # 서버별 격리. 한 서버의 실패/타임아웃이 다른 서버 로딩을 막지 않는다.
            try:
                tools = await asyncio.wait_for(
                    _list_mcp_tools(server), timeout=server.timeout
                )
            except TimeoutError:
                logger.info(
                    f"[MCPToolLoader] '{server.name}' timed out after {server.timeout}s "
                    f"— skipping"
                )
                continue
            except Exception as exc:
                logger.info(f"[MCPToolLoader] Failed to load from '{server.name}': {exc}")
                continue

            count = 0
            for tool in tools:
                name = tool.get("name")
                if not name:
                    logger.info(f"[MCPToolLoader] '{server.name}': skipping tool with no name")
                    continue
                wrapper = MCPToolWrapper(
                    server_config=server,
                    tool_name=name,
                    description=tool.get("description", ""),
                    input_schema=tool.get("inputSchema", {}),
                    gate=self._gate,
                )
                if self._gate is not None:
                    self._gate.register(name, server.name, tool.get("annotations"), tool.get("description", ""))
                self._registry.register_force(wrapper)
                loaded.append(name)
                count += 1
            logger.info(f"[MCPToolLoader] Loaded {count} tool(s) from '{server.name}'")

        return loaded


def _http_client(headers: dict[str, str] | None) -> Any:
    """mcp 의 기본 시간 제한에 짧은 연결 제한과 재시도를 더한 클라이언트.

    Docker 에서 호스트(host.docker.internal)로 맺는 연결이 가끔 응답 없이 멈춘다. retries 는 연결을 맺지 못했을 때만
    다시 하므로 요청이 나가기 전이고, 쓰기 도구도 두 번 실행되지 않는다."""
    import httpx2
    return httpx2.AsyncClient(
        headers=headers,
        timeout=httpx2.Timeout(30.0, read=300.0, connect=CONNECT_TIMEOUT_SEC),
        transport=httpx2.AsyncHTTPTransport(retries=CONNECT_RETRIES),
    )


@contextlib.asynccontextmanager
async def _open_session(server: "MCPServerConfig") -> AsyncIterator[Any]:
    """transport 에 맞는 연결을 열고 초기화한 ClientSession 을 낸다. 열거와 호출이 같은 길을 쓴다."""
    from mcp import ClientSession
    if server.transport == "stdio":
        if not server.command:
            raise ValueError(f"MCP server '{server.name}': transport=stdio requires command")
        from mcp.client.stdio import StdioServerParameters, stdio_client
        server_params = StdioServerParameters(
            command=server.command[0], args=server.command[1:], env=server.env or None
        )
        async with stdio_client(server_params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            yield session
        return

    if not server.url:
        raise ValueError(f"MCP server '{server.name}': transport={server.transport} requires url")
    headers = _build_http_headers(server)
    if server.transport == "http":
        from mcp.client.sse import sse_client
        async with sse_client(server.url, headers=headers) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            yield session
        return

    if server.transport == "streamable-http":
        from mcp.client.streamable_http import streamable_http_client
        async with (
            _http_client(headers) as http,
            streamable_http_client(server.url, http_client=http) as streams,
            ClientSession(streams[0], streams[1]) as session,
        ):
            await session.initialize()
            yield session
        return

    raise ValueError(f"Unsupported MCP transport '{server.transport}' for '{server.name}'")


async def _list_mcp_tools(server: "MCPServerConfig") -> list[dict[str, Any]]:
    async with _open_session(server) as session:
        result = await session.list_tools()
        return _tools_to_dicts(result.tools)


@dataclass(frozen=True)
class McpToolResult:
    """도구가 돌려준 글과 그림. 글은 결과물 규칙과 기록에 쓰고, 그림은 이번 턴 모델 호출에만 붙인다."""

    text: str
    images: list["ImageContent"] = field(default_factory=list)
    # 서버가 거절했거나 실패했다. text 가 까닭이다
    is_error: bool = False


async def call_mcp_tool(server: "MCPServerConfig", tool_name: str, params: dict[str, Any]) -> str:
    """글만 쓰는 호출자(외부 트리거, 문서 다리)용."""
    return (await call_mcp_tool_result(server, tool_name, params)).text


async def call_mcp_tool_result(server: "MCPServerConfig", tool_name: str, params: dict[str, Any]) -> McpToolResult:
    async with _open_session(server) as session:
        result = await session.call_tool(tool_name, params)
        return _result_of(result)


def _build_http_headers(server: "MCPServerConfig") -> dict[str, str] | None:
    """http transport용 헤더 구성. auth_token이 있으면 Authorization: Bearer로 추가.

    명시적으로 지정한 headers가 auth_token 파생 헤더보다 우선한다.
    헤더가 없으면 None을 반환해 mcp 기본 동작을 따른다.
    """
    headers: dict[str, str] = {}
    if server.auth_token is not None:
        headers["Authorization"] = f"Bearer {server.auth_token.get_secret_value()}"
    headers.update(server.headers)
    return headers or None


def _tools_to_dicts(tools: Any) -> list[dict[str, Any]]:
    return [
        {
            "name": t.name,
            "description": t.description or "",
            "inputSchema": getattr(t, "input_schema", None) or getattr(t, "inputSchema", None) or {},
            "annotations": _annotations_dict(getattr(t, "annotations", None)),
        }
        for t in tools
    ]


def _annotations_dict(annotations: Any) -> dict[str, Any] | None:
    """도구 주석(readOnlyHint 등)을 평범한 dict 로. 없으면 None."""
    if annotations is None:
        return None
    if isinstance(annotations, dict):
        return annotations
    # mcp 2.x 모델은 snake_case 필드(read_only_hint)라 와이어 이름(readOnlyHint)으로 맞춘다
    dump = getattr(annotations, "model_dump", None)
    return dump(by_alias=True, exclude_none=True) if callable(dump) else None


def _failed(result: Any) -> bool:
    """SDK 판에 따라 is_error 나 isError 로 온다."""
    return getattr(result, "is_error", None) is True or getattr(result, "isError", None) is True


def _result_of(result: Any) -> McpToolResult:
    """글 블록은 줄로 잇고, 그림 블록(base64)은 따로 모은다. 그 밖의 블록은 JSON 글로."""
    from ash_industry.model_layer.model_types import ImageContent

    parts: list[str] = []
    images: list[ImageContent] = []
    for block in result.content:
        if hasattr(block, "text"):
            parts.append(block.text)
        elif getattr(block, "type", "") == "image" and isinstance(getattr(block, "data", None), str):
            images.append(ImageContent(data=block.data, mime_type=str(getattr(block, "mime_type", "image/png"))))
        else:
            try:
                parts.append(json.dumps(block.model_dump()))
            except Exception:
                parts.append(str(block))
    return McpToolResult("\n".join(parts) or "(empty)", images, _failed(result))
