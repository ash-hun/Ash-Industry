"""[core] 도구 승인 판정과 성찰의 말할지 판정을 jsonl 한 줄씩 남기는 결정 기록(mcp_audit 과 같은 꼴)."""

import json
import hashlib
from typing import Any
from collections.abc import Mapping

from ash_industry.core.policy.mcp_audit import McpAudit

DEFAULT_PATH = "~/.ash/decisions.jsonl"
DIGEST_CHARS = 16


def args_digest(params: Mapping[str, Any]) -> str:
    """인자의 안정된 지문. 값은 남기지 않고 같은 인자인지만 사후에 맞춰 본다. 순수 함수."""
    canonical = json.dumps(params, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:DIGEST_CHARS]


class DecisionLog(McpAudit):
    """`type` 이 tool 인 줄은 sandbox 의 판정(결정과 그 근거), proactive 인 줄은 성찰의 말할지 판정이다.

    평가(`proactive_eval`)와 사후 분석이 읽는다. 인자 값과 말의 내용은 남기지 않는다.
    """

    def tool(
        self, agent: str, tool: str, params: Mapping[str, Any], decision: str, source: str, mcp: bool = False,
    ) -> None:
        self.record({
            "type": "tool", "agent": agent, "tool": tool, "args": args_digest(params),
            "decision": decision, "source": source, "mcp": mcp,
        })

    def proactive(
        self,
        agent: str,
        session: str,
        speak: bool,
        reason: str,
        confidence: float | None,
        threshold: float | None,
        events: int,
        outcome: str = "no_change",
    ) -> None:
        self.record({
            "type": "proactive", "agent": agent, "session": session, "speak": speak, "reason": reason,
            "confidence": confidence, "threshold": threshold, "events": events, "outcome": outcome,
        })
