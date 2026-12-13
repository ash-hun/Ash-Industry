"""[effector] 백엔드 쪽. effector 의 도구를 같은 이름의 원격 도구(RemoteTool)로 레지스트리에 세운다."""

import httpx
import asyncio
from typing import Any

from ash_industry.model_layer.model_types import TextContent, ToolResultMessage
from ash_industry.core.tools.tools_registry import AshTool, ToolContext
from ash_industry.core.tools.bound_tool import refusal
from ash_industry.common.logger import get_logger

logger = get_logger(__name__)

# 도구가 제 timeout 안에 끝나지 않아도 effector 가 결과(시간 초과 오류)를 돌려준다. 그보다 조금 더 기다린다
DEFAULT_TIMEOUT_SEC = 660.0
CONNECT_TIMEOUT_SEC = 5.0


class EffectorClient:
    def __init__(
        self,
        base_url: str,
        timeout_sec: float = DEFAULT_TIMEOUT_SEC,
        transport: httpx.AsyncBaseTransport | None = None,
        access_key: str | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = httpx.Timeout(timeout_sec, connect=CONNECT_TIMEOUT_SEC)
        self._transport = transport
        self._headers = {"Authorization": f"Bearer {access_key}"} if access_key else {}

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self._base_url, timeout=self._timeout, transport=self._transport, headers=self._headers,
        )

    async def tools(self) -> list[dict[str, Any]]:
        async with self._client() as client:
            res = await client.get("/tools")
            res.raise_for_status()
            return list(res.json())

    async def run(self, call_id: str, tool: str, params: dict[str, Any], capability: str) -> ToolResultMessage:
        body = {"call_id": call_id, "tool": tool, "params": params, "capability": capability}
        async with self._client() as client:
            res = await client.post("/run", json=body)
        if res.status_code == 403:
            return refusal(call_id, tool, str(res.json().get("error", "capability 거부")))
        res.raise_for_status()
        return ToolResultMessage.model_validate(res.json())

    async def cancel(self, call_id: str) -> None:
        async with self._client() as client:
            await client.delete(f"/run/{call_id}")


class RemoteTool(AshTool):
    """effector 가 낸 스키마 그대로의 도구. 실행은 capability 와 함께 넘기고, signal 이 서면 취소를 보낸다."""

    def __init__(self, spec: dict[str, Any], client: EffectorClient) -> None:
        self.name = str(spec["name"])
        self.description = str(spec.get("description", ""))
        self.parameters = dict(spec.get("parameters", {}))
        self.execution_mode = str(spec.get("execution_mode", "parallel"))
        self._client = client

    async def execute(
        self,
        tool_call_id: str,
        params: dict[str, Any],
        signal: asyncio.Event | None = None,
        context: ToolContext | None = None,
    ) -> ToolResultMessage:
        capability = context.capability if context is not None else None
        if not capability:
            return refusal(tool_call_id, self.name, "capability 없음")
        running = asyncio.ensure_future(self._client.run(tool_call_id, self.name, params, capability))
        if signal is None:
            return await self._finish(tool_call_id, running)
        cancelled = asyncio.ensure_future(signal.wait())
        try:
            await asyncio.wait({running, cancelled}, return_when=asyncio.FIRST_COMPLETED)
            if not running.done():
                await self._client.cancel(tool_call_id)
            return await self._finish(tool_call_id, running)
        finally:
            cancelled.cancel()

    async def _finish(self, tool_call_id: str, running: "asyncio.Future[ToolResultMessage]") -> ToolResultMessage:
        try:
            return await running
        except httpx.HTTPError as exc:
            logger.info(f"[Effector] {self.name} unreachable: {type(exc).__name__}")
            return ToolResultMessage(
                tool_call_id=tool_call_id, tool_name=self.name,
                content=[TextContent(text="effector 에 닿지 않아 실행하지 못함")], is_error=True,
            )


async def remote_tools(client: EffectorClient) -> list[RemoteTool]:
    return [RemoteTool(spec, client) for spec in await client.tools()]
