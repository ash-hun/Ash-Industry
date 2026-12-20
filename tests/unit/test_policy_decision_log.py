"""policy 의 DecisionLog: 인자 지문의 안정성, 도구 판정 줄과 성찰 판정 줄의 모양, 파일 기록."""

import json

from ash_industry.core.policy.decision_log import DecisionLog, args_digest


def test_args_digest_is_stable_and_order_independent():
    assert args_digest({"to": "a@x", "n": 1}) == args_digest({"n": 1, "to": "a@x"})
    assert args_digest({"to": "a@x"}) != args_digest({"to": "b@x"})
    assert len(args_digest({})) == 16


def test_tool_and_proactive_lines_carry_their_fields_without_values(tmp_path):
    path = tmp_path / "decisions.jsonl"
    log = DecisionLog(path=str(path), clock=lambda: 1.0)

    params = {"to": "a@x", "body": "secret"}
    log.tool("main", "send_mail", params, "allow", "approved", mcp=True)
    log.proactive("studio", "s1", False, "cooldown", 0.8, 0.6, 2, outcome="blocked")

    lines = [json.loads(line) for line in path.read_text().splitlines()]
    assert lines[0] == {
        "ts": 1000, "type": "tool", "agent": "main", "tool": "send_mail", "args": args_digest(params),
        "decision": "allow", "source": "approved", "mcp": True,
    }
    assert lines[1] == {
        "ts": 1000, "type": "proactive", "agent": "studio", "session": "s1", "speak": False, "reason": "cooldown",
        "confidence": 0.8, "threshold": 0.6, "events": 2, "outcome": "blocked",
    }
    assert "secret" not in path.read_text()
    assert [e["type"] for e in log.recent()] == ["proactive", "tool"]
