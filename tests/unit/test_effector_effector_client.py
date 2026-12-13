"""effector 의 effector_client: 원격 도구가 token 과 인자를 보내고, 거부와 불통은 오류 결과, signal 이면 취소."""

import json
import httpx
import asyncio

from ash_industry.effector.effector_client import EffectorClient, RemoteTool, remote_tools
from ash_industry.core.tools.tools_registry import ToolContext

SPEC = {"name": "bash", "description": "sh", "parameters": {"type": "object"}, "execution_mode": "sequential"}


def _tool(handler) -> tuple[RemoteTool, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def route(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    client = EffectorClient("http://effector", transport=httpx.MockTransport(route))
    return RemoteTool(SPEC, client), seen


def _result(text: str, is_error: bool = False) -> httpx.Response:
    body = {
        "role": "tool_result", "tool_call_id": "c1", "tool_name": "bash",
        "content": [{"type": "text", "text": text}], "is_error": is_error,
    }
    return httpx.Response(200, json=body)


async def test_remote_tool_posts_capability_and_params_and_returns_the_result():
    tool, seen = _tool(lambda req: _result("hi"))
    context = ToolContext(scope=None, capability="tok")

    result = await tool.execute("c1", {"command": "echo hi"}, context=context)

    assert result.content[0].text == "hi" and result.is_error is False
    sent = json.loads(seen[0].content)
    assert (seen[0].url.path, sent["capability"], sent["params"]) == ("/run", "tok", {"command": "echo hi"})


async def test_remote_tool_turns_refusal_missing_token_and_outage_into_error_results():
    refused, seen = _tool(lambda req: httpx.Response(403, json={"error": "승인한 인자와 다름"}))
    missing, seen_missing = _tool(lambda req: _result("x"))
    down, _ = _tool(lambda req: (_ for _ in ()).throw(httpx.ConnectError("down")))

    a = await refused.execute("c1", {"command": "ls"}, context=ToolContext(scope=None, capability="tok"))
    b = await missing.execute("c1", {"command": "ls"}, context=ToolContext(scope=None))
    c = await down.execute("c1", {"command": "ls"}, context=ToolContext(scope=None, capability="tok"))

    assert a.is_error and "승인한 인자와 다름" in a.content[0].text
    assert b.is_error and "capability 없음" in b.content[0].text and seen_missing == []
    assert c.is_error and "닿지 않아" in c.content[0].text


async def test_remote_tool_sends_cancel_when_the_signal_is_set():
    gate = asyncio.Event()
    calls: list[str] = []

    async def slow(request: httpx.Request) -> httpx.Response:
        calls.append(f"{request.method} {request.url.path}")
        if request.method == "DELETE":
            gate.set()
            return httpx.Response(200, json={"cancelled": "c1"})
        await gate.wait()
        return _result("Command cancelled", is_error=True)

    client = EffectorClient("http://effector", transport=httpx.MockTransport(slow))
    tool = RemoteTool(SPEC, client)
    signal = asyncio.Event()
    context = ToolContext(scope=None, capability="tok")
    running = asyncio.ensure_future(tool.execute("c1", {"command": "sleep 9"}, signal, context))
    await asyncio.sleep(0.05)
    signal.set()
    result = await asyncio.wait_for(running, timeout=2)

    assert result.is_error and "cancelled" in result.content[0].text
    assert calls == ["POST /run", "DELETE /run/c1"]


async def test_remote_tools_builds_one_tool_per_spec():
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=[SPEC]))
    client = EffectorClient("http://effector", transport=transport)

    tools = await remote_tools(client)

    assert [(t.name, t.execution_mode) for t in tools] == [("bash", "sequential")]


async def test_client_sends_the_access_key_as_a_bearer_header():
    seen: list[httpx.Request] = []

    def route(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=[SPEC])

    client = EffectorClient("http://effector", transport=httpx.MockTransport(route), access_key="k1")
    await client.tools()

    assert seen[0].headers["authorization"] == "Bearer k1"
