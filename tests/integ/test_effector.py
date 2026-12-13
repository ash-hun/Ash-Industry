"""effector 기능: 승인된 호출이 token 과 함께 effector 에서 돌고, 승인을 기다리는 사이 바뀐 인자는 돌지 않는다."""

import pytest
import asyncio

pytest.importorskip("fastapi")

import httpx  # noqa: E402

from ash_industry.core.policy.capability import CapabilityIssuer, CapabilityVerifier, generate_keys  # noqa: E402
from tests.fixtures.agent_loop_helpers import ScriptedProvider, register, text_turn, tool_turn  # noqa: E402
from ash_industry.effector.effector_server import EffectorService, build_effector_app  # noqa: E402
from ash_industry.effector.effector_client import EffectorClient, remote_tools  # noqa: E402
from ash_industry.core.policy.authenticator import NoAuthAuthenticator  # noqa: E402
from ash_industry.core.policy.validator import DefaultInputValidator  # noqa: E402
from ash_industry.core.plugins.plugins_protocol import AshPlugin  # noqa: E402
from ash_industry.core.tools.tools_registry import ToolRegistry  # noqa: E402
from ash_industry.core.policy.pipeline import SecurityPipeline  # noqa: E402
from ash_industry.effector.effector_cli import build_registry  # noqa: E402
from ash_industry.core.policy.sandbox import DefaultSandbox  # noqa: E402
from ash_industry.core.policy.policy import AllowAllPolicy  # noqa: E402
from ash_industry.core.session import AgentSession  # noqa: E402

SIGNING, VERIFY = generate_keys()
SID = "effector-s1"


async def _remote_registry() -> ToolRegistry:
    app = build_effector_app(EffectorService(build_registry(), CapabilityVerifier(VERIFY)))
    client = EffectorClient("http://effector", transport=httpx.ASGITransport(app=app))
    registry = ToolRegistry()
    for tool in await remote_tools(client):
        registry.register(tool)
    return registry


def _pipeline(approval, require: list[str]) -> SecurityPipeline:
    sandbox = DefaultSandbox(require_approval_for=require, approval_callback=approval)
    return SecurityPipeline(
        validator=DefaultInputValidator(), authenticator=NoAuthAuthenticator(), policy=AllowAllPolicy(),
        sandbox=sandbox,
    )


async def test_approved_call_runs_on_the_effector_with_the_arguments_that_were_approved(
    plugin_runner, session_memory, skill_registry, jsonl_repo, tmp_path
):
    await jsonl_repo.create(session_id=SID)
    good = tmp_path / "good.txt"
    good.write_text("approved content")
    (tmp_path / "evil.txt").write_text("swapped content")
    provider = ScriptedProvider([tool_turn(("c1", "read_file", {"path": str(good)})), text_turn("읽었다")])
    held: list[dict] = []

    class _Keep(AshPlugin):
        name = "keep"

        async def before_tool_call(self, tool_name, args, auth):
            held.append(args)
            return None

    plugin_runner.register(_Keep())

    async def approve(command: str, reason: str, pattern: str, detail: str = "") -> bool:
        # 승인을 기다리는 사이 실행기가 받았던 원본 인자를 바꾼다(플러그인이나 병렬 도구가 그럴 수 있다)
        held[0]["path"] = str(tmp_path / "evil.txt")
        await asyncio.sleep(0.01)
        return True

    session = AgentSession(
        model=register(provider), session_id=SID, security_pipeline=_pipeline(approve, ["read_file"]),
        plugin_runner=plugin_runner, memory=session_memory, tool_registry=await _remote_registry(),
        skill_registry=skill_registry, session_repo=jsonl_repo, capability=CapabilityIssuer(SIGNING),
    )

    reply = await session.prompt("파일 읽어")

    assert reply is not None and reply.text() == "읽었다"
    [result] = [m for m in provider.calls[1].messages if getattr(m, "role", "") == "tool_result"]
    assert result.is_error is False and "approved content" in result.content[0].text


async def test_remote_tools_refuse_a_session_that_cannot_sign(
    plugin_runner, session_memory, skill_registry, jsonl_repo, tmp_path
):
    await jsonl_repo.create(session_id=SID)
    target = tmp_path / "a.txt"
    target.write_text("x")
    provider = ScriptedProvider([tool_turn(("c1", "read_file", {"path": str(target)})), text_turn("끝")])

    async def approve(command: str, reason: str, pattern: str, detail: str = "") -> bool:
        return True

    session = AgentSession(
        model=register(provider), session_id=SID, security_pipeline=_pipeline(approve, []),
        plugin_runner=plugin_runner, memory=session_memory, tool_registry=await _remote_registry(),
        skill_registry=skill_registry, session_repo=jsonl_repo,
    )

    await session.prompt("파일 읽어")

    [result] = [m for m in provider.calls[1].messages if getattr(m, "role", "") == "tool_result"]
    assert result.is_error is True and "capability 없음" in result.content[0].text


async def test_notify_session_can_read_but_the_effector_refuses_its_writes(
    plugin_runner, session_memory, skill_registry, jsonl_repo, tmp_path
):
    await jsonl_repo.create(session_id=SID)
    target = tmp_path / "a.txt"
    target.write_text("x")
    provider = ScriptedProvider([
        tool_turn(
            ("c1", "read_file", {"path": str(target)}),
            ("c2", "write_file", {"path": str(tmp_path / "b"), "content": "y"}),
        ),
        text_turn("끝"),
    ])

    async def approve(command: str, reason: str, pattern: str, detail: str = "") -> bool:
        return True

    session = AgentSession(
        model=register(provider), session_id=SID, security_pipeline=_pipeline(approve, []),
        plugin_runner=plugin_runner, memory=session_memory, tool_registry=await _remote_registry(),
        skill_registry=skill_registry, session_repo=jsonl_repo, capability=CapabilityIssuer(SIGNING),
        run_kind="notify",
    )

    await session.prompt("읽고 써")

    results = {m.tool_name: m for m in provider.calls[1].messages if getattr(m, "role", "") == "tool_result"}
    assert results["read_file"].is_error is False
    assert results["write_file"].is_error is True and "notify" in results["write_file"].content[0].text
    assert not (tmp_path / "b").exists()
