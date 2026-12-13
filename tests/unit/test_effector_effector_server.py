"""effector 의 effector_server: 도구 목록, token 검사 뒤 실행, 변조 거부, 돌고 있는 호출의 취소를 검증한다."""

import pytest
import asyncio

pytest.importorskip("fastapi")

import httpx  # noqa: E402

from ash_industry.core.policy.capability import CapabilityIssuer, CapabilityVerifier, generate_keys  # noqa: E402
from ash_industry.effector.effector_server import EffectorService, build_effector_app  # noqa: E402
from ash_industry.effector.effector_cli import build_registry  # noqa: E402

SIGNING, VERIFY = generate_keys()


def _client() -> httpx.AsyncClient:
    app = build_effector_app(EffectorService(build_registry(), CapabilityVerifier(VERIFY)))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://effector")


def _run(tool: str, params: dict, call_id: str = "c1") -> dict:
    capability = CapabilityIssuer(SIGNING).issue(tool, params, call_id, "main")
    return {"call_id": call_id, "tool": tool, "params": params, "capability": capability}


async def test_tools_lists_the_seven_shell_and_file_tools():
    async with _client() as client:
        names = {t["name"] for t in (await client.get("/tools")).json()}

    assert names == {"bash", "read_file", "write_file", "edit_file", "glob", "grep", "list_dir"}


async def test_run_executes_a_signed_call_and_refuses_a_changed_one(tmp_path):
    target = tmp_path / "a.txt"
    target.write_text("hello")
    async with _client() as client:
        ok = await client.post("/run", json=_run("read_file", {"path": str(target)}))
        body = _run("read_file", {"path": str(target)}, call_id="c2")
        body["params"] = {"path": str(tmp_path / "other.txt")}
        changed = await client.post("/run", json=body)

    assert ok.status_code == 200 and ok.json()["is_error"] is False and "hello" in ok.json()["content"][0]["text"]
    assert changed.status_code == 403 and "승인한 인자" in changed.json()["error"]


async def test_delete_cancels_a_running_command():
    async with _client() as client:
        running = asyncio.ensure_future(client.post("/run", json=_run("bash", {"command": "sleep 30", "timeout": 60})))
        for _ in range(50):
            await asyncio.sleep(0.05)
            if (await client.delete("/run/c1")).status_code == 200:
                break
        result = await asyncio.wait_for(running, timeout=5)

    assert result.json()["is_error"] is True and "cancelled" in result.json()["content"][0]["text"]
    async with _client() as client:
        assert (await client.delete("/run/none")).status_code == 404


async def test_access_key_guards_every_route_when_set():
    app = build_effector_app(EffectorService(build_registry(), CapabilityVerifier(VERIFY)), access_key="k1")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://effector") as client:
        bare = await client.get("/tools")
        keyed = await client.get("/tools", headers={"Authorization": "Bearer k1"})
        wrong = await client.delete("/run/x", headers={"Authorization": "Bearer nope"})

    assert (bare.status_code, keyed.status_code, wrong.status_code) == (401, 200, 401)
