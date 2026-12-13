"""effector 의 bound_tool: capability 가 맞을 때만 안의 도구가 돌고, 없거나 다르면 돌지 않는다."""

from ash_industry.core.policy.capability import CapabilityIssuer, CapabilityVerifier, generate_keys
from ash_industry.core.tools.tools_registry import AshTool, ToolContext, ToolRegistry
from ash_industry.model_layer.model_types import TextContent, ToolResultMessage
from ash_industry.core.tools.bound_tool import BoundTool

SIGNING, VERIFY = generate_keys()


class _Echo(AshTool):
    name = "echo"
    description = "echo"
    parameters = {"type": "object", "properties": {}}

    def __init__(self) -> None:
        self.calls: list[dict] = []

    async def execute(self, tool_call_id, params, signal=None):
        self.calls.append(params)
        return ToolResultMessage(tool_call_id=tool_call_id, tool_name=self.name, content=[TextContent(text="ran")])


def _context(capability):
    return ToolContext(scope=None, capability=capability)


async def test_bound_tool_runs_with_a_matching_capability():
    inner = _Echo()
    registry = ToolRegistry()
    registry.register(BoundTool(inner, CapabilityVerifier(VERIFY)))
    blob = CapabilityIssuer(SIGNING).issue("echo", {"x": 1}, "c1", "main")

    result = await registry.execute("c1", "echo", {"x": 1}, context=_context(blob))

    assert result.is_error is False and inner.calls == [{"x": 1}]


async def test_bound_tool_refuses_without_or_with_a_mismatching_capability():
    inner = _Echo()
    tool = BoundTool(inner, CapabilityVerifier(VERIFY))
    blob = CapabilityIssuer(SIGNING).issue("echo", {"x": 1}, "c1", "main")

    missing = await tool.execute("c1", {"x": 1}, context=_context(None))
    changed = await tool.execute("c1", {"x": 2}, context=_context(blob))

    assert missing.is_error and "capability 없음" in missing.content[0].text
    assert changed.is_error and "승인한 인자와 다름" in changed.content[0].text
    assert inner.calls == []
