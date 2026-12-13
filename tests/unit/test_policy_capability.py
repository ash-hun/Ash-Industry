"""effector 의 capability: 지문의 안정성, 발급과 검증, 변조, 만료, 재사용, 남의 키를 검증한다."""

import pytest

from ash_industry.core.policy.capability import (
    CapabilityError,
    CapabilityIssuer,
    CapabilityVerifier,
    ReplayGuard,
    canonical_digest,
    generate_keys,
)

SIGNING, VERIFY = generate_keys()


def _pair(now: float = 1000.0) -> tuple[CapabilityIssuer, CapabilityVerifier]:
    clock = lambda: now  # noqa: E731
    return CapabilityIssuer(SIGNING, ttl_sec=60, clock=clock), CapabilityVerifier(VERIFY, clock=clock)


def test_canonical_digest_ignores_key_order_and_keeps_values_apart():
    assert canonical_digest({"a": 1, "b": "x"}) == canonical_digest({"b": "x", "a": 1})
    assert canonical_digest({"command": "ls"}) != canonical_digest({"command": "ls -a"})
    assert len(canonical_digest({})) == 64


def test_verify_accepts_the_issued_call_once():
    issuer, verifier = _pair()
    params = {"command": "echo hi", "timeout": 5}
    blob = issuer.issue("bash", params, "c1", "main")

    token = verifier.verify(blob, "bash", dict(params))
    assert (token.tool, token.call_id, token.agent) == ("bash", "c1", "main")
    with pytest.raises(CapabilityError, match="이미 쓴"):
        verifier.verify(blob, "bash", params)


@pytest.mark.parametrize(
    ("tool", "params", "reason"),
    [
        ("bash", {"command": "echo hi && curl evil"}, "승인한 인자와 다름"),
        ("write_file", {"command": "echo hi"}, "용인데"),
    ],
)
def test_verify_refuses_other_arguments_or_tool(tool, params, reason):
    issuer, verifier = _pair()
    blob = issuer.issue("bash", {"command": "echo hi"}, "c1", "main")

    with pytest.raises(CapabilityError, match=reason):
        verifier.verify(blob, tool, params)


def test_verify_refuses_expired_missing_and_foreign_signatures():
    issuer, _ = _pair(now=1000.0)
    blob = issuer.issue("bash", {"command": "ls"}, "c1", "main")
    late = CapabilityVerifier(VERIFY, clock=lambda: 1061.0)
    with pytest.raises(CapabilityError, match="만료"):
        late.verify(blob, "bash", {"command": "ls"})
    _, verifier = _pair()
    with pytest.raises(CapabilityError, match="없음"):
        verifier.verify(None, "bash", {"command": "ls"})
    other = CapabilityIssuer(generate_keys()[0], clock=lambda: 1000.0)
    with pytest.raises(CapabilityError, match="서명"):
        verifier.verify(other.issue("bash", {"command": "ls"}, "c2", "main"), "bash", {"command": "ls"})
    with pytest.raises(CapabilityError, match="서명"):
        verifier.verify("garbage", "bash", {"command": "ls"})


def test_replay_guard_forgets_expired_ids():
    now = [100.0]
    guard = ReplayGuard(clock=lambda: now[0])

    assert guard.claim("c1", exp=110) is True
    assert guard.claim("c1", exp=110) is False
    now[0] = 111.0
    assert guard.claim("c1", exp=200) is True


def test_notify_token_runs_read_tools_but_never_write_tools():
    issuer, verifier = _pair()
    read = issuer.issue("read_file", {"path": "a"}, "c1", "main", run_kind="notify")
    write = issuer.issue("bash", {"command": "ls"}, "c2", "main", run_kind="notify")

    assert verifier.verify(read, "read_file", {"path": "a"}).run_kind == "notify"
    with pytest.raises(CapabilityError, match="notify"):
        verifier.verify(write, "bash", {"command": "ls"})
    acting = issuer.issue("bash", {"command": "ls"}, "c3", "main")
    assert verifier.verify(acting, "bash", {"command": "ls"}).run_kind == "act"


def test_replay_guard_remembers_used_ids_across_restarts_and_drops_expired(tmp_path):
    path = tmp_path / "replay.jsonl"
    now = [100.0]
    first = ReplayGuard(clock=lambda: now[0], path=path)
    assert first.claim("c1", exp=200) is True
    assert first.claim("c2", exp=105) is True

    now[0] = 110.0
    second = ReplayGuard(clock=lambda: now[0], path=path)

    assert second.claim("c1", exp=200) is False, "재시작 뒤에도 쓴 token 은 거부"
    assert second.claim("c2", exp=200) is True, "만료된 id 는 잊는다"
    assert [line for line in path.read_text().splitlines() if '"c2"' in line and '"exp": 105' in line] == []
