"""[core] capability token 이 맞을 때만 안의 도구를 돌리는 래퍼. effector 없이 백엔드 안에서 돌 때의 바인딩."""

import asyncio
from typing import Any

from ash_industry.core.tools.tools_registry import AshTool, ToolContext, accepts_context
from ash_industry.core.policy.capability import CapabilityError, CapabilityVerifier
from ash_industry.model_layer.model_types import TextContent, ToolResultMessage


def refusal(tool_call_id: str, tool_name: str, reason: str) -> ToolResultMessage:
    return ToolResultMessage(
        tool_call_id=tool_call_id, tool_name=tool_name,
        content=[TextContent(text=f"실행하지 않음: {reason}")], is_error=True,
    )


class BoundTool(AshTool):
    def __init__(self, inner: AshTool, verifier: CapabilityVerifier) -> None:
        self._inner = inner
        self._verifier = verifier
        self.name = inner.name
        self.description = inner.description
        self.parameters = inner.parameters
        self.execution_mode = inner.execution_mode
        self.user_only_params = inner.user_only_params
        self.owner_agent = inner.owner_agent

    async def execute(
        self,
        tool_call_id: str,
        params: dict[str, Any],
        signal: asyncio.Event | None = None,
        context: ToolContext | None = None,
    ) -> ToolResultMessage:
        try:
            self._verifier.verify(context.capability if context is not None else None, self.name, params)
        except CapabilityError as exc:
            return refusal(tool_call_id, self.name, exc.reason)
        if context is not None and accepts_context(self._inner):
            return await self._inner.execute(tool_call_id, params, signal, context=context)  # type: ignore[call-arg]
        return await self._inner.execute(tool_call_id, params, signal)
